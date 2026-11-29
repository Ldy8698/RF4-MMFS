"""Windows regression for the Qt desktop manager, without attaching RF4."""
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QPushButton

from manager_backend import Manager, ServerControl, archive_extract, clean
from mf_manager import Window, apply_theme

ROOT = Path(__file__).resolve().parent


def until(predicate, seconds=35, pump=False):
    limit = time.monotonic()+seconds
    while time.monotonic()<limit:
        if pump:
            QApplication.processEvents()
        if predicate():
            return
        time.sleep(.04)
    raise AssertionError('timed out waiting for observed state')


def ports(count):
    sockets = [socket.socket() for _ in range(count)]
    try:
        for sock in sockets:
            sock.bind(('127.0.0.1',0))
        return [s.getsockname()[1] for s in sockets]
    finally:
        for sock in sockets:
            sock.close()


class BackendTests(unittest.TestCase):
    def test_module_directory_zip_config_and_reversible_uninstall(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app = Manager(root)
            source = root/'trusted-source'
            source.mkdir()
            (source/'module.json').write_text(json.dumps(
                dict(id='fixture.test',schema=1,name='Fixture',version='1.0',defaults={'count':1})))
            (source/'module.py').write_text("def build(config): return 'fixture'")
            app.install(source)
            self.assertEqual(app.snapshot()['modules'][0]['version'],'1.0')
            app.configure('fixture.test',{'count':3})
            app.host.modules['fixture.test'] = object()
            with self.assertRaisesRegex(RuntimeError,'先停用'):
                app.uninstall('fixture.test')
            app.host.modules.clear()
            app.uninstall('fixture.test')
            self.assertEqual(app.snapshot()['modules'],[])
            self.assertEqual(len(list((root/'uninstalled').iterdir())),1)
            archive = root/'fixture.zip'
            with zipfile.ZipFile(archive,'w') as target:
                for file in source.iterdir():
                    target.write(file,'fixture.test/'+file.name)
            app.install(archive)
            self.assertEqual(app.module_config('fixture.test')['count'],3)
            with self.assertRaisesRegex(ValueError,'已安装'):
                app.install(archive)
            new_data = root/'custom data'
            app.save_settings({**app.settings,'data':str(new_data),'theme':'dark'})
            self.assertEqual(app.host.data_root,new_data)
            app.configure('fixture.test',{'count':5})
            reopened = Manager(root)
            reopened.scan()
            self.assertEqual(reopened.module_config('fixture.test')['count'],5)
            self.assertEqual(Manager(root).settings['theme'],'dark')

    def test_archive_escaping_paths_and_log_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('../outside','module/CON.txt','module/drive:c','module\\escape','/absolute','one./module.json'):
                with self.subTest(name=name):
                    file = root/'invalid.zip'
                    with zipfile.ZipFile(file,'w') as archive:
                        member = zipfile.ZipInfo(name)
                        member.filename = name
                        archive.writestr(member,b'invalid')
                    with self.assertRaises(ValueError):
                        archive_extract(file,root/'module')
            self.assertFalse((root/'outside').exists())
            app = Manager(root)
            app.note('ERROR','MODServer','已创建默认管理员 admin/secret',
                     {'Authorization':'Bearer sensitive','error':'token=credential'})
            content = app.log_path.read_text(encoding='utf-8')
            for secret in ('secret','sensitive','credential'):
                self.assertNotIn(secret,content)
            self.assertEqual(clean({'auth':[{'password':'a'}]}),{'auth':[{'password':'[已隐藏]'}]})
            self.assertEqual(Manager(root).logs[-1]['level'],'ERROR')

    def test_failed_module_autoload_and_cleanup_lifecycle(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            module = root/'modules/fixture.failure'
            module.mkdir(parents=True)
            (module/'module.json').write_text('{"schema":1,"id":"fixture.failure"}')
            (module/'module.py').write_text('raise RuntimeError("fixture failure")')
            app = Manager(root)
            app.scan()
            with self.assertRaisesRegex(RuntimeError,'Connect MF'):
                app.enable('fixture.failure')
            self.assertIn('Connect MF',app.snapshot()['modules'][0]['error'])
            app.host.modules['good'] = object()
            app.host.events.put(('good',{'review':'complete'}))
            with patch.object(app.host,'disable',side_effect=lambda key:app.host.modules.pop(key)):
                app.poll()
            self.assertNotIn('good',app.host.modules)
            self.assertEqual(app.logs[-2]['message'],'complete')

    def test_real_launcher_status_stop_restart_and_sqlite(self):
        server_package = ROOT.parent.parent/'MODServer/local-runtime'
        if not (server_package/'bin/launcher.exe').is_file():
            self.skipTest('source workspace MODServer runtime not available')
        with tempfile.TemporaryDirectory(prefix='mf-server-owned-') as folder:
            runtime = Path(folder)
            panel,login,login_compat,realtime,gw_obs,game_obs,tunnel = ports(7)
            addr = lambda port:f'127.0.0.1:{port}'
            config = json.loads((ROOT.parents[1]/'tools/windows/default.json').read_text(encoding='utf-8-sig'))
            admin_password = secrets.token_hex(32)
            config['admin'].update(password=admin_password,jwt_secret=secrets.token_hex(32))
            psk = secrets.token_hex(32)
            config['gateway'].update(login_addr=addr(login),login_compat_addr=addr(login_compat),
                                     realtime_addr=addr(realtime),advertise_port=realtime,obs_addr=addr(gw_obs))
            config['game']['obs_addr'] = addr(game_obs)
            for service in ('game','gateway'):
                config[service]['tunnel'].update(addr=addr(tunnel),psk=psk)
            config['launcher']['hosts_switch'] = False
            profile = runtime/'config.yaml'
            profile.write_text(json.dumps(config),encoding='utf8')
            settings = dict(server=str(server_package/'Start-MODServer.ps1'),runtime=str(runtime),panel_port=panel)
            adapter = ServerControl(settings)
            env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('RF4_','WEAR01_','LOCAL_FATIGUE_'))}
            with (runtime/'evidence.log').open('wb') as out:
                launcher = subprocess.Popen(
                    [str(server_package/'bin/launcher.exe'),'-config',str(profile),
                     '-static-db',str(server_package/'server_data/static.sqlite3'),
                     '-panel-addr',addr(panel),'-admin-user',config['admin']['username'],
                     '-admin-pass',admin_password,'-smoke-services'],stdin=subprocess.PIPE,
                    stdout=out,stderr=subprocess.STDOUT,cwd=runtime,env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                try:
                    until(lambda: adapter.status().get('running'))
                    self.assertEqual(adapter.owner(),(launcher.pid,True))
                    self.assertEqual(adapter.status()['database'],'SQLite 可读')
                    self.assertEqual(adapter.status()['sync'],'服务端同步队列无积压')
                    other = ServerControl({**settings,'runtime':str(runtime/'other')})
                    self.assertEqual(other.owner(),(None,True))
                    with self.assertRaisesRegex(RuntimeError,'归属未确认'):
                        other.stop()
                    adapter.stop()
                    until(lambda:adapter.status().get('can_start'))
                    adapter.start()
                    until(lambda:adapter.status().get('running'))
                    adapter.stop()
                    until(lambda:adapter.status().get('can_start'))
                except Exception:
                    out.flush()
                    print((runtime/'evidence.log').read_text(encoding='utf-8',errors='replace')[-6500:])
                    raise
                finally:
                    launcher.stdin.close()
                    returncode = launcher.wait(timeout=25)
                    self.assertEqual(returncode,0,(runtime/'evidence.log').read_text(encoding='utf-8',errors='replace')[-8000:])

    def test_sync_queue_reports_states_without_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            db = root/'data/modserver.sqlite3'
            db.parent.mkdir()
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE fight_wear_batches (status integer)')
                conn.executemany('INSERT INTO fight_wear_batches VALUES (?)',[(0,),(1,),(1,),(2,),(3,)])
            conn.close()
            before = db.read_bytes()
            adapter = ServerControl(dict(runtime=str(root),panel_port=9500,server=''))
            self.assertEqual(adapter.database(),('SQLite 可读','待提交 1 · 待发送 2 · 未完成批次 1'))
            self.assertEqual(db.read_bytes(),before)


class DesktopTests(unittest.TestCase):
    def test_five_pages_filters_export_settings_and_close(self):
        app = QApplication.instance() or QApplication([])
        app.setStyle('Fusion')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manager = Manager(root)
            manager.note('ERROR','MODServer','测试错误',{'cause':'fixture error'})
            manager.note('INFO','MF','测试记录')
            apply_theme(app,'light')
            window = Window(manager,startup=False)
            window.show()
            until(lambda:window.future is None and window.log_sequence>=2,pump=True)
            self.assertEqual(window.pages.count(),5)
            for index in range(5):
                window.nav.setCurrentRow(index)
                QApplication.processEvents()
                self.assertEqual(window.pages.currentIndex(),index)
                self.assertTrue(window.pages.currentWidget().isVisible())
            window.theme.setCurrentIndex(1)
            self.assertEqual(app.palette().color(QPalette.Window).name(),'#111a26')
            window.resize(805,565)
            window.nav.setCurrentRow(3)
            window.level.setCurrentText('ERROR')
            window.source.setCurrentText('MODServer')
            window.filter_text.setText('fixture')
            self.assertEqual(window.table.rowCount(),1)
            window.table.selectRow(0)
            self.assertIn('fixture error',window.log_detail.toPlainText())
            output = root/'export.jsonl'
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(output),'JSON Lines')):
                window.export_logs()
            self.assertEqual(json.loads(output.read_text(encoding='utf-8'))['source'],'MODServer')
            window.nav.setCurrentRow(4)
            save = next(b for b in window.findChildren(QPushButton) if b.text()=='保存设置')
            QTest.mouseClick(save,Qt.LeftButton)
            until(lambda:manager.settings['theme']=='dark',pump=True)
            window.close()
            until(lambda:window.closed_clean,pump=True)
            self.assertFalse(window.isVisible())


if __name__=='__main__':
    unittest.main()

