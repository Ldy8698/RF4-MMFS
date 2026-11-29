"""Owned Windows fixture, never starts or attaches RF4."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

from mf_host import ROOT, FrameworkHost, discover, import_module, read_data, save_data

SOURCE = r"""
const win=Process.getModuleByName('kernel32.dll');
const address=win.getExportByName('GetCurrentProcessId');
const call=new NativeFunction(address,'uint32',[]);
const shared=createSharedHookBroker();
shared.acquire('worker',address,'entry',{onEnter(){send({hook:'hit'});}});
setInterval(()=>{},250);
rpc.exports.ping=()=>call();
"""


class FrameworkWorkflow(unittest.TestCase):
    def test_real_module_build(self):
        directory = ROOT.parents[1]/'Modules/High-Pressure'
        candidate = json.loads((directory/'module.json').read_text(encoding='utf-8-sig'))
        self.assertEqual(candidate['id'],'rf4.high-pressure')
        candidate.update(directory=directory,entry_path=directory/candidate['entry'])
        implementation=import_module(candidate)
        source=implementation.build(candidate['defaults'])
        self.assertNotIn('function createSharedHookBroker(',source)
        self.assertNotIn('Interceptor.attach(',source)
        subprocess.run(['node','-'],input='new Function('+json.dumps(source)+');',
                       encoding='utf-8',text=True,check=True)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            runtime=path/'research/LOCK-BC-V2.4/play-runtime-final-wear'
            runtime.mkdir(parents=True)
            (runtime/'wear-native.cap').touch()
            self.assertEqual(implementation.resolve_server_runtime(str(path)),runtime.resolve())
            self.assertEqual(implementation.resolve_server_runtime(str(runtime)),runtime.resolve())
            profile=next(candidate['directory'].glob('payload/research/LOCK-BC-V2.4/short-window/C_SMOOTH*.json'))
            config=json.loads(profile.read_text(encoding='utf-8-sig'))
            config['charge']['maxRate']=9
            (path/'r21-profile.json').write_text(json.dumps(config),encoding='utf-8')
            assembled=import_module(candidate).build({'_data':str(path)})
            self.assertIn('"sustained_max": 9',assembled)
            self.assertIn(json.dumps(str(path/'hud-layout.json')),assembled)

    def test_two_modules_one_session_shared_resource_and_local_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('broker.js','agent.js'):
                (root/name).write_bytes((ROOT/name).read_bytes())
            for key in ('fixture.alpha','fixture.beta'):
                module=root/'modules'/key
                module.mkdir(parents=True)
                (module/'module.json').write_text(json.dumps({'id':key,'schema':1,'defaults':{'value':1}}))
                (module/'module.py').write_text('def build(config):\n    return '+repr(SOURCE)+'\n')
            save_data(root/'data','fixture.alpha',{'value':7})
            registry,errors=discover(root/'modules')
            self.assertEqual(errors,[])
            self.assertEqual(read_data(root/'data','fixture.alpha',registry['fixture.alpha'])['value'],7)
            self.assertEqual(read_data(root/'data','fixture.beta',registry['fixture.beta'])['value'],1)
            child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'])
            host=FrameworkHost(root)
            try:
                host.connect(child.pid)
                session=host.session
                with self.assertRaises(RuntimeError):
                    host.connect(child.pid)
                observer=threading.Event()
                host.subscribe('fixture.beta',lambda key,row: observer.set() if key=='fixture.alpha' and row.get('hook') else None)
                for key,manifest in registry.items():
                    host.enable(manifest,read_data(root/'data',key,manifest))
                self.assertEqual(host.modules['fixture.alpha'].call('ping'),child.pid)
                self.assertTrue(observer.wait(2))
                self.assertEqual(host.exports.status()['broker']['physical_active'],1)
                self.assertEqual(host.exports.status()['broker']['logical_leases'],2)
                host.disable('fixture.alpha')
                self.assertIs(host.session,session)
                self.assertEqual(host.exports.status()['broker']['logical_leases'],1)
                self.assertEqual(host.modules['fixture.beta'].call('ping'),child.pid)
                host.enable(registry['fixture.alpha'],{'value':7})
                self.assertIs(host.session,session)
                self.assertEqual(host.exports.status()['broker']['physical_attach_count'],1)
                host.disable('fixture.alpha')
                host.disable('fixture.beta')
                status=host.exports.status()['broker']
                self.assertEqual(status['physical_active'],0)
                self.assertEqual(status['physical_attach_count'],status['physical_detach_count'])
                host.disconnect()
                self.assertTrue(session.is_detached)
            finally:
                if host.session is not None:
                    host.disconnect()
                child.terminate()
                child.wait(timeout=5)


if __name__=='__main__':
    unittest.main(verbosity=2)
