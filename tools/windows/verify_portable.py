"""Exercise the extracted portable package. Never starts or attaches the RF4 client."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time

from mf_host import import_module
import portable_manager as portable_module
from portable_manager import PortableManager


def until(test, deadline=40):
    limit = time.monotonic()+deadline
    while time.monotonic()<limit:
        if test():
            return
        time.sleep(.15)
    raise AssertionError('timeout')


def assert_ports_free(ports):
    for port in ports:
        with socket.socket() as sock:
            sock.settimeout(.3)
            assert sock.connect_ex(('127.0.0.1',port))!=0, f'Existing service owns port {port}'


def verify_package(root):
    paths = json.loads((root/'SHA256.json').read_text(encoding='utf-8'))
    for relative, expected in paths.items():
        path = root/relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, relative
        if relative.startswith(('app/', 'modules/')):
            assert path.suffix not in ('.py','.js','.cjs','.c','.cs','.ps1')
    pe = (root/'RF4-MF-Manager.exe').read_bytes()
    header = int.from_bytes(pe[0x3c:0x40],'little')
    assert pe[header:header+6]==b'PE\0\0d\x86'
    assert Path(sys.executable).resolve().is_relative_to(root/'runtime')
    assert all(str(Path(p).resolve()).casefold().startswith(str(root).casefold()) for p in sys.path)
    print(f'PASS PE x64, bundled interpreter and {len(paths)} content checksums',flush=True)


def verify_mf(manager, implementation, child):
    host = manager.host
    try:
        host.connect(child.pid)
        session = host.session
        assert host.exports.status()['broker']['physical_active']==0
        settings = manager.module_config('rf4.high-pressure')
        # Parse and compile the actual MF module source with bundled Frida.
        # This does not run the RF4-specific module on the owned test process.
        source = implementation.build(settings)
        assert source and str(manager.server.runtime)==settings['server_runtime']
        assert session.compile_script(source)
        host.disconnect()
        assert session.is_detached
    finally:
        if host.session is not None:
            host.disconnect()
    print('PASS bundled Frida, MF Session/Broker, high-pressure bytecode/agent assembly and cleanup',flush=True)


@contextmanager
def isolated_ports(manager):
    """Give the fixture its own endpoints so a user's active server stays running."""
    path = manager.root/'MODServer/default.json'
    original = path.read_bytes()
    active_port = portable_module.NATIVE_PORT
    reservations = [socket.socket() for _ in range(8)]
    try:
        for sock in reservations:
            sock.bind(('127.0.0.1',0))
        p_login,p_compat,p_realtime,p_tunnel,panel,p_gateway,p_game,native = [
            sock.getsockname()[1] for sock in reservations]
    finally:
        for sock in reservations:
            sock.close()
    addr = lambda port:f'127.0.0.1:{port}'
    config = json.loads(original.decode('utf-8-sig'))
    config['gateway'].update(login_addr=addr(p_login),login_compat_addr=addr(p_compat),
                             realtime_addr=addr(p_realtime),advertise_port=p_realtime,
                             obs_addr=addr(p_gateway))
    config['game']['obs_addr'] = addr(p_game)
    for key in ('gateway','game'):
        config[key]['tunnel']['addr'] = addr(p_tunnel)
    previous_panel = manager.settings['panel_port']
    manager.save_settings({**manager.settings,'panel_port':panel})
    portable_module.NATIVE_PORT = native
    manager.test_ports = (p_login,p_compat,p_realtime,p_tunnel,panel,p_gateway,p_game,native)
    path.write_text(json.dumps(config),encoding='utf-8')
    try:
        yield
    finally:
        path.write_bytes(original)
        portable_module.NATIVE_PORT = active_port
        manager.save_settings({**manager.settings,'panel_port':previous_panel})


def verify_server(manager, module, moved):
    ports = manager.test_ports
    assert_ports_free(ports)
    assert manager.server.status()['can_start']
    try:
        manager.server_action('start')
        until(lambda:manager.server.status()['running'])
        db = manager.server.runtime/'data/modserver.sqlite3'
        assert manager.server.loaded_config()['game']['friction_mod']['feedback'] is False
        assert manager.server.database() == ('SQLite 可读','服务端同步队列无积压')
        cap = (manager.server.runtime/'wear-native.cap').read_text(encoding='ascii')
        assert len(cap)==64
        publisher,_ = module.components()
        publisher.check_server_profile(portable_module.NATIVE_PORT,cap,publisher.R2_ID,True)
        with closing(sqlite3.connect(db,timeout=2)) as conn:
            if moved:
                assert conn.execute('SELECT value FROM portable_acceptance').fetchone()==('kept',)
            else:
                conn.execute('CREATE TABLE IF NOT EXISTS portable_acceptance (value TEXT)')
                conn.execute("INSERT INTO portable_acceptance SELECT 'kept' WHERE NOT EXISTS (SELECT 1 FROM portable_acceptance)")
                conn.commit()
        print('PASS real Launcher/Gateway/GameServer, SQLite, native-WEAR contract v5' +
              (' and pre-move player DB marker' if moved else ''),flush=True)
    finally:
        if manager.server.child is not None:
            manager.server_action('stop')
    until(lambda:not manager.server.owner()[1])
    assert not (manager.server.runtime/'wear-native.cap').exists()
    assert_ports_free(ports)
    print('PASS normal managed shutdown and port cleanup',flush=True)
    return db


