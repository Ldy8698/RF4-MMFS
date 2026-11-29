from pathlib import Path
C=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate')
p=C/'src/multimod_runtime.cpp';s=p.read_text();old='   <<"]},\\\"identity_pass\\\":false}"<<std::endl;';new='   <<"]},\\\"stale_drops\\\":{\\\"hud\\\":"<<hud->stale<<",\\\"reel\\\":"<<reel->stale<<",\\\"metrics\\\":"<<metrics->stale<<"},\\\"identity_pass\\\":false}"<<std::endl;';assert old in s;s=s.replace(old,new);p.write_text(s)
p=C/'diagnostic_once_1d.py';s=p.read_text().replace("try:report['target_after']=target.snapshot()", """try:
    report['target_after']=target.snapshot()
    if report.get('identity'):
     identity=report['identity']
     report['code_after']=target.hook_code_snapshot(int(identity['module_base'],16),identity['module_image_bytes'])""").replace("after=None,limitation='NO_COMPLETE_INDEPENDENT_RESOURCE_PROOF'", "after=report.get('code_after'),limitation='ENTRY_BYTES_DO_NOT_PROVE_ALL_RESOURCES_RELEASED'")
p.write_text(s)
