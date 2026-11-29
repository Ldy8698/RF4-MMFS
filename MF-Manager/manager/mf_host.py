"""MF lifecycle owns the Frida session, broker agent, and local module data."""
import importlib.util
import json
from pathlib import Path
import queue
import re
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
MODULE_ID = re.compile(r'[a-z0-9][a-z0-9_.-]{0,47}')


def discover(directory):
    modules, errors = {}, []
    for file in sorted(directory.glob('*/module.json')):
        try:
            item = json.loads(file.read_text(encoding='utf-8-sig'))
            key = item['id']
            entry = (file.parent / item.get('entry', 'module.py')).resolve()
            if (item.get('schema') != 1 or not isinstance(key, str) or not MODULE_ID.fullmatch(key)
                    or key != file.parent.name or key in modules or not entry.is_file()
                    or file.parent.resolve() not in entry.parents
                    or not isinstance(item.get('defaults', {}), dict)):
                raise ValueError('Invalid module manifest or entry')
            modules[key] = {**item,'directory':file.parent,'entry_path':entry}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f'{file.parent.name}: {exc}')
    return modules, errors


def read_data(directory, key, manifest):
    path = directory / key / 'config.json'
    overrides = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}
    if not isinstance(overrides, dict):
        raise ValueError('config.json must be an object')
    return {**manifest.get('defaults', {}), **overrides}


def save_data(directory, key, config):
    path = directory / key / 'config.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(config, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    temporary.replace(path)


def import_module(manifest):
    spec = importlib.util.spec_from_file_location('mf_plugin_' + manifest['id'], manifest['entry_path'])
    implementation = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(implementation)
    return implementation


class ModulePort:
    def __init__(self, context):
        self.context = context
        self.exports_sync = self

    def on(self, event, callback):
        if event != 'message':
            raise ValueError(event)
        self.context.callbacks.append(callback)

    def off(self, event, callback):
        if callback in self.context.callbacks:
            self.context.callbacks.remove(callback)

    def __getattr__(self, method):
        return lambda *args: self.context.call(method, *args)


class ModuleContext:
    def __init__(self, host, key, directory, config):
        self.host, self.key, self.directory, self.config = host, key, directory, config
        self.directory.mkdir(parents=True, exist_ok=True)
        self.stop_event = threading.Event()
        self.completed = threading.Event()
        self.callbacks = []
        self.workers = []
        self.sources = set()
        self.port = ModulePort(self)

    def call(self, method, *args):
        return self.host.exports.callmodule(self.key, method, list(args))

    def use_source(self, key, source):
        return self.host.acquire_source(self,key,source)

    def publish(self, payload):
        self.host.events.put((self.key,payload))

    def worker(self, name, target, *args):
        def run():
            try:
                target(*args)
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.publish({'mf':'worker-error','worker':name,'error':str(exc)})
        thread = threading.Thread(target=run,name=f'{self.key}:{name}',daemon=True)
        self.workers.append(thread)
        thread.start()


