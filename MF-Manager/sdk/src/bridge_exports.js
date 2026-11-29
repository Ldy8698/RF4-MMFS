mf3SourceRpc=rpc.exports;
if(mf3Callbacks.size!==2)throw Error('MF3_SOURCE_CALLBACK_SET');
rpc.exports={
 lease:mf3Lease,release:mf3Release,status:mf3Status,
 phase(value){if(!Number.isSafeInteger(value)||value<0||value>2||value<mf3Phase)throw Error('MF3_PHASE');mf3Phase=value;return mf3Status();},
 commit(){const s=mf3Status();if(s.broker.physical_attach_count!==2||s.broker.physical_active!==2||s.broker.logical_leases!==4||s.errors.length)throw Error('MF3_READY_RESOURCES');mf3Ready=true;mf3Envelope('ready',{hooks:['0x6330c0','0x504cf1'],native_write:false,gameplay_enabled:false,registered_modules:3});return mf3Status();},
 quiesce(reason){
  mf3Ready=false;mf3Closed=true;
  // Original MF2 Quiesce clears original timer and source references. Captured
  // handles only delegate to the SAME broker; no second native Hook owner.
  const original=mf3SourceRpc.quiesce(reason);
  const broker=mf3Broker.quiesce();
  return {...original,ok:original.ok && broker.physical_attach_count===2 && broker.physical_detach_count===2 &&
   broker.physical_active===0 && broker.logical_leases===0 && broker.active_spans===0 && !broker.faulted,
   detached_hooks:broker.physical_detach_count,broker,logical_counts:{...mf3Counts}};
 }
};
