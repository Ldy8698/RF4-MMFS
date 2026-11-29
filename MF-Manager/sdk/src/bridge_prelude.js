// One existing MF3 broker, with MF2 business callback bodies captured unchanged.
const mf3cfg=__MF3_CONFIG__;
const mf3Callbacks=new Map(),mf3Handles=new Map(),mf3Counts=Object.create(null);
let mf3Phase=0,mf3EventSequence=0,mf3Closed=false,mf3SourceRpc=null,mf3Ready=false;
const mf3Errors=[];
const mf3Broker=createSharedHookBroker(Interceptor,e=>{mf3Errors.push(e);send({event:'mf3-fatal',session_id:mf3cfg.session_id,error:e});});
function mf3Key(address) {
 for(const [key,value] of Object.entries(mf3cfg.targets))if(ptr(value.address).equals(address))return key;
 throw Error('MF3_UNKNOWN_TARGET');
}
function __mf3CaptureAttach(address,callbacks) {
 const key=mf3Key(address);if(mf3Callbacks.has(key))throw Error('MF3_CALLBACK_DUPLICATE');
 if((key==='probe')!==(typeof callbacks==='function'))throw Error('MF3_INSTRUCTION_SHAPE');
 mf3Callbacks.set(key,callbacks);
 return {detach(){
  for(const [id,h] of Array.from(mf3Handles.entries()))if(h.key===key){if(h.handle.detach()!==true)throw Error('MF3_RELEASE_NOT_CONFIRMED');mf3Handles.delete(id);}
 }};
}
function mf3Envelope(event,fields) {
 send({event,source:'MF3_RUNTIME_READONLY',session_id:mf3cfg.session_id,pid:Process.id,
  creation_ticks:mf3cfg.creation_ticks,dll_sha256:mf3cfg.dll_sha256,environment:mf3cfg.environment,
  ...fields});
}
const mf3LastEmit={widget:0,probe:0};
function mf3Observe(key) {
 if(!mf3Ready || mf3Closed)return;
 const t=Date.now();if(key==='probe' && t-mf3LastEmit.probe<100)return;
 mf3LastEmit[key]=t;
 const generations={hud:0,reel:0,metrics:0};
 for(const h of mf3Handles.values())if(h.key===key)generations[h.owner]=h.moduleGeneration;
 mf3Envelope('mf3-hook-event',{event_sequence:++mf3EventSequence,key,phase:mf3Phase,
  hook_rva:mf3cfg.targets[key].rva,physical_sequence:mf3Broker.status().physical_hits[mf3cfg.targets[key].address]||0,
  generations,qualification:'RAW_HOOK_ORIGIN_ONLY'});
}
function mf3Lease(owner,key,kind,moduleGeneration) {
 const roles={hud:{widget:true},reel:{widget:true,probe:true},metrics:{probe:true}};
 if(mf3Closed || !roles[owner] || !roles[owner][key] || !Number.isSafeInteger(moduleGeneration) || moduleGeneration<1)throw Error('MF3_LEASE_DENIED');
 if(kind!==(key==='widget'?'entry':'instruction'))throw Error('MF3_KIND');
 const id=owner+':'+key;if(mf3Handles.has(id))throw Error('MF3_DUPLICATE_LEASE');
 const business=mf3Callbacks.get(key);if(!business)throw Error('MF3_SOURCE_NOT_PREPARED');
 const callback={onEnter(args){
  mf3Counts[id]=(mf3Counts[id]||0)+1;
  if(owner==='hud' && key==='widget')business.onEnter.call(this,args);
  if(owner==='reel' && key==='probe')business.call(this);
  if(owner==='metrics' && key==='probe')mf3Observe(key);
 }};
 if(key==='widget')callback.onLeave=function(ret){
  if(owner==='hud'){business.onLeave.call(this,ret);mf3Observe(key);}
 };
 const handle=mf3Broker.acquire(owner,ptr(mf3cfg.targets[key].address),kind,callback);
 mf3Handles.set(id,{handle,key,owner,moduleGeneration});return true;
}
function mf3Release(owner,key) {
 const id=owner+':'+key,h=mf3Handles.get(id);if(!h)return false;
 if(h.handle.detach()!==true)throw Error('MF3_RELEASE_NOT_CONFIRMED');mf3Handles.delete(id);return true;
}
function mf3Status(){return {broker:mf3Broker.status(),logical_counts:{...mf3Counts},phase:mf3Phase,
 identities:{session_id:mf3cfg.session_id,pid:Process.id,environment:mf3cfg.environment},errors:[...mf3Errors],
 targets:mf3cfg.targets,ready:mf3Ready};}
function __mf3SourceSend(payload) {
 // Forward the original evidence without reading another native field.
 if(mf3Ready && !mf3Closed && payload && (payload.event==='widget-ready' ||
     (payload.event==='reel-candidate' && Array.isArray(payload.torpedo_registers) && payload.torpedo_registers.length))) {
  const widget=payload.event==='widget-ready',key=widget?'widget':'probe';
  const generations={hud:0,reel:0,metrics:0};
  for(const h of mf3Handles.values())if(h.key===key)generations[h.owner]=h.moduleGeneration;
  mf3Envelope('mf3-source-event',{event_sequence:++mf3EventSequence,key:widget?'widget-qualified':'reel-qualified',phase:mf3Phase,
   hook_rva:mf3cfg.targets[key].rva,physical_sequence:mf3Broker.status().physical_hits[mf3cfg.targets[key].address]||0,
   generations,qualification:widget?'NATIVE_WIDGET_CHAIN_VALIDATED':'NATIVE_REEL_CHAIN_CANDIDATE',
   objects:{widget:payload.widget||'0x0',set:payload.selected_set||'0x0',reel:payload.reel||'0x0',model:payload.model||'0x0',torpedo:payload.torpedo||'0x0'},
   candidate_only:true,identity_pass:false});
 }
 send(payload);
}
