"""One native host / one caller-verified Session adapter. No PID discovery."""
from pathlib import Path
import json,sys,os,time,threading,queue,subprocess,hashlib,importlib.util
C=Path(__file__).resolve().parent;M=C.parent;F=M.parent;MF2=F/'mf1h4e14/mf2/integrated-candidate'
sys.path.insert(0,str(MF2))
from agent_builder import build

def load(path,name):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m

def runtime(identity,environment,folder,frida,checks,owned_targets=None,stimulate=None):
 gate=load(MF2/'reel_gate.py','mf3_rf4_frozen_gate')
 folder=Path(folder);source=build(identity,checks,environment,owned_targets)
 (folder/'GENERATED_AGENT.js').write_text(source,encoding='utf-8')
 log_path=folder/('reel-pid-'+str(identity['pid'])+'-'+identity['session_id']+'.jsonl')
 output=log_path.open('x',encoding='utf-8',buffering=1)
 mutex=threading.Lock();event_queue=queue.Queue(maxsize=2048);terminal=threading.Event();prepared=threading.Event();ready=threading.Event()
 seq=0;size=0;session=None;script=None;core=None;unknown=False;identity_unload='NOT_CREATED';session_count=0
 module_generations={};lease_sets={};deliveries=[];native_rows=[];stages=[];source_events={};last_source_sequence=0;source_errors=[]
 result=dict(status='BLOCKED',environment=environment,session_count=0,OS_DETACH_ATTESTED=False,native_write=False,gameplay_enabled=False,agent_sha256=hashlib.sha256(source.encode()).hexdigest())
 def log(message):
  nonlocal seq,size
  with mutex:
   seq+=1;row=dict(host_monotonic=time.monotonic(),message=message,host_session_id=identity['session_id'],pid=identity['pid'],creation_ticks=identity['creation_ticks'],dll_sha256=identity['dll_sha256'])
   line=json.dumps(row,separators=(',',':'))+'\n';size+=len(line.encode())
   if size>gate.LOG_LIMIT-131072 and message.get('event') not in ('cleanup-step','cleanup-summary','stopped'):
    terminal.set();return
   if size>gate.LOG_LIMIT:terminal.set();return
   if output.closed:return
   output.write(line)
 def api(fn,timeout=3):
  nonlocal unknown
  if unknown:raise RuntimeError('API_INFLIGHT_NO_FURTHER_CALL')
  ok,value,error=gate.bounded(fn,timeout)
  if not ok:
   unknown=error=='TIMEOUT';raise RuntimeError('API_UNCONFIRMED:'+str(error))
  return value
 def received(message,*args):
  try:
   log(message)
   if message.get('type')=='error':source_errors.append('FRIDA_ERROR');terminal.set();return
   p=message.get('payload')
   if not isinstance(p,dict):raise RuntimeError('SOURCE_PAYLOAD')
   if p.get('event') in ('stopped','mf3-fatal'):terminal.set();source_errors.append(str(p));return
   if any(p.get(k)!=identity[k] for k in ('session_id','pid','creation_ticks')):raise RuntimeError('SOURCE_IDENTITY')
   event=p.get('event');source_events[event]=source_events.get(event,0)+1
   if event=='mf3-source-prepared':prepared.set()
   elif event=='ready':ready.set()
   elif event in ('mf3-hook-event','mf3-source-event'):event_queue.put_nowait(p)
  except Exception as ex:source_errors.append(repr(ex));terminal.set()
 def send(text,end='DONE'):
  if unknown:raise RuntimeError('API_INFLIGHT_CORE_COMMAND_REFUSED')
  core.stdin.write(text+'\n');core.stdin.flush();return collect(end)
 def collect(end):
  captured=[]
  for _ in range(1024):
   line=core_queue.get(timeout=4)
   if line is None:raise RuntimeError('CORE_EOF')
   if line.startswith('RESOURCE '):
    _,op,owner,key,kind=line.split();current=lease_sets.setdefault(owner,set())
    try:
     if op=='LEASE':
      if not current:module_generations[owner]=module_generations.get(owner,0)+1
      ok=api(lambda:script.exports_sync.lease(owner,key,kind,module_generations[owner]))
      if ok is True:current.add(key)
     elif op=='RELEASE':
      ok=api(lambda:script.exports_sync.release(owner,key))
      if ok is True:current.remove(key)
     else:raise RuntimeError('RESOURCE_OPERATION')
    except BaseException:
     core.stdin.write('FAIL\n');core.stdin.flush();raise
    core.stdin.write('ACK\n' if ok is True else 'FAIL\n');core.stdin.flush()
    if ok is not True:raise RuntimeError('RESOURCE_NOT_CONFIRMED')
   elif line.startswith(('STATUS ','DELIVERY ','HOST_READY ')):
    kind,payload=line.split(' ',1);value=json.loads(payload);native_rows.append(dict(kind=kind,value=value));captured.append(value)
    if kind=='DELIVERY':deliveries.append(value)
    if kind=='HOST_READY' and value['nonce']!=identity['nonce']:raise RuntimeError('CORE_NONCE')
    log(dict(event='mf3-native-'+kind.lower(),**value))
    if kind==end:return captured
   elif line==end:return captured
   else:raise RuntimeError('CORE_PROTOCOL:'+line[:256])
  raise RuntimeError('CORE_RESPONSE_LIMIT')
 def drain():
  nonlocal last_source_sequence
  for _ in range(256):
   try:p=event_queue.get_nowait()
   except queue.Empty:return
   n=p.get('event_sequence');key=p.get('key');g=p.get('generations')
   if (p.get('source')!='MF3_RUNTIME_READONLY' or p.get('environment')!=environment or p.get('dll_sha256')!=identity['dll_sha256'] or
       key not in ('widget','probe','widget-qualified','reel-qualified') or type(n)is not int or n<=last_source_sequence or type(p.get('phase')) is not int or not 0<=p['phase']<=2 or
       type(p.get('physical_sequence')) is not int or p['physical_sequence']<1 or not isinstance(g,dict) or
       any(type(g.get(owner))is not int or g[owner]<0 for owner in ('hud','reel','metrics'))):raise RuntimeError('SOURCE_ENVELOPE_INVALID')
   expected=identity['targets']['widget' if key in ('widget','widget-qualified') else 'probe']
   if p.get('hook_rva')!=expected['rva']:raise RuntimeError('SOURCE_RVA_MISMATCH')
   last_source_sequence=n
   objects=p.get('objects',{})
   addresses=[]
   for field in ('widget','set','reel','model','torpedo'):
    value=objects.get(field,'0x0')
    if not isinstance(value,str) or not value.startswith('0x') or len(value)>18:raise RuntimeError('OBJECT_ADDRESS_FORMAT')
    addresses.append(int(value,16))
   if key=='widget-qualified' and (p.get('qualification')!='NATIVE_WIDGET_CHAIN_VALIDATED' or not addresses[0] or not addresses[1]):raise RuntimeError('WIDGET_SOURCE_PAYLOAD')
   if key=='reel-qualified' and (p.get('qualification')!='NATIVE_REEL_CHAIN_CANDIDATE' or not all(addresses[1:])):raise RuntimeError('REEL_SOURCE_PAYLOAD')
   send(('EVENT %s %d %d %d %d %d %d %d '%(key,n,p['hook_rva'],p['physical_sequence'],g['hud'],g['reel'],g['metrics'],p['phase']))+' '.join(str(a) for a in addresses))
  if not event_queue.empty():raise RuntimeError('SOURCE_QUEUE_BUDGET')
 core_error=(folder/'native-core-stderr.txt').open('xb')
 try:
  # Caller supplies only a newly OS-verified, signed-request identity. RF4
  # caller rechecks source pins, memory entries and all locks before this point.
  device=frida.get_local_device()
  if environment=='RF4_READONLY':
   matches=[p for p in device.enumerate_processes() if p.pid==identity['pid'] and p.name.casefold()=='rf4_x64.exe']
   if len(matches)!=1:raise RuntimeError('FRIDA_TARGET_IDENTITY')
  session=api(lambda:device.attach(identity['pid']));session_count=1
  session.on('detached',lambda *args:(log(dict(event='frida-session-detached',args=[str(a) for a in args])),terminal.set()))
  if environment=='RF4_READONLY':identity_source=gate.IDENTITY_JS
  else:identity_source="const m=Process.getModuleByName('owned_target.dll');send({event:'mf4e-agent-identity',pid:Process.id,arch:Process.arch,module:{base:m.base.toString(),size:m.size,path:m.path}});"
  identity_script=api(lambda:session.create_script(identity_source));seen=threading.Event();observed={}
  identity_script.on('message',lambda msg,*a:(observed.update(msg.get('payload') or {}),seen.set(),log(msg)))
  api(identity_script.load)
  if not seen.wait(5):raise RuntimeError('FRIDA_IDENTITY_TIMEOUT')
  module=observed.get('module') or {}
  if (observed.get('pid')!=identity['pid'] or observed.get('arch')!='x64' or module.get('base')!=identity['module_base'] or module.get('size')!=identity['module_image_bytes'] or
      os.path.normcase(os.path.normpath(module.get('path','')))!=os.path.normcase(os.path.normpath(identity['dll_path']))):raise RuntimeError('FRIDA_OS_IDENTITY_MISMATCH')
  api(identity_script.unload,4);identity_unload='API_RETURNED'
  script=api(lambda:session.create_script(source));script.on('message',received);api(script.load)
  if environment=='OWNED_CONTROLLED':prepared.set()
  if not prepared.wait(8) or terminal.is_set():raise RuntimeError('SOURCE_PREPARATION_FAILED')
  core=subprocess.Popen([str(C/'build/Release/mf3_multimod_runtime.exe')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=core_error,text=True,creationflags=subprocess.CREATE_NO_WINDOW)
  core_queue=queue.Queue(maxsize=2048)
  def read_core():
   try:
    for line in core.stdout:core_queue.put(line.strip(),timeout=1)
   finally:core_queue.put(None,timeout=1)
  threading.Thread(target=read_core,daemon=True).start()
  targets=identity['targets']
  core.stdin.write('IDENTITY %s %s %d %s %s %d %d %s\n'%(environment,identity['session_id'],identity['pid'],identity['creation_ticks'],identity['dll_sha256'],targets['widget']['rva'],targets['probe']['rva'],identity['nonce']));core.stdin.flush()
  collect('HOST_READY');api(script.exports_sync.commit)
  if not ready.wait(1) or terminal.is_set():raise RuntimeError('READY_FAILED')
  start=time.monotonic();stages.append(dict(stage='all_running',at=start,status=api(script.exports_sync.status),native=send('STATUS now')[-1]))
  stopped_reel=False;restarted=False
  while time.monotonic()-start<10:
   if terminal.is_set():raise RuntimeError('SOURCE_OR_SESSION_STOPPED')
   elapsed=time.monotonic()-start
   if elapsed>=3 and not stopped_reel:
    drain();send('STOP reel');api(lambda:script.exports_sync.phase(1));stopped_reel=True
    stages.append(dict(stage='reel_stopped',at=time.monotonic(),status=api(script.exports_sync.status),native=send('STATUS now')[-1]))
   if elapsed>=6 and not restarted:
    drain();api(lambda:script.exports_sync.phase(2));send('START reel');restarted=True
    stages.append(dict(stage='reel_restarted',at=time.monotonic(),status=api(script.exports_sync.status),native=send('STATUS now')[-1]))
   if stimulate:stimulate(elapsed)
   drain();time.sleep(.025)
  if not stopped_reel or not restarted:raise RuntimeError('MODULE_CONTROL_NOT_EXERCISED')
  drain();before_close=api(script.exports_sync.status)
  native_final=send('CLOSE done','CLOSED')[-1];core.wait(timeout=4)
  if core.returncode!=0 or native_final['leases'] or native_final['subscriptions'] or not native_final['resources_confirmed']:raise RuntimeError('NATIVE_CLOSE_UNCONFIRMED')
  final_broker=api(script.exports_sync.status)
  if final_broker['broker']['physical_attach_count']!=2 or final_broker['broker']['physical_detach_count']!=2 or final_broker['broker']['physical_active'] or final_broker['broker']['logical_leases']:raise RuntimeError('BROKER_FINAL_UNCONFIRMED')
  cleanup=gate.safe_cleanup(script,session,log,identity_unload=identity_unload,frida_module=frida)
  result.update(status='OBSERVATION_COMPLETE' if cleanup['frida_api_ack'] else 'BLOCKED',session_count=session_count,cleanup=cleanup,
    before_close=before_close,broker_final=final_broker,native_final=native_final,stages=stages,deliveries=deliveries,native_rows=native_rows,
    source_events=source_events,source_errors=source_errors,native_exit=core.returncode,observed_seconds=time.monotonic()-start,
    sampling_window_seconds=10,production_identity_pass=False,closing_events_not_delivered=event_queue.qsize())
 except BaseException as ex:
  result.update(status='BLOCKED',error=repr(ex),session_count=session_count,inflight_api_unknown=unknown,source_errors=source_errors)
  # Never issue an overlapping cleanup API after a timeout. On known failure,
  # the ORIGINAL MF2 cleanup owns all remaining broker leases and source timer.
  if not unknown:
   result['cleanup']=gate.safe_cleanup(script,session,log,identity_unload=identity_unload,frida_module=frida)
  else:result['cleanup']=dict(frida_api_ack=False,inflight_api_unknown=True,reason='SKIPPED_PREVIOUS_INFLIGHT_TIMEOUT',os_detach_attested=False)
 finally:
  log(dict(event='stopped',reason='TIME_LIMIT' if result['status']=='OBSERVATION_COMPLETE' else 'HOST_ERROR',
   frida_api_ack=result.get('cleanup',{}).get('frida_api_ack',False),frida_runtime_shutdown=result.get('cleanup',{}).get('frida_runtime_shutdown'),
   inflight_api_unknown=result.get('cleanup',{}).get('inflight_api_unknown',unknown),os_detach_attested=False))
  if core is not None and core.poll() is None:core.kill();core.wait(timeout=4)
  core_error.close();output.close()
  (folder/'MULTIMOD_WORKER_RESULT.json').write_text(json.dumps(result,indent=2))
 return result
