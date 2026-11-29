from pathlib import Path
import sys,json,hashlib,importlib.util
C=Path(__file__).resolve().parent;M=C.parent;F=M.parent;MF2=F/'mf1h4e14/mf2/integrated-candidate';ROOT=F.parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(MF2))
import candidate_integrity

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def check(seal):
 manifest=C/'CANDIDATE_MANIFEST.json'
 if not isinstance(seal,str) or len(seal)!=64 or digest(manifest)!=seal:raise RuntimeError('MF3_CANDIDATE_SEAL_MISMATCH')
 m=json.loads(manifest.read_text(),object_pairs_hook=candidate_integrity.unique_object)
 for name,pin in m['files'].items():
  p=C/name;p.resolve(strict=True).relative_to(C.resolve(strict=True))
  if p.is_symlink() or digest(p)!=pin:raise RuntimeError('MF3_CANDIDATE_DEPENDENCY:'+name)
 for name,pin in m['frozen_dependencies'].items():
  p=Path(name)
  if p.is_symlink() or digest(p)!=pin:raise RuntimeError('FROZEN_DEPENDENCY_CHANGED:'+name)
 candidate_integrity.check(m['mf2_manifest_sha256'])
 if m['hooks']!=[0x6330c0,0x504cf1] or m['seconds']!=10 or m['native_write'] is not False or m['gameplay_enabled'] is not False:raise RuntimeError('SAFETY_PROFILE_CHANGED')
 return m

def load(path,name):
 s=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(s);sys.modules[name]=mod;s.loader.exec_module(mod);return mod

def assess(worker,witness,environment):
 if worker.get('status')!='OBSERVATION_COMPLETE' or worker.get('environment')!=environment:return 'BLOCKED'
 c=worker.get('cleanup',{});b=worker.get('broker_final',{}).get('broker',{});n=worker.get('native_final',{})
 if (not c.get('frida_api_ack') or c.get('inflight_api_unknown') or worker.get('session_count')!=1 or worker.get('native_exit')!=0 or
     not witness.get('process_wait_returned') or not witness.get('exit_before_termination') or witness.get('worker_exit_code')!=0 or witness.get('termination_requested') or
     b.get('physical_attach_count')!=2 or b.get('physical_detach_count')!=2 or b.get('physical_active')!=0 or b.get('logical_leases')!=0 or b.get('faulted') or b.get('module_errors') or
     n.get('leases')!=0 or n.get('subscriptions')!=0 or not n.get('resources_confirmed') or worker.get('source_errors')):return 'BLOCKED'
 rows=worker.get('deliveries',[])
 phases={owner:{i:set() for i in range(3)} for owner in ('hud','reel','metrics')}
 for r in rows:
  if r.get('environment')!=environment or r.get('origin')!='LIVE_UNVERIFIED_READONLY' or r.get('identity_pass') is not False:return 'BLOCKED'
  owner=r['owner'];phase=r['phase'];generation=r['generation']
  if generation!=(2 if owner=='reel' and phase==2 else 1):return 'BLOCKED'
  if r.get('topic','').startswith('native.'):phases[owner][phase].add(r['event_sequence'])
 if phases['reel'][1]:return 'BLOCKED'
 if not (phases['hud'][0]&phases['reel'][0]) or not phases['hud'][1] or not (phases['hud'][2]&phases['reel'][2]) or not any(phases['metrics'].values()):return 'NOT_EXERCISED'
 stages=worker.get('stages',[])
 if [s.get('stage') for s in stages]!=['all_running','reel_stopped','reel_restarted']:return 'BLOCKED'
 for stage,count in zip(stages,[4,2,4]):
  bstage=stage.get('status',{}).get('broker',{})
  if bstage.get('logical_leases')!=count or bstage.get('physical_active')!=2 or bstage.get('physical_attach_count')!=2 or bstage.get('physical_detach_count')!=0:return 'BLOCKED'
 for stage,reel_state,leases in zip(stages,[1,2,1],[4,2,4]):
  ns=stage.get('native',{})
  if ns.get('module_count')!=3 or ns.get('module_states')!={'hud':1,'reel':reel_state,'metrics':1} or ns.get('leases')!=leases:return 'BLOCKED'
 if n.get('generations')!={'hud':1,'reel':2,'metrics':1}:return 'BLOCKED'
 before=worker.get('before_close',{}).get('broker',{})
 if before.get('physical_attach_count')!=2 or before.get('physical_detach_count')!=0:return 'BLOCKED'
 if environment=='RF4_READONLY' and (not any(r.get('owner')=='hud' and r.get('topic')=='source.widget' and r.get('object_set') for r in rows) or
    not any(r.get('owner')=='reel' and r.get('topic')=='source.reel' and r.get('phase')==2 and r.get('generation')==2 and r.get('object_set') for r in rows)):return 'NOT_EXERCISED'
 if environment=='RF4_READONLY' and (worker.get('source_events',{}).get('widget-ready',0)<1 or worker.get('source_events',{}).get('reel-candidate',0)<1):return 'NOT_EXERCISED'
 return 'PASS'
