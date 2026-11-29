"""Deterministic adaptation of pinned MF2 bodies; no runtime pin generation."""
from pathlib import Path
import json,hashlib
C=Path(__file__).resolve().parent;M=C.parent;F=M.parent
MF2=F/'mf1h4e14/mf2/integrated-candidate'
def build(identity,checks,environment='RF4_READONLY',owned_targets=None):
 broker=(C/'src/shared_hook_broker.js').read_text(encoding='utf-8-sig')
 if environment=='RF4_READONLY':
  original=(MF2/'reel/reel_readonly_agent.js').read_text(encoding='utf-8-sig')
  # Replace only the physical registration sink, not callbacks or object reads.
  source=original.replace('return Interceptor.attach(address,','return __mf3CaptureAttach(address,')
  if source==original or source.count('__mf3CaptureAttach(address,')!=2:raise RuntimeError('MF2_CAPTURE_MARKER')
  if source.count("emit('ready',")!=1:raise RuntimeError('MF2_READY_MARKER')
  source=source.replace("emit('ready',","emit('mf3-source-prepared',")
  config=dict(schema=1,session_id=identity['session_id'],pid=identity['pid'],creation_ticks=identity['creation_ticks'],dll_path=identity['dll_path'],prechecks=checks)
  if source.count('__REEL_CONFIG__')!=1:raise RuntimeError('MF2_RENDER_MARKER')
  source=source.replace('send(', '__mf3SourceSend(')
  source=source.replace('__REEL_CONFIG__',json.dumps(config,separators=(',',':')))
  targets={k:dict(address=hex(int(identity['module_base'],16)+rva),rva=rva) for k,rva in [('widget',0x6330c0),('probe',0x504cf1)]}
 else:
  if environment!='OWNED_CONTROLLED' or not owned_targets:raise RuntimeError('OWNED_SOURCE_REQUIRED')
  targets=owned_targets
  source='''const ownedTimer=setInterval(()=>{},250);
__mf3CaptureAttach(ptr(mf3cfg.targets.widget.address),{onEnter(){this.ownedMarker=String(this.context.rcx);},onLeave(){if(!this.ownedMarker)throw Error("ENTER_STATE_LOST");void this.context.rax;}});
__mf3CaptureAttach(ptr(mf3cfg.targets.probe.address),function(){const native=String(this.context.rax);let error=null;try{void Object.create(this).context.rax;}catch(e){error=String(e);}if(!error||!error.includes("InvocationContext"))throw Error("BASELINE_NOT_REPRODUCED");mf3Envelope("invocation-proof",{native_register:native,clone_error:error});});
rpc.exports={quiesce(){clearInterval(ownedTimer);return {ok:true,detached_hooks:0,cleared_timers:1};}};
'''
 cfg=dict(session_id=identity['session_id'],pid=identity['pid'],creation_ticks=identity['creation_ticks'],dll_sha256=identity['dll_sha256'],environment=environment,targets=targets)
 pre=(C/'src/bridge_prelude.js').read_text(encoding='utf-8-sig').replace('__MF3_CONFIG__',json.dumps(cfg,separators=(',',':')))
 tail=(C/'src/bridge_exports.js').read_text(encoding='utf-8-sig')
 result=broker+'\n'+pre+'\n'+source+'\n'+tail
 for forbidden in ('writeFloat(', 'writePointer(', 'writeByteArray(', 'Memory.patchCode(', 'xmm1','0xe264c0'):
  if forbidden.lower() in result.lower():raise RuntimeError('READONLY_POLICY:'+forbidden)
 return result

