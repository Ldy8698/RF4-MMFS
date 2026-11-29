/* MF-3 extension of E6 shared_hook_broker.js: arbitrary owners/resources,
 * one physical registration per pointer, lease generations, entry vs probe.
 * No attach/session, game-object discovery or native memory write here. */
function createSharedHookBroker(interceptor, notifyFault) {
 'use strict';
 const resources=new Map(); let closed=false, poisoned=false, attaches=0,detaches=0,generation=0;
 const moduleErrors=[]; const physicalHits=Object.create(null);
 function fatal(kind,err) {
  poisoned=true;closed=true;
  try {notifyFault({scope:'SESSION',kind,error:String(err)});}catch(_){}
 }
 function invoke(lease,phase,frame,args,slot={}) {
  if(closed || !lease.active || typeof lease.callbacks[phase]!=='function')return;
  const saved=new Map();
  for(const key of Object.keys(frame)) saved.set(key,frame[key]);
  try {
   for(const [key,value] of Object.entries(slot.state||{}))frame[key]=value;
   lease.callbacks[phase].call(frame,args);
  }
  catch(e) {
   // Only this owner is disabled. Physical release occurs at the next safe
   // host control point, not recursively inside an Interceptor callback.
   if(moduleErrors.length>=32) {fatal('MODULE_ERROR_LIMIT',e);return;}
   moduleErrors.push({owner:lease.owner,generation:lease.generation,kind:'MODULE_CALLBACK',error:String(e)});
   for(const r of resources.values()) for(const l of r.leases.values())
    if(l.owner===lease.owner) l.active=false;
  }
  finally {
   const state={};
   for(const key of Object.keys(frame))if(!saved.has(key)) {state[key]=frame[key];delete frame[key];}
   for(const [key,value] of saved)frame[key]=value;
   slot.state=state;
  }
 }
 function acquire(owner,target,kind,callbacks) {
  if(closed || typeof owner!=='string' || !/^[a-z0-9_.-]{1,64}$/.test(owner))throw Error('BROKER_CLOSED_OR_OWNER');
  if(kind!=='entry' && kind!=='instruction' && kind!=='native-entry') throw Error('HOOK_KIND_INVALID');
  if(!callbacks || (kind==='instruction' && (typeof callbacks.onEnter!=='function' || callbacks.onLeave)))throw Error('HOOK_SHAPE_INVALID');
  if(kind==='native-entry' && (!(callbacks.onEnter instanceof NativePointer) ||
      callbacks.onEnter instanceof NativeCallback || callbacks.onEnter.isNull() || callbacks.onLeave))
    throw Error('NATIVE_CALLBACK_REQUIRED');
  const key=target.toString(); let r=resources.get(key);
  if(r && (r.kind!==kind || kind==='native-entry'))throw Error('INCOMPATIBLE_HOOK_KIND');
  if(r && r.leases.has(owner))throw Error('DUPLICATE_OWNER_LEASE');
  if(!r && resources.size>=32)throw Error('RESOURCE_LIMIT');
  if(r && r.leases.size>=32)throw Error('LEASE_LIMIT');
  const lease={owner,callbacks,active:true,generation:++generation};
  if(!r) {
   let original=null;
   // Save the live code before Frida patches this exact entry. Some legacy
   // test doubles and boundary addresses cannot supply a complete snapshot.
   try {
    const bytes=target.readByteArray(16);
    if(bytes!==null)original=new Uint8Array(bytes).slice();
   }catch(_){}
   r={kind,leases:new Map(),physical:null,activeSpans:0,original};resources.set(key,r);
   r.leases.set(owner,lease);
   try {
    if(kind==='native-entry') {
     r.physical=interceptor.attach(target,{onEnter:callbacks.onEnter});
    } else if(kind==='instruction') {
     // MF-2: pass a FUNCTION, never {onEnter}, for an internal instruction.
     r.physical=interceptor.attach(target,function() {
      physicalHits[key]=(physicalHits[key]||0)+1;
      for(const l of Array.from(r.leases.values())) invoke(l,'onEnter',this);
     });
    } else {
     r.physical=interceptor.attach(target,{
      onEnter(args) {
       physicalHits[key]=(physicalHits[key]||0)+1;
       r.activeSpans++;const frames=[];this.__mf3Frames=frames;
       for(const l of Array.from(r.leases.values())) {
        if(!l.active)continue;
        const f=this;const slot={};frames.push({lease:l,frame:f,slot});invoke(l,'onEnter',f,args,slot);
       }
      },
      onLeave(ret) {
       try {
        if(!this.__mf3Frames) {fatal('MISSING_ENTER_FRAME','NO_ENTER');return;}
        for(const f of this.__mf3Frames)invoke(f.lease,'onLeave',this,ret,f.slot);
       }finally {r.activeSpans--;}
      }
     });
    }
    attaches++;
   }catch(e) {fatal('ATTACH_UNCONFIRMED',e);throw e;}
  }else r.leases.set(owner,lease);
  return {detach(){return release(owner,target);}};
 }
 function release(owner,target) {
  if(poisoned)throw Error('SHARED_RESOURCE_UNCONFIRMED');
  const key=target.toString(),r=resources.get(key);if(!r || !r.leases.has(owner))return false;
  const l=r.leases.get(owner);l.active=false;
  // Strict: do not certify last physical release while a native entry span lives.
  if(r.leases.size===1) {
   if(r.activeSpans!==0) {fatal('NATIVE_SPAN_INFLIGHT',r.activeSpans);throw Error('NATIVE_SPAN_INFLIGHT');}
   try {r.physical.detach();detaches++;resources.delete(key);}
   catch(e) {fatal('DETACH_UNCONFIRMED',e);throw e;}
  }else r.leases.delete(owner);
  return true;
 }
 function releaseOwner(owner) {
  for(const [key,r] of Array.from(resources.entries())) if(r.leases.has(owner))release(owner,ptrFrom(key));
 }
 // Deactivate immediately. Defer only the last physical detach while a
 // native entry is still on-stack; preserve the strict release() contract.
 function drainLease(owner,target) {
  if(poisoned)throw Error('SHARED_RESOURCE_UNCONFIRMED');
  const r=resources.get(target.toString()), lease=r?.leases.get(owner);
  if(!lease)return true;
  lease.active=false;
  if(r.leases.size===1 && r.activeSpans!==0)return false;
  return release(owner,target);
 }
 function drainOwner(owner) {
  let complete=true;
  for(const [key,r] of Array.from(resources.entries())) {
   if(r.leases.has(owner) && !drainLease(owner,ptrFrom(key)))complete=false;
  }
  return complete;
 }
 // Avoid a global NativePointer dependency in offline tests.
 function ptrFrom(key) {return {toString(){return key;}};}
 function originalCode(target,count) {
  if(poisoned)throw Error('SHARED_RESOURCE_UNCONFIRMED');
  if(!Number.isInteger(count)||count<1||count>16)throw Error('INVALID_PROLOGUE_LENGTH');
  const r=resources.get(target.toString());
  if(!r)return target.readByteArray(count);
  if(!r.original||r.original.length<count)throw Error('ORIGINAL_PROLOGUE_UNCONFIRMED');
  return r.original.slice(0,count).buffer;
 }
 function quiesce() {
  closed=true;if(poisoned)throw Error('SHARED_RESOURCE_UNCONFIRMED');
  for(const [key,r] of Array.from(resources.entries()))for(const owner of Array.from(r.leases.keys()))release(owner,ptrFrom(key));
  return status();
 }
 function status() {
  return {physical_attach_count:attaches,physical_detach_count:detaches,physical_active:resources.size,
   logical_leases:Array.from(resources.values()).reduce((n,r)=>n+r.leases.size,0),
   physical_hits:{...physicalHits},
   active_spans:Array.from(resources.values()).reduce((n,r)=>n+r.activeSpans,0),
   module_errors:moduleErrors.slice(0,32),faulted:poisoned,closed};
 }
 return {acquire,release,releaseOwner,drainLease,drainOwner,originalCode,quiesce,status};
}
if(typeof module!=='undefined')module.exports={createSharedHookBroker};


