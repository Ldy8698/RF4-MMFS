from pathlib import Path
C=Path(r'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3/rf4-candidate')
p=C/'src/bridge_prelude.js';s=p.read_text().replace("h.handle.detach();mf3Handles.delete(id);", "if(h.handle.detach()!==true)throw Error('MF3_RELEASE_NOT_CONFIRMED');mf3Handles.delete(id);");p.write_text(s)
p=C/'src/multimod_runtime.cpp';s=p.read_text();s=s.replace('widget=0,set=0,reel=0,model=0,torpedo=0','widget=0,set=0,reelAddress=0,model=0,torpedo=0').replace('>>widget>>set>>reel>>model>>torpedo','>>widget>>set>>reelAddress>>model>>torpedo').replace('need(set && reel && model && torpedo','need(set && reelAddress && model && torpedo').replace('{"reel",reel},{"model",model}', '{"reel",reelAddress},{"model",model}')
s=s.replace('<<",\\\"identity_pass\\\":false}"<<std::endl;\n };', '<<",\\\"stale_drops\\\":{\\\"hud\\\":"<<hud->stale<<",\\\"reel\\\":"<<reel->stale<<",\\\"metrics\\\":"<<metrics->stale<<"},\\\"identity_pass\\\":false}"<<std::endl;\n };')
p.write_text(s)
