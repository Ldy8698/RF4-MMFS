from pathlib import Path
C=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate')
p=C/'tools/review_flags.py';s=p.read_text().replace('p.parents[4]','p.parents[3]');p.write_text(s)
p=C/'tools/native_dependencies.py';s=p.read_text().replace("expected_probe_exit='IDENTITY_REQUIRED'", "expected_probe_exit='HOST_START_FAILURE_NO_RESOURCE_ACK'");p.write_text(s)
p=C/'src/multimod_runtime.cpp';s=p.read_text()
s=s.replace('<<",\\\"resources_confirmed\\\":"', '<<",\\\"module_count\\\":"<<host.module_count()<<",\\\"module_states\\\":{\\\"hud\\\":"<<static_cast<int>(host.module_state("hud"))<<",\\\"reel\\\":"<<static_cast<int>(host.module_state("reel"))<<",\\\"metrics\\\":"<<static_cast<int>(host.module_state("metrics"))<<"}"\n   <<",\\\"resources_confirmed\\\":"')
old=' std::cout<<"HOST_READY {\\\"modules\\\":[\\\"hud\\\",\\\"metrics\\\",\\\"reel\\\"],\\\"session_owner\\\":\\\"MF2_WORKER_ADAPTER\\\",\\\"nonce\\\":\\\""<<nonce<<"\\\"}"<<std::endl;'
new=''' std::cout<<"HOST_READY {\\\"modules\\\":[";
 for(std::size_t i=0;i<host.start_order().size();++i){if(i)std::cout<<",";std::cout<<"\\\""<<host.start_order()[i]<<"\\\"";}
 std::cout<<"],\\\"session_owner\\\":\\\"MF2_WORKER_ADAPTER\\\",\\\"nonce\\\":\\\""<<nonce<<"\\\"}"<<std::endl;'''
assert old in s;s=s.replace(old,new);p.write_text(s)
p=C/'session_runtime.py';s=p.read_text();s=s.replace("status=api(script.exports_sync.status)))", "status=api(script.exports_sync.status),native=send('STATUS now')[-1]))")
p.write_text(s)
p=C/'integrity.py';s=p.read_text().replace("if n.get('generations')!=", """for stage,reel_state,leases in zip(stages,[1,2,1],[4,2,4]):
  ns=stage.get('native',{})
  if ns.get('module_count')!=3 or ns.get('module_states')!={'hud':1,'reel':reel_state,'metrics':1} or ns.get('leases')!=leases:return 'BLOCKED'
 if n.get('generations')!=""");p.write_text(s)
