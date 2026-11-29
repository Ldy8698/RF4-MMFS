"""Focused new wiring checks; does not repeat MF3 11+6 or RF4 tests."""
from pathlib import Path
import sys,json,subprocess,os,datetime,hashlib
C=Path(__file__).resolve().parents[1];MF2=C.parents[1]/'mf1h4e14/mf2/integrated-candidate'
sys.path.insert(0,str(C));sys.path.insert(1,str(MF2))
import integrity

def run(seal):
 integrity.check(seal)
 folder=C/'evidence'/('OFFLINE_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));folder.mkdir(exist_ok=False)
 from agent_builder import build
 fake=dict(session_id='a'*32,pid=1234,creation_ticks='134395597558213138',dll_path='C:\\NOT_A_REAL_CLIENT\\GameAssembly.dll',module_base='0x180000000',dll_sha256='8a6d9e6c1375d03cbd215881bb2f1e92be3b4a8a34a990eb7c9f4a7379344971')
 original=(MF2/'reel/reel_readonly_agent.js').read_text(encoding='utf-8-sig')
 code=build(fake,[])
 # No game Attach here. Verify candidate makes no new memory read expression.
 import re
 reads=lambda s:re.findall(r'\.(read[A-Za-z0-9_]+)\(',s)
 assert reads(code)==reads(original),'OBJECT_READ_SCOPE_CHANGED'
 assert code.count('Interceptor.attach(')==0 # broker uses injected interceptor
 assert '__mf3CaptureAttach(address,' in code
 fixture=folder/'RF4_GENERATED_OFFLINE_ONLY.js';fixture.write_text(code)
 syntax=subprocess.run(['node','--check',str(fixture)],capture_output=True,text=True);assert syntax.returncode==0,syntax.stderr
 # Synthetic input cannot be silently admitted as a live RF4 source; exact
 # module generations and source environment are checked by final assessment.
 bad=dict(status='OBSERVATION_COMPLETE',environment='OWNED_CONTROLLED')
 assert integrity.assess(bad,{},'RF4_READONLY')=='BLOCKED'
 # Worker normal-exit and serial API ACK are independently required.
 assert integrity.assess(dict(status='BLOCKED',environment='RF4_READONLY'),{},'RF4_READONLY')=='BLOCKED'
 env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',TEMP=str(C/'build/tmp'),TMP=str(C/'build/tmp'),E14_DIAGNOSTIC_FILE=str(folder/'api-threads.jsonl'))
 import e14_runtime as e14
 launcher=e14.ObservedLauncher(folder/'controller.jsonl',output_mode='files')
 response=launcher([sys.executable,'-B',str(C/'tests/owned_worker.py'),str(folder),seal],capture_output=True,text=True,timeout=35,env=env)
 result=json.loads((folder/'MULTIMOD_WORKER_RESULT.json').read_text())
 status=integrity.assess(result,launcher.witness,'OWNED_CONTROLLED')
 record=dict(status=status,owned_only=True,RF4_ATTACH_EXECUTED=False,worker=launcher.witness,source_scope_check='PASS',syntax='PASS',manifest_sha256=seal,result=str(folder/'MULTIMOD_WORKER_RESULT.json'))
 (folder/'OFFLINE_RESULT.json').write_text(json.dumps(record,indent=2));(C/'evidence/LATEST.json').write_text(json.dumps(dict(folder=str(folder),status=status),indent=2))
 assert response.returncode==0 and status=='PASS', (response.returncode,status,result.get('error'))
 integrity.check(seal)
 print(json.dumps(dict(status='MF3_RF4_WIRING_OFFLINE_PASS',evidence=str(folder),RF4_ATTACH_EXECUTED=False)))
if __name__=='__main__':run(sys.argv[1])
