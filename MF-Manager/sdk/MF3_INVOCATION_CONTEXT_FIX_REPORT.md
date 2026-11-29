# MF3 InvocationContext fix

RF4 history MF2_FIX_20261119_123633_358389 remains BLOCKED; no real RF4 retry performed. API cleanup returned but business exited 2. Duplicate stopped records make old aggregate cleanup_consistent false; raw cleanup ACK is preserved, not promoted to business success.

Root cause VERIFIED_RUNTIME: Frida native context accessor requires its real InvocationContext receiver. Object.create(original) inherits the accessor but supplies a non-native receiver. Real owned probe reads this.context.rax successfully; clone produces TypeError InvocationContext object expected. 48 paired examples are saved in E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3\rf4-candidate\evidence\OFFLINE_20261119_205802_380426. Previous owned fixture never accessed native registers and missed this boundary.

Independent candidate src/shared_hook_broker.js now invokes callbacks with the actual native receiver. Entry invocation frames are retained in original broker per-invocation records; each logical lease has a separate per-invocation slot. Observer-owned fields are restored around each callback, not kept on a shared clone or global lease state. Probe stays a function listener. Frozen original broker and MF2 unchanged. agent_builder now selects the candidate broker; only owned fixture adds register/clone proof. No game reads or hook addresses added.

Real Frida17.26.2 owned integration PASS: one session, two physical hooks, four logical leases; 4→2→4; Widget onEnter marker reaches onLeave; actual probe register read works; restart generation2; source/read-expression/syntax checks pass; final subscriptions/leases0, detach2; MF2 cleanup all returned, worker natural exit0. No old11+6/history matrix repeated. Raw evidence and candidate backups retained. sign_candidate verified frozen snapshot and re-included all current attempt locks; no lock deletion or automatic runtime repin.

Final manifest SHA256 5e5c57748d3943f958f4f05164ab07e77215acc5dab3eae9ad89a705c12454d5
MF3_READY_FOR_RF4_MULTIMOD_REGRESSION=true; RF4 game result pending authorization. OS_DETACH_ATTESTED=false. Command is RF4_ONCE_AFTER_APPROVAL.ps1.txt. PASS/BLOCKED/NOT_EXERCISED rules remain unchanged. Stop after any failure; no retry or lock clearing.
