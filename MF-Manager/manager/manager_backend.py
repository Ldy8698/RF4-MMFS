"""Operations shared by the desktop pages. The Qt layer owns no MF resources."""
from collections import deque
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path, PurePosixPath
import queue
import re
import shutil
import sqlite3
import stat
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.request import ProxyHandler, HTTPRedirectHandler, Request, build_opener
from urllib.parse import urlencode
import zipfile

import psutil

from mf_host import ROOT, FrameworkHost, MODULE_ID, discover, import_module, read_data, save_data


DEFAULTS = dict(theme='light', game='', server='', upstream='', runtime='',
                panel_port=9500, data='', connect=False, server_start=False)
SERVICES = {'gameserver', 'gateway'}
ERROR_EVENTS = {'worker-error', 'subscriber-error', 'cleanup-unconfirmed', 'session-detached'}
SECRET = re.compile(r'(?i)\b(password|passwd|authorization|capability|token|admin_password)(["\s]*[:=]\s*)("[^"]*"|[^,;\s}]+)')
BEARER = re.compile(r'(?i)\bBearer\s+[a-z0-9._~+\-/=]+')
ADMIN_PASSWORD = re.compile(r'(?i)(默认管理员\s+\S+/)\S+')


def clean(value):
    if isinstance(value, dict):
        return {k: ('[已隐藏]' if k.casefold() in
                    {'password', 'passwd', 'authorization', 'capability', 'token', 'admin_password'}
                    else clean(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, str):
        return ADMIN_PASSWORD.sub(r'\1[已隐藏]', SECRET.sub(r'\1\2[已隐藏]', BEARER.sub('[已隐藏]', value)))
    return value


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     suffix='.tmp', delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2)
        except Exception:
            file.close()
            temp.unlink()
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def reparse(path):
    return bool(getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def archive_extract(source, target):
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > 20000 or sum(item.file_size for item in entries) > 512 * 1024**2:
            raise ValueError('模块 ZIP 超出大小限制')
        for item in entries:
            name = item.orig_filename.rstrip('/')
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith('/') or
                    any(part in ('.', '..') or part.endswith((' ', '.')) or
                        re.search(r'[:\\<>|?*"\x00-\x1f]', part) or
                        re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', part.split('.')[0])
                        for part in name.split('/')) or
                    stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError(f'ZIP 包含不支持的路径 {name}')
            path = target.joinpath(*parts)
            if item.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as incoming, path.open('xb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)


def copy_module(source, destination):
    if reparse(source) or source.is_symlink():
        raise ValueError('模块目录不能包含链接')
    def verify(directory, names):
        for name in names:
            item = Path(directory) / name
            if reparse(item) or item.is_symlink():
                raise ValueError('模块目录不能包含链接')
        return []
    shutil.copytree(source, destination, ignore=verify)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ServerControl:
    def __init__(self, settings):
        self.settings = settings
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.child = None
        self.log_offsets = {}
        self.log_owner = None

    @property
    def port(self):
        return int(self.settings['panel_port'])

    @property
    def runtime(self):
        return Path(self.settings['runtime']) if self.settings['runtime'] else None

    def request(self, path, post=False):
        url = f'http://127.0.0.1:{self.port}/api/{path}'
        request = Request(url, data=b'' if post else None)
        try:
            with self.opener.open(request, timeout=1.25 if not post else 15) as reply:
                return json.load(reply) if reply.status != 204 else None
        except HTTPError as exc:
            detail = exc.read(4096).decode('utf-8', 'replace').strip()
            raise RuntimeError(f'控制中心 HTTP {exc.code} · {detail}') from exc

    def launcher_path(self):
        return Path(self.settings['server']).parent/'bin/launcher.exe'

    def owner(self):
        """Resolve the listening process and confirm binary and exact isolated config."""
        for connection in psutil.net_connections(kind='tcp4'):
            if (connection.status == psutil.CONN_LISTEN and connection.laddr and
                    connection.laddr.port == self.port and connection.laddr.ip in ('127.0.0.1', '0.0.0.0')):
                if not connection.pid or not self.runtime or not self.settings['server']:
                    return None, True
                try:
                    proc = psutil.Process(connection.pid)
                    launcher = self.launcher_path()
                    if Path(proc.exe()).resolve() != launcher.resolve():
                        return None, True
                    args = proc.cmdline()
                    config = Path(args[args.index('-config') + 1])
                    if config.is_absolute() and config.resolve() == (self.runtime/'config.yaml').resolve():
                        return proc.pid, True
                except (OSError, ValueError, IndexError, psutil.Error):
                    pass
                return None, True
        return None, False

    def database(self):
        if not self.runtime:
            return '未配置', '未知'
        db = self.runtime/'data/modserver.sqlite3'
        if not db.is_file():
            return '尚未创建', '未知'
        try:
            with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True, timeout=.35)) as conn:
                conn.execute('PRAGMA query_only=ON')
                conn.execute('SELECT name FROM sqlite_master LIMIT 1').fetchone()
                counts = dict(conn.execute('SELECT status, count(*) FROM fight_wear_batches '
                                           'WHERE status IN (0,1,3) GROUP BY status'))
        except sqlite3.DatabaseError as exc:
            if 'no such table' in str(exc):
                return 'SQLite 可读', '当前库暂无同步账本'
            return 'SQLite 暂不可读', '未知'
        if not counts:
            return 'SQLite 可读', '服务端同步队列无积压'
        return 'SQLite 可读', (f'待提交 {counts.get(0, 0)} · 待发送 {counts.get(1, 0)}'
                              f' · 未完成批次 {counts.get(3, 0)}')

    def status(self):
        database, sync = self.database()
        status = dict(state='控制中心未运行', owner=None, running=False, can_start=False,
                      can_stop=False, database=database, sync=sync, processes=[], error='')
        owner, occupied = self.owner()
        if occupied and owner is None:
            return {**status, 'state':'端口被其他实例占用或归属不可验证'}
        if not owner:
            if self.child is not None:
                result = self.child.poll()
                if result is None:
                    return {**status, 'state':'控制中心启动中'}
                status['error'] = f'启动程序已退出 · 退出码 {result}，请查看运行记录'
            status['can_start'] = bool(self.runtime and all(self.settings.get(k) for k in ('server','upstream','game')))
            return status
        status['owner'] = owner
        try:
            data = self.request('status')
        except (OSError, ValueError, RuntimeError) as exc:
            return {**status, 'state':'控制中心暂未响应', 'error':str(exc)}
        procs = [p for p in data['procs'] if p.get('name') in SERVICES]
        running = [p for p in procs if p.get('state') == 'running' and p.get('pid', 0) > 0]
        stopped = bool(procs) and all(p.get('state') in ('stopped', 'failed', 'crashed') for p in procs)
        state = ('运行中' if len(running) == 2 else '服务已停止' if stopped
                 else '部分服务运行' if running else '服务初始化或切换中')
        return {**status, 'state':state, 'running':len(running) == 2,
                'can_start':stopped or bool(running and len(running) < 2),
                'can_stop':bool(procs and not stopped), 'processes':procs,
                'error':data.get('last_error') or data.get('admin_error') or '',
                'version':data.get('current_version') or ''}

    def start(self):
        owner, occupied = self.owner()
        if owner:
            if self.status()['can_start']:
                self.request('start', post=True)
                return
            raise RuntimeError('服务正在运行或初始化')
        if occupied:
            raise RuntimeError('面板端口归属未确认')
        if self.child is not None and self.child.poll() is None:
            raise RuntimeError('控制中心正在启动')
        script, profile, game = [Path(self.settings[k]) for k in ('server','upstream','game')]
        if not self.runtime or not all(p.is_file() for p in (script, profile, game)):
            raise RuntimeError('请先保存服务器启动脚本、上游配置、隔离运行目录与 RF4 路径')
        if self.port != 9500:
            raise RuntimeError('当前启动脚本使用 9500。自定义端口仅用于连接已运行的实例。')
        if self.runtime.resolve() == profile.resolve().parent:
            raise ValueError('隔离运行目录须与上游配置目录分开')
        logs = self.runtime/'logs'
        logs.mkdir(parents=True, exist_ok=True)
        with (logs/'mf-manager-launcher.log').open('ab') as output:
            self.child = subprocess.Popen(
                ['powershell.exe','-NoProfile','-ExecutionPolicy','RemoteSigned','-File',str(script),
                 '-UpstreamProfile',str(profile),'-GameExe',str(game),'-RuntimePath',str(self.runtime)],
                cwd=str(script.parent), stdin=subprocess.DEVNULL,
                stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(self):
        if not self.owner()[0]:
            raise RuntimeError('服务端实例归属未确认')
        self.request('stop', post=True)

    def logs(self, owner):
        if owner != self.log_owner:
            self.log_owner = owner
            self.log_offsets.clear()
        if owner:
            for name in sorted(SERVICES | {'_launcher'}):
                args = urlencode({'name':name, 'since':self.log_offsets.get(name, 0)})
                try:
                    data = self.request('logs?'+args)
                except (OSError, ValueError, RuntimeError):
                    continue
                self.log_offsets[name] = data.get('next',0)
                for line in (data.get('lines') or [])[-100:]:
                    yield name, line
        if self.runtime:
            path = self.runtime/'logs/mf-manager-launcher.log'
            if path.is_file():
                try:
                    with path.open('rb') as file:
                        size = path.stat().st_size
                        offset = self.log_offsets.get('launcher', max(0, size-65536))
                        file.seek(offset if offset <= size else 0)
                        data = file.read(65536)
                        # Keep a partial line for the next read.
                        end = data.rfind(b'\n')+1
                        self.log_offsets['launcher'] = file.tell()-len(data)+end
                    for line in data[:end].decode('utf-8', 'replace').splitlines()[-100:]:
                        yield 'launcher', line
                except OSError:
                    pass


class Manager:
    def __init__(self, root=ROOT, host=None):
        self.root = root
        self.settings_path = root/'data/manager/settings.json'
        self.settings = DEFAULTS.copy()
        self.registry, self.scan_errors, self.failures = {}, [], {}
        self.processes = []
        self.pid = None
        self.logs = deque(maxlen=2500)
        self.sequence = 0
        startup_error = None
        try:
            if self.settings_path.is_file():
                configured = read_json(self.settings_path)
                if not isinstance(configured, dict):
                    raise ValueError('settings.json 需要 JSON 对象')
                self.settings.update({k:v for k,v in configured.items() if k in DEFAULTS})
        except (ValueError, OSError) as exc:
            startup_error = str(exc)
        self.host = host if host is not None else FrameworkHost(root, self.data_dir)
        self.server = ServerControl(self.settings)
        self.server_status = {}
        self.log_path = self.root/'data/manager/events.jsonl'
        self.restore_logs()
        if startup_error:
            self.note('ERROR', '管理器', '读取设置失败', startup_error)

    @property
    def data_dir(self):
        return Path(self.settings['data']) if self.settings['data'] else self.root/'data'

    def restore_logs(self):
        if self.log_path.is_file():
            try:
                with self.log_path.open('rb') as handle:
                    size = self.log_path.stat().st_size
                    handle.seek(max(0, size-2*1024**2))
                    for line in handle.read().splitlines()[-2500:]:
                        try:
                            row = json.loads(line)
                            self.sequence += 1
                            self.logs.append({**row,'seq':self.sequence})
                        except (ValueError, TypeError):
                            continue
            except OSError:
                pass

    def note(self, level, source, headline, data=None):
        self.sequence += 1
        row = {'seq':self.sequence, 'time':datetime.now().astimezone().isoformat(timespec='seconds'),
               'level':level, 'source':source, 'message':clean(str(headline)), 'details':clean(data)}
        self.logs.append(row)
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            if self.log_path.exists() and self.log_path.stat().st_size > 8*1024**2:
                self.log_path.replace(self.log_path.with_suffix('.previous.jsonl'))
            with self.log_path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(row, ensure_ascii=False)+'\n')
        except OSError as exc:
            row['log_error'] = str(exc)

    def scan(self):
        prior = set(self.scan_errors)
        self.registry, self.scan_errors = discover(self.root/'modules')
        for error in self.scan_errors:
            if error not in prior:
                self.note('ERROR','模块扫描','模块发现失败',error)

    def refresh(self):
        self.processes = []
        for proc in psutil.process_iter(['name', 'exe']):
            if (proc.info['name'] or '').casefold() == 'rf4_x64.exe':
                self.processes.append((proc.pid,proc.info['exe'] or ''))
        return self.processes

    def connect(self, pid):
        self.refresh()
        exe = dict(self.processes).get(pid)
        if not exe:
            raise RuntimeError('无法确认所选 RF4 进程，请刷新列表')
        if self.settings['game'] and Path(exe).resolve() != Path(self.settings['game']).resolve():
            raise RuntimeError('所选进程与设定的 RF4 路径不一致')
        self.host.connect(pid, exe)
        self.pid = pid
        self.note('INFO','MF','唯一 Session 已建立',{'pid':pid})
        for key in self.registry:
            try:
                if self.module_config(key).get('autostart') is True:
                    self.enable(key)
            except Exception as error:
                self.failures[key] = str(error)
                self.note('ERROR',key,'自动加载失败',str(error))

    def disconnect(self):
        if self.host.session is None and self.pid is None:
            return
        self.host.disconnect()
        self.pid = None
        self.note('INFO','MF','已断开 Session')

    def module_config(self, key):
        result = read_data(self.data_dir,key,self.registry[key])
        if key == 'rf4.high-pressure' and not result.get('server_runtime') and self.settings['runtime']:
            result['server_runtime'] = self.settings['runtime']
        return result

    def configure(self, key, config):
        if not isinstance(config,dict):
            raise ValueError('配置须为 JSON 对象')
        save_data(self.data_dir,key,config)
        self.note('INFO',key,'模块配置已保存，将在下次启用时读取')

    def enable(self, key):
        try:
            self.host.enable(self.registry[key], self.module_config(key))
        except Exception as exc:
            self.failures[key] = str(exc)
            raise
        self.failures.pop(key,None)
        self.note('INFO',key,'模块已启用')

    def disable(self, key):
        try:
            self.host.disable(key)
        except Exception as exc:
            self.failures[key] = str(exc)
            raise
        self.failures.pop(key,None)
        self.note('INFO',key,'模块已停用')

    def tool(self, key, name):
        context = self.host.modules[key]
        context.implementation.tool(context,name)
        self.note('INFO',key,'已打开模块工具',name)

    def open_dir(self, kind):
        path = self.root/'modules' if kind=='modules' else self.data_dir
        path.mkdir(parents=True,exist_ok=True)
        os.startfile(path)

    def install(self, source):
        source = Path(source).resolve()
        modules = self.root/'modules'
        modules.mkdir(parents=True,exist_ok=True)
        if source == self.root or source in self.root.parents:
            raise ValueError('请选择模块目录，不能导入管理器所在目录')
        with tempfile.TemporaryDirectory(prefix='mf-import-', dir=modules.parent) as tmp:
            scratch = Path(tmp)
            unpack = scratch/'unpacked'
            if source.is_file():
                unpack.mkdir()
                archive_extract(source,unpack)
            else:
                copy_module(source,unpack)
            manifests = list(unpack.rglob('module.json'))
            if len(manifests) != 1:
                raise ValueError('导入包须包含一份 module.json')
            manifest = read_json(manifests[0])
            key = manifest['id']
            if not isinstance(key,str) or not MODULE_ID.fullmatch(key):
                raise ValueError('模块 ID 无效')
            dest = modules/key
            if dest.exists():
                raise ValueError(f'{key} 已安装，请先卸载旧版本')
            staging = scratch/'validated'
            staging.mkdir()
            manifests[0].parent.replace(staging/key)
            registry, errors = discover(staging)
            if errors or key not in registry:
                raise ValueError('；'.join(errors) or '模块清单与当前 MF 不兼容')
            (staging/key).replace(dest)
        self.scan()
        self.note('INFO',key,'模块导入成功')

    def uninstall(self,key):
        if key in self.host.modules:
            raise RuntimeError('请先停用模块再卸载')
        source = self.registry[key]['directory']
        archive = self.root/'uninstalled'
        archive.mkdir(exist_ok=True)
        dest = archive/f'{key}-{datetime.now():%Y%m%d-%H%M%S-%f}'
        source.rename(dest)
        self.failures.pop(key,None)
        self.scan()
        self.note('INFO',key,'模块已卸载，配置及日志保留',str(dest))

    def save_settings(self,result):
        changes = dict(result)
        if changes['data'] != self.settings['data'] and self.host.session is not None:
            raise RuntimeError('改变数据目录前请断开 MF')
        for key in ('game','server','upstream','data','runtime'):
            if changes[key]:
                changes[key] = str(Path(changes[key]).expanduser().resolve())
        for key in ('game','server','upstream'):
            if changes[key] and not Path(changes[key]).is_file():
                raise ValueError(f'文件不存在 · {changes[key]}')
        if changes['game'] and Path(changes['game']).name.casefold() != 'rf4_x64.exe':
            raise ValueError('请选择 rf4_x64.exe')
        for key in ('data','runtime'):
            if changes[key] and Path(changes[key]).exists() and not Path(changes[key]).is_dir():
                raise ValueError(f'请选择目录 · {changes[key]}')
        self.persist_settings(changes)
        self.settings.update(changes)
        self.host.data_root = self.data_dir
        self.server.log_owner = None
        self.server.log_offsets.clear()
        self.note('INFO','管理器','设置已保存')

    def persist_settings(self, config):
        write_json(self.settings_path,config)

    def server_action(self,command):
        getattr(self.server,command)()
        self.note('INFO','MODServer', '已提交启动请求' if command=='start' else '已提交停止请求')

    def poll(self, servers=False):
        for _ in range(120):
            try:
                key,row = self.host.events.get_nowait()
            except queue.Empty:
                break
            event = row.get('mf') or row.get('review') or row.get('event') or row.get('type') or '事件'
            level = 'ERROR' if event in ERROR_EVENTS or row.get('type')=='error' else 'INFO'
            self.note(level,key,event,row)
            try:
                if event=='session-detached' and self.host.session is not None and self.host.session.is_detached:
                    self.disconnect()
                elif event in ('complete','compat-lock-disabled') and key in self.host.modules:
                    self.disable(key)
            except Exception as exc:
                self.note('ERROR',key,'自动清理未确认',str(exc))
        if servers:
            self.refresh()
            try:
                self.server_status = self.server.status()
            except (OSError, ValueError, KeyError, TypeError, psutil.Error) as exc:
                self.server_status = dict(state='状态无法确认', error=str(exc))
            for source,line in self.server.logs(self.server_status.get('owner')):
                level = ('ERROR' if re.search(r'\b(?:ERROR|FATAL|PANIC)\b',line,re.I) else
                         'WARN' if re.search(r'\bWARN(?:ING)?\b',line,re.I) else 'INFO')
                self.note(level,source,line)

    def snapshot(self):
        return dict(modules=[dict(id=key, name=m.get('name',key), version=m.get('version','未声明'),
                                  tools=m.get('tools',{}), running=key in self.host.modules,
                                  error=self.failures.get(key,''), schema=m['schema'])
                             for key,m in self.registry.items()],
                    errors=list(self.scan_errors), processes=list(self.processes), pid=self.pid,
                    settings=self.settings.copy(), server=self.server_status.copy())