class FrameworkHost:
    def __init__(self, root=ROOT, data_root=None):
        self.root = root
        self.data_root = root/'data' if data_root is None else data_root
        self.events = queue.Queue()
        self.modules = {}
        self.bus = {}
        self.sources = {}
        self.session = self.script = self.exports = None
        self.game_exe = self.lock = self.pid = None

    def connect(self, pid, game_exe=None):
        if self.session is not None:
            raise RuntimeError('MF already owns a session')
        import frida
        import msvcrt
        self.lock = (Path(tempfile.gettempdir())/f'rf4-mf-host-{pid}.lock').open('ab')
        session = None
        try:
            self.lock.seek(0)
            msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
            session = frida.attach(pid)
            source = '\n'.join((self.root/name).read_text(encoding='utf-8-sig') for name in ('broker.js','agent.js'))
            self.script = session.create_script(source,name='RF4 MF Host')
            self.script.on('message',self._receive)
            session.on('detached',self._detached)
            self.script.load()
            self.session, self.exports = session,self.script.exports_sync
            self.game_exe = Path(game_exe) if game_exe else None
            self.pid = pid
        except Exception:
            if session is not None:
                session.detach()
            self.script = None
            self.lock.close()
            self.lock = None
            raise

    def _detached(self, reason, *_):
        for context in tuple(self.modules.values()):
            context.stop_event.set()
        self.events.put(('MF',{'mf':'session-detached','reason':reason}))

    def subscribe(self, owner, callback):
        self.bus.setdefault(owner,[]).append(callback)

    def acquire_source(self, context, key, source):
        """Hold a host-owned read-only DataBus source for a consumer module."""
        if not isinstance(key,str) or not re.fullmatch(r'[a-z0-9_.-]{1,48}',key):
            raise ValueError('Invalid shared source ID')
        identifier = 'mf.source.'+key
        existing = self.sources.get(identifier)
        if existing is None:
            try:
                self.exports.loadmodule(identifier,source)
            except Exception:
                self._release_agent(identifier)
                raise
            existing = (source,set())
            self.sources[identifier] = existing
        elif existing[0] != source:
            raise ValueError(f'{identifier}: different source already active')
        existing[1].add(context.key)
        context.sources.add(identifier)
        return identifier

    def _receive(self, message, data):
        payload = message.get('payload')
        if not isinstance(payload,dict) or payload.get('mf') != 'event':
            self.events.put(('MF',payload if isinstance(payload,dict) else message))
            return
        key, event = payload['module'],payload['payload']
        context = self.modules.get(key)
        if context is not None:
            if isinstance(event,dict) and event.get('review') == 'complete':
                context.stop_event.set()
                context.completed.set()
            for callback in tuple(context.callbacks):
                try:
                    callback({'type':'send','payload':event},data)
                except Exception as exc:
                    self.events.put((key,{'mf':'subscriber-error','error':str(exc)}))
        for owner, callbacks in tuple(self.bus.items()):
            for callback in tuple(callbacks):
                try:
                    callback(key,event)
                except Exception as exc:
                    self.events.put((owner,{'mf':'subscriber-error','error':str(exc)}))
        if isinstance(event, dict) and (event.get('review') in ('complete','cleanup-unconfirmed','hud-bound','fight-rebound','local-lock-rejected','compat-lock-disabled')
                                       or event.get('event') == 'MF_PROFILE_SELECTED'):
            self.events.put((key,event))

    def enable(self, manifest, config):
        if self.exports is None:
            raise RuntimeError('Connect MF to the game first')
        key = manifest['id']
        if key in self.modules:
            raise RuntimeError('Module already enabled')
        implementation = import_module(manifest)
        directory = self.data_root/key
        context = ModuleContext(self,key,directory,{**config,'_data':str(directory)})
        if hasattr(implementation,'preflight'):
            implementation.preflight(context)
        source = implementation.build(context.config)
        context.implementation = implementation
        self.modules[key] = context
        loaded = False
        try:
            self.exports.loadmodule(key,source)
            loaded = True
            if hasattr(implementation,'start'):
                implementation.start(context)
        except Exception:
            if loaded:
                self.disable(key)
            else:
                self._release(context)
            raise
        return context

    def _release_agent(self,key):
        for _ in range(45):
            if self.exports.releasemodule(key):
                return
            time.sleep(.025)
        raise RuntimeError(f'{key}: hook cleanup not confirmed')

    def _release(self, context):
        key = context.key
        self._release_agent(key)
        for source in tuple(context.sources):
            _,owners = self.sources[source]
            if owners == {key}:
                self._release_agent(source)
                self.sources.pop(source)
            else:
                owners.discard(key)
            context.sources.remove(source)
        context.callbacks.clear()
        self.bus.pop(key,None)
        self.modules.pop(key,None)

    def disable(self, key):
        context = self.modules.get(key)
        if context is None:
            return
        context.stop_event.set()
        implementation = context.implementation
        if hasattr(implementation,'stop'):
            implementation.stop(context)
        for thread in context.workers:
            thread.join(2)
            if thread.is_alive():
                raise RuntimeError(f'{key}: worker still active')
        self._release(context)

    def disconnect(self):
        if self.session is None:
            return
        if self.session.is_detached:
            for context in self.modules.values():
                context.stop_event.set()
            self.modules.clear()
            self.bus.clear()
            self.sources.clear()
            self.session = self.script = self.exports = None
            self.lock.close()
            self.lock = self.game_exe = self.pid = None
            return
        for key in list(self.modules):
            self.disable(key)
        self.exports.close()
        self.script.unload()
        self.session.detach()
        self.session = self.script = self.exports = None
        self.lock.close()
        self.lock = self.game_exe = self.pid = None
