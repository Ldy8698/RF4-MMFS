"""Portable launch and storage integration. All game and wear logic stays in MF/MODServer."""
from contextlib import closing
import json
import msvcrt
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import winreg
from urllib.error import HTTPError
from urllib.request import Request

import yaml
from server_parameters import HOT, apply_startup, effective_values, validate_startup

from manager_backend import Manager, ServerControl, read_json, write_json


PATHS = ('game', 'server', 'upstream', 'runtime', 'data')
NATIVE_PORT = 19538


def steam_library_roots():
    roots = set()
    for hive, key, value in (
            (winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
            (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
        try:
            with winreg.OpenKey(hive, key) as record:
                roots.add(Path(winreg.QueryValueEx(record, value)[0]))
        except OSError:
            pass
    libraries = set(roots)
    for root in roots:
        try:
            vdf = (root/'steamapps/libraryfolders.vdf').read_text(encoding='utf-8-sig',errors='replace')
            libraries.update(Path(p.replace('\\\\', '\\')) for p in re.findall(r'(?im)"path"\s+"([^"]+)"',vdf))
        except OSError:
            pass
    return sorted(libraries)


def game_on_disk(root):
    candidates = [root/'RF4/rf4_x64.exe', root/'rf4_x64.exe']
    for library in steam_library_roots():
        common = library/'steamapps/common'
        apps = library/'steamapps'
        candidates.extend(common/name/'rf4_x64.exe' for name in ('RussianFishing4', 'Russian Fishing 4'))
        for manifest in apps.glob('appmanifest_*.acf'):
            try:
                match = re.search(r'(?im)"installdir"\s+"([^"/\\]+)"',manifest.read_text(encoding='utf-8-sig'))
                if match and match[1] not in ('.','..'):
                    candidates.append(common/match[1]/'rf4_x64.exe')
            except (OSError, UnicodeError):
                pass
    return next((p.resolve() for p in candidates if p.is_file()), None)


class PortableServer(ServerControl):
    def __init__(self, settings, root):
        super().__init__(settings)
        self.root = root
        self.guard = None

    def launcher_path(self):
        return Path(self.settings['server'])

    def status(self):
        status = super().status()
        if status['state'] == '控制中心未运行':
            status['can_start'] = self.launcher_path().is_file()
        if self.child and self.child.poll() is None:
            status['can_stop'] = True
        return status

    def start(self):
        owner, occupied = self.owner()
        if owner or occupied:
            return super().start()
        if self.child and self.child.poll() is None:
            raise RuntimeError('MODServer 正在启动')
        if self.child is not None:
            self._release()
        runtime = self.runtime
        runtime.mkdir(parents=True,exist_ok=True)
        handle = (runtime/'launcher.lock').open('ab')
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            handle.close()
            raise RuntimeError('另一实例正在使用所选服务端运行目录') from exc
        try:
            self._launch(runtime)
        except Exception:
            handle.close()
            raise
        self.guard = handle

    def _launch(self,runtime):
        launcher = self.launcher_path()
        (runtime/'logs').mkdir(exist_ok=True)
        (runtime/'data').mkdir(exist_ok=True)
        package = self.root/'MODServer'
        static = package/'server_data/static.sqlite3'
        compat = package/'server_data/compat_parts.json'
        profile = package/'native-extra-wear.json'
        for path in (launcher,static,compat,profile):
            if not path.is_file():
                raise FileNotFoundError(f'便携服务端资源缺失 · {path}')
        shutil.copyfile(compat,runtime/'data/compat_parts.json')
        config_path = runtime/'config.yaml'
        flags = ['-config',str(config_path),'-static-db',str(static),
                 '-panel-addr',f'127.0.0.1:{self.port}','-smoke-services']
        environment = {k:v for k,v in os.environ.items()
                       if not k.upper().startswith(('RF4_', 'WEAR01_', 'LOCAL_FATIGUE_', 'LOCK_BC_'))}
        upstream = self.settings['upstream']
        if upstream:
            if Path(upstream).parent.resolve() == runtime.resolve():
                raise ValueError('上游配置须位于独立目录')
            preflight = [str(launcher),*flags[:-1],'-upstream-profile',upstream,'-check-profile']
            if self.settings['game']:
                preflight += ['-steam-game',self.settings['game']]
            with (runtime/'logs/mf-manager-launcher.log').open('ab') as output:
                checked = subprocess.run(preflight,cwd=runtime,env=environment,
                                         stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,
                                         creationflags=subprocess.CREATE_NO_WINDOW,timeout=20)
            if checked.returncode:
                raise RuntimeError('上游离线配置校验失败，请查看 MODServer 运行记录')
            template = self.loaded_config()
        else:
            template = read_json(package/'default.json')
            identity_file = runtime/'instance.json'
            if identity_file.is_file():
                instance = read_json(identity_file)
            else:
                instance = {key:secrets.token_hex(32) for key in ('admin_password','jwt','tunnel')}
                write_json(identity_file,instance)
            template['admin'].update(password=instance['admin_password'],jwt_secret=instance['jwt'])
            for service in ('game','gateway'):
                template[service]['tunnel']['psk'] = instance['tunnel']
        apply_startup(template,self.startup_overrides())
        template.setdefault("game", {}).setdefault("friction_mod", {})["feedback"] = False
        write_json(config_path,template)
        admin = template['admin']
        flags += ['-admin-user',admin['username'],'-admin-pass',admin['password']]

        token = secrets.token_hex(32)
        cap = runtime/'wear-native.cap'
        temp = cap.with_suffix('.tmp')
        temp.write_text(token,encoding='ascii')
        temp.replace(cap)
        environment.update(WEAR01_EVIDENCE='1',WEAR01_NATIVE='1',WEAR01_NATIVE_PORT=str(NATIVE_PORT),
                           WEAR01_NATIVE_UID='1000001',LOCAL_FATIGUE_CAPABILITY=token,
                           LOCAL_FATIGUE_DYNAMIC_WINDOW='12s',LOCK_BC_V2_PROFILE='C_SMOOTH_GAIN_LOCK_R2_RATE4',
                           WEAR01_FINAL_PROFILE=str(profile))
        try:
            with (runtime/'logs/mf-manager-launcher.log').open('ab') as output:
                self.child = subprocess.Popen([str(launcher),*flags], cwd=runtime, env=environment,
                                              stdin=subprocess.PIPE, stdout=output,
                                              stderr=subprocess.STDOUT,
                                              creationflags=subprocess.CREATE_NO_WINDOW)
            self.cap = cap
        except Exception:
            cap.unlink(missing_ok=True)
            raise

    @property
    def parameter_path(self):
        return self.runtime/'server-parameters.json'

    def startup_overrides(self):
        if not self.parameter_path.is_file():
            return {}
        data = read_json(self.parameter_path)
        if not isinstance(data,dict) or data.get('schema')!=1:
            raise ValueError('服务器参数文件版本不受支持')
        return validate_startup(data.get('startup'))

    def save_parameters(self,changes):
        write_json(self.parameter_path,{'schema':1,'startup':validate_startup(changes)})

    def admin(self,path, body=None, token=None, owner=None):
        if owner is None or self.owner()[0]!=owner:
            raise RuntimeError('MODServer 实例归属已变更')
        headers = {'Accept':'application/json'}
        if token:
            headers['Authorization'] = 'Bearer '+token
        data = None
        if body is not None:
            data = json.dumps(body).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        url = f'http://127.0.0.1:{self.port}/admin/api/{path}'
        try:
            with self.opener.open(Request(url,data=data,headers=headers), timeout=2) as reply:
                return json.load(reply)
        except HTTPError as error:
            error.close()
            raise RuntimeError(f'GoServer 管理接口返回 HTTP {error.code}') from None

    def loaded_config(self):
        path = self.runtime/'config.yaml'
        with path.open(encoding='utf-8-sig') as stream:
            return yaml.safe_load(stream)

    def admin_session(self, owner):
        credentials = self.loaded_config()['admin']
        return self.admin('login',{'username':credentials['username'],'password':credentials['password']},
                          owner=owner)['token']

    def startup_parameters(self, state=None):
        preset = effective_values(read_json(self.root/'MODServer/default.json'))
        state = self.status() if state is None else state
        active = effective_values(self.loaded_config()) if state.get('owner') else {}
        return {'startup':{**preset,**active,**self.startup_overrides()},'active':active}

    def parameters(self):
        live,reason = None,'启动 MODServer 后可读取和修改即时参数。'
        state = self.status()
        owner = state.get('owner')
        if state.get('running') and owner:
            try:
                values = self.admin('tunables',token=self.admin_session(owner),owner=owner)
                live = {k: (values[k]=='1' if type(spec.default) is bool else float(values[k]))
                        for k,spec in HOT.items() if k in values}
            except (OSError,ValueError,RuntimeError,KeyError) as exc:
                reason = str(exc)
        return {**self.startup_parameters(state),'live':live,'live_reason':reason}

    def apply_parameter(self,key,value):
        if key not in HOT:
            raise ValueError('不支持的即时参数')
        checked = HOT[key].validate(value)
        state = self.status()
        owner = state.get('owner')
        if not state.get('running') or not owner:
            raise RuntimeError('MODServer 当前未运行')
        encoded = str(int(checked)) if isinstance(checked,bool) else f'{checked:.12g}'
        result = self.admin('tunables',{'key':key,'value':encoded},
                            token=self.admin_session(owner),owner=owner)
        if result.get('ok') is not True:
            raise RuntimeError('GoServer 未确认参数保存')

    def stop(self):
        if self.child is None:
            return super().stop()
        if self.child.poll() is None:
            self.child.stdin.close()
            try:
                self.child.wait(timeout=28)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError('等待 MODServer 有序退出超时，停止尚未确认') from exc
        code = self.child.returncode
        self._release()
        if code != 0:
            raise RuntimeError(f'MODServer 已退出，退出码 {code}。请查看运行记录。')


    def _release(self):
        self.cap.unlink(missing_ok=True)
        if self.guard is not None:
            self.guard.close()
            self.guard = None
        self.child = None


class PortableManager(Manager):
    portable = True

    def __init__(self, root):
        super().__init__(root)
        self.defaults = {'server':root/'MODServer/bin/launcher.exe', 'runtime':root/'data/server'}
        for key in PATHS:
            value = self.settings.get(key)
            if not value and key in self.defaults:
                self.settings[key] = str(self.defaults[key])
            elif value:
                self.settings[key] = str((root/Path(value)).resolve())
        self.host.data_root = self.data_dir
        self.data_dir.mkdir(parents=True,exist_ok=True)
        self.game_probed = bool(self.settings['game'] and Path(self.settings['game']).is_file())
        self.server = PortableServer(self.settings, root)

    def save_settings(self, result):
        changes = dict(result)
        for k,v in self.defaults.items():
            changes[k] = changes[k] or str(v)
        if self.server.child is not None and self.server.child.poll() is None:
            if any(changes[k] != self.settings[k] for k in ('server','upstream','runtime','panel_port')):
                raise RuntimeError('请先停止 MODServer，再更改服务器设置')
        super().save_settings(changes)

    def persist_settings(self, config):
        # Preserve user-selected external absolute paths. Internal values are
        # persisted relative to the portable root for subsequent moves.
        stored = config.copy()
        for key in PATHS:
            if stored[key]:
                path = Path(stored[key])
                if self.root in path.parents or path==self.root:
                    stored[key] = str(path.relative_to(self.root))
        write_json(self.settings_path,stored)

    def refresh(self):
        processes = super().refresh()
        if not self.game_probed:
            self.game_probed = True
            choices = {path for _,path in processes if path}
            candidate = Path(next(iter(choices))) if len(choices)==1 else game_on_disk(self.root)
            if candidate and candidate.is_file():
                self.choose_game(candidate)
        return processes

    def choose_game(self, path):
        self.save_settings({**self.settings,'game':str(path)})

    def module_config(self,key):
        config = super().module_config(key)
        if key == 'rf4.high-pressure' and config.get('server_runtime'):
            config['server_runtime'] = str((self.root/Path(config['server_runtime'])).resolve())
        return config

    def configure(self,key,config):
        if key == 'rf4.high-pressure' and isinstance(config,dict) and config.get('server_runtime'):
            path = Path(config['server_runtime'])
            if self.root in path.parents:
                config = {**config,'server_runtime':str(path.relative_to(self.root))}
        super().configure(key,config)

    def close(self):
        self.disconnect()
        if self.server.child is not None:
            self.server.stop()

    def admin_panel(self):
        owner, occupied = self.server.owner()
        if not owner:
            detail = '端口服务归属与当前运行目录不一致' if occupied else '请先启动 MODServer'
            raise RuntimeError(detail)
        if not self.server.request('status').get('admin_ready'):
            raise RuntimeError('GoServer 管理后台尚未就绪')
        return {'url':f'http://127.0.0.1:{self.server.port}/admin/',
                'owner':owner,'token':self.server.admin_session(owner)}
    def startup_parameters(self):
        return self.server.startup_parameters()

    def parameters(self):
        return self.server.parameters()

    def save_server_parameters(self, changes):
        self.server.save_parameters(changes)
        self.note('INFO','MODServer','启动参数已保存，下次启动生效',changes)

    def apply_server_parameter(self,key,value):
        self.server.apply_parameter(key,value)
        self.note('INFO','MODServer','运行参数已保存并提交重载',{'key':key,'value':value})

    def import_database(self, path):
        if self.server.owner()[1] or (self.server.child and self.server.child.poll() is None):
            raise RuntimeError('请先停止 MODServer，再迁移玩家数据库')
        source = Path(path).resolve(strict=True)
        target = self.server.runtime/'data/modserver.sqlite3'
        if target.exists():
            raise RuntimeError('目标已有玩家数据库，未覆盖。请使用未启动过的新目录迁移。')
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='mf-migrate-',dir=target.parent) as folder:
            prepared = Path(folder)/'player.sqlite3'
            with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True,timeout=2)) as incoming:
                tables = {name for name, in incoming.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {'profile','item'}.issubset(tables):
                    raise ValueError('所选 SQLite 缺少 RF4 玩家表')
                with closing(sqlite3.connect(prepared)) as outgoing:
                    incoming.backup(outgoing)
                    if outgoing.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                        raise ValueError('SQLite 备份未通过完整性检查')
            # On Windows os.rename fails when target was created concurrently.
            os.rename(prepared,target)
        self.note('INFO','MODServer','玩家数据库已迁移',str(target))

