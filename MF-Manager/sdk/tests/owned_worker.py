from pathlib import Path
import os,sys,json,secrets,subprocess,time,queue,threading
C=Path(__file__).resolve().parents[1];M=C.parent;F=M.parent;MF2=F/'mf1h4e14/mf2/integrated-candidate'
sys.path.insert(0,str(C));sys.path.insert(1,str(MF2))
import integrity

def main(folder,seal):
 integrity.check(seal);folder=Path(folder);nonce=secrets.token_hex(32)
 dll=F/'mf1h4e14/mf2/lifecycle-core/build/owned_target.dll'
 q=folder/'owned-target-request.json';q.write_text(json.dumps(dict(dll=str(dll),nonce=nonce)))
 err=(folder/'owned-target-stderr.txt').open('xb');target=None
 try:
  target=subprocess.Popen([sys._base_executable,'-B',str(C/'tests/owned_target.py'),str(q)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err,text=True,creationflags=subprocess.CREATE_NO_WINDOW)
  events=queue.Queue()
  def read():
   for line in target.stdout:events.put(line.strip())
  threading.Thread(target=read,daemon=True).start();claim=json.loads(events.get(timeout=4))
  if claim['pid']!=target.pid or claim['nonce']!=nonce:raise RuntimeError('OWNED_PID_NONCE')
  identity_mod=integrity.load(F/'mf1h4e7/self_owned_broker_probe.py','mf3_owned_os_identity')
  os_identity=identity_mod.windows_process_identity(target.pid)
  if os.path.normcase(os_identity['exe'])!=os.path.normcase(sys._base_executable):raise RuntimeError('OWNED_EXE')
  ident=dict(pid=target.pid,nonce=nonce,session_id=secrets.token_hex(16),creation_ticks=os_identity['creation_ticks'],dll_path=str(dll),dll_sha256=integrity.digest(dll),module_base=claim['base'],module_image_bytes=claim['size'],targets=claim['targets'])
  last=[-1.0]
  def stimulate(elapsed):
   if elapsed-last[0]<.45:return
   last[0]=elapsed;target.stdin.write('FAST\n');target.stdin.flush()
   if events.get(timeout=3)!='DONE':raise RuntimeError('OWNED_RESPONSE')
  import frida
  from session_runtime import runtime
  result=runtime(ident,'OWNED_CONTROLLED',folder,frida,[],claim['targets'],stimulate)
  target.stdin.write('STOP\n');target.stdin.flush();target.wait(timeout=4)
  if result['status']!='OBSERVATION_COMPLETE' or target.returncode!=0:raise RuntimeError('OWNED_RUNTIME_FAILED:'+repr(result))
 finally:
  if target is not None and target.poll() is None:target.kill();target.wait(timeout=4)
  err.close()
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