def verify_migration(manager, db):
    original_root = manager.server.runtime
    migration_root = manager.root/'data/migration fixture'
    manager.save_settings({**manager.settings,'runtime':str(migration_root)})
    # Include committed WAL-only changes while the source process holds its handle.
    with closing(sqlite3.connect(db)) as original:
        assert original.execute('PRAGMA journal_mode=WAL').fetchone()==('wal',)
        original.execute("INSERT INTO portable_acceptance VALUES ('wal-only')")
        original.commit()
        manager.import_database(db)
        with closing(sqlite3.connect(migration_root/'data/modserver.sqlite3')) as copied:
            assert copied.execute('SELECT value FROM portable_acceptance').fetchall()==[('kept',),('wal-only',)]
        try:
            manager.import_database(db)
        except RuntimeError as exc:
            assert '未覆盖' in str(exc)
        else:
            raise AssertionError('overwrite was allowed')
        original.execute("DELETE FROM portable_acceptance WHERE value='wal-only'")
        original.commit()
    manager.save_settings({**manager.settings,'runtime':str(original_root)})
    stored = json.loads(manager.settings_path.read_text(encoding='utf-8'))
    assert not Path(stored['runtime']).is_absolute()
    assert not Path(stored['server']).is_absolute()
    print('PASS SQLite WAL-inclusive migration, existing DB protected, portable settings are relative',flush=True)


def verify_parameters(manager, module):
    print('Checking real live/restart parameter paths',flush=True)
    server = manager.server
    logfile = server.runtime/'logs/gameserver.log'
    active = {'log.level':'debug','log.format':'text','game.keepalive_interval_sec':3.5}
    for invalid in ({'game.keepalive_interval_sec':float('nan')},{'not_supported':True}):
        try:
            manager.save_server_parameters(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid server parameter was accepted')

    try:
        manager.server_action('start')
        until(lambda:server.status()['running'])
        assert server.parameters()['live'] is not None
        assert server.parameters()['active']['log.level']=='info'
        offset = logfile.stat().st_size
        manager.apply_server_parameter('bite_probability',.42)
        until(lambda:'运行参数已刷新' in logfile.read_bytes()[offset:].decode('utf-8','replace'))
        assert server.parameters()['live']['bite_probability']==.42
        with closing(sqlite3.connect(server.runtime/'data/modserver.sqlite3')) as conn:
            assert conn.execute("SELECT value FROM tunables WHERE key='bite_probability'").fetchone()==('0.42',)
        manager.save_server_parameters(active)
        assert server.parameters()['active']['log.level']=='info'
        assert server.parameters()['startup']==active
        manager.server_action('stop')
        manager.server_action('start')
        until(lambda:server.status()['running'])
        assert server.parameters()['active']==active
        assert server.parameters()['live']['bite_probability']==.42
        print('PASS real admin API, SQLite persistence, GameServer log confirms live reload; startup fields apply only after restart',flush=True)
    finally:
        if server.child is not None:
            manager.server_action('stop')
    until(lambda:not server.owner()[1])

    # The original offline profile must remain read-only. Use a real, local-only
    # config and the certificates previously generated by this isolated server.
    offline = manager.root/'data/upstream fixture'
    offline.mkdir(exist_ok=True)
    source = offline/'original.yaml'
    config = json.loads((manager.root/'MODServer/default.json').read_text(encoding='utf-8-sig'))
    config['game']['friction_mod']['feedback'] = True
    config['gateway']['cert_file'] = str(server.runtime/'certs/server.crt')
    config['gateway']['key_file'] = str(server.runtime/'certs/server.key')
    source.write_text(json.dumps(config),encoding='utf-8')
    unchanged = source.read_bytes()
    manager.save_settings({**manager.settings,'upstream':str(source)})
    next_start = {**active,'log.format':'json'}
    manager.save_server_parameters(next_start)
    try:
        manager.server_action('start')
        until(lambda:server.status()['running'])
        assert server.parameters()['active']==next_start
        assert server.parameters()['live']['bite_probability']==.42
        assert source.read_bytes()==unchanged
        assert server.loaded_config()['game']['friction_mod']['feedback'] is False
        publisher,_ = module.components()
        publisher.check_server_profile(portable_module.NATIVE_PORT,(server.runtime/'wear-native.cap').read_text(encoding='ascii'),publisher.R2_ID,True)
        until(lambda:b'"level":"INFO"' in logfile.read_bytes())
        print('PASS upstream preflight, read-only source, real JSON logging, retained hot parameters and unchanged wear contract',flush=True)
    finally:
        if server.child is not None:
            manager.server_action('stop')
    manager.save_settings({**manager.settings,'upstream':''})
    manager.save_server_parameters({})


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('--moved',action='store_true')
    args = p.parse_args()
    root = args.root.resolve()
    verify_package(root)
    manager = PortableManager(root)
    manager.scan()
    assert manager.scan_errors==[]
    assert set(manager.registry)=={'rf4.high-pressure','rf4.fish-hud'}
    manifest = manager.registry['rf4.high-pressure']
    assert manifest['entry_path'].suffix=='.pyc'
    assert not manifest.get('tools')
    implementation = import_module(manifest)
    assert not hasattr(implementation,'tool')
    child = subprocess.Popen([sys.executable,'-I','-B','-c','import time; time.sleep(60)'],
                             creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        verify_mf(manager,implementation,child)
    finally:
        child.terminate()
        child.wait(timeout=10)
    with isolated_ports(manager):
        db = verify_server(manager,implementation,args.moved)
        if not args.moved:
            verify_migration(manager,db)
            verify_parameters(manager,implementation)


if __name__=='__main__':
    main()

