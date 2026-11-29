# MF-3 真实多 MOD 集成候选准备报告

结论：MF3_READY_FOR_RF4_MULTIMOD_REGRESSION=true。仅离线准备通过；RF4_MULTIMOD_TEST=PENDING_AUTHORIZATION，RF4_ATTACH_EXECUTED=false，OS_DETACH_ATTESTED=false。

## 整体接线

同一个C++ FrameworkHost → 原 ModuleServices / ConfigStore / DataBus → 签名的进程内管道适配 → 原 MF3 Shared Hook Broker → 单 Frida Session → 冻结MF2 safe_cleanup → 冻结ObservedLauncher进程退出/Spool认证。

未复制FrameworkHost或Broker：CMake直接编译mf3/candidate/src/framework.cpp，直接包含mf3/candidate的IModule/ModuleServices；Broker直接读取原mf3/candidate/shared_hook_broker.js，SHA不变。本候选仅对原DataBus作独立覆盖，新增可选只读来源及provenance字段，默认注册仍只接收Synthetic。普通模块不能经ModuleServices伪造physical来源；真实入口经当前OS进程实例、磁盘SHA、入口字节、同Session独立identity脚本验证后才能投递。DataBus仍明确不具有游戏对象身份认证能力；LiveUnverified与Synthetic严格分开，production_identity_pass始终false。

三个模块按hud→metrics→reel顺序启动，metrics依赖hud。HUD/Reel共享Widget租约，Reel/Metrics共享Probe租约，共4逻辑租约、2物理Hook。角色映射只属于本次测试装配，不是通用Host/Broker的固定角色。当前测试模块不是完整HUD GUI或S/M/F采样器。

MF2原Agent的对象读取、类型、字段、寄存器列表、限频、缓存失效及业务回调体不变；生成适配只将物理attach委托给Broker、准备消息与实际Hook Ready分离、send委托到只读证据转发。完整差异见evidence/MF2_AGENT_ADAPTATION.diff。代码读内存表达式序列与原Agent逐项一致；未新增游戏地址或Hook。

只使用GameAssembly+0x6330C0(entry)与+0x504CF1(instruction)。后者由原Broker以函数式Probe传给Interceptor.attach，不会重新包装成CallListener。当前DLL仍固定4.0.25034，SHA256为8a6d9e6c1375d03cbd215881bb2f1e92be3b4a8a34a990eb7c9f4a7379344971。

## 两层事件及来源

1. 原始物理Hook事件：native.widget/native.probe，携带session、PID、creation_ticks、DLL SHA、RVA、物理调用计数、事件序号和各模块的租约代际。仅证明已批准回调来源，不宣称有效Fish或完整原生对象权限。
2. source.widget/source.reel：只转发原Agent已经验证的Widget绑定及直接Probe Reel候选字段（set/widget/reel/model/torpedo）。C++模块不解引用这些地址；来源、对象载荷、消费者及代际在DELIVERY中分别记录。定时重发候选仍留在原日志，不能冒充新的物理Probe或直接合格证据。Reel仍为candidate_only，非完整Fish身份。

停止Reel时撤销其订阅和两租约；HUD/Metrics保留两个物理资源。Reel重新启动代际为2。排队事件既受原Bus token上界约束，也受事件携带的租约代际检查，不能投给新实例。注册/启停由同一个Host执行，不允许模块自行Attach。

## 安全入口与生命周期

- 新签名入口diagnostic_once_1d.py复用MF2的OS身份、PE入口验证、CIM进程普查evaluate、历史实例检查。唯一普查适配为严格核对当前候选入口后，把exact script路径用于既有venv父启动器认证；没有宽泛白名单或放宽Python冲突。
- 原共享E14 attempts目录继续独占落锁，本候选run目录也独占落锁。旧实例、历史锁、错误SHA、入口冲突、未知/多个客户端一律阻断。Worker有一次性nonce、request文件SHA、local/global marker检查，并在Attach前再次读取当前OS身份与入口。拒绝调用者自给旧对象地址。
- 只有操作者另行取得主控实机授权后才使用--execute-after-approval。离线环境归属由操作者确认；本候选不扩大网络端点研究。
- 观察窗10秒，3秒停Reel，6秒重启；Worker看门狗35秒不变。Quiesce/Unload/Detach/Shutdown仍直接调用冻结MF2实现，原3/4/5/6秒限时不变。超时后不并发调用后续API，不自动重试或强杀游戏。
- Spool继续使用冻结安全策略：8MiB单文件、256MiB剩余空间、增长监测、独占文件创建、无自动删除。run目录保留MF2_FIX_*命名以直接复用历史保留策略，但报告stage为MF-3。输出文件finality UNKNOWN，不伪造EOF。
- 整体关闭逆依赖释放逻辑资源，Broker最后使用者释放物理资源，再由原Quiesce清空来源与原timer，然后Unload/Detach/Shutdown。quiesce ACK同时核对真实Broker attach/detach数与活跃资源，捕获句柄的逻辑计数不能代替物理释放证据。
- 仍保留清理后代码快照；入口恢复、API ACK和Worker退出均不自动认证OS Detach。

## 离线验收（不重复既有11+6或MF2历史矩阵）

最终自有进程证据：E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3\rf4-candidate\evidence\OFFLINE_20261119_200921_004795

同一session_runtime、同一Native EXE、同一Broker及同一MF2清理链在自建目标完成10秒全流程。自建目标只含无害导出，单独标OWNED_CONTROLLED，不能作为RF4来源通过最终判定。

- 单Session；两个物理Hook各真实命中66次。
- 三阶段租约4→2→4，物理注册始终2、释放始终0，直到整体关闭。
- 原生模块状态Running/Running/Running → Running/Stopped/Running → Running/Running/Running；Reel代际1→2。
- DataBus实际投递：{"hud": [21, 18, 27], "reel": [28, 0, 36], "metrics": [7, 6, 9]}；publish=88，callback delivered=152。
- 最终订阅0、租约0、物理detach2、active0；原生Core退出0，Worker独立确认自然退出0，无终止请求。
- 原MF2 Identity Unload、Quiesce、Business Unload、Detach、Shutdown均API_RETURNED，inflight=false。没有将模拟ACK当作该真实Frida证据。
- 12项有针对性的拒绝/判定检查通过：环境降级拒绝、缺少停用时事件NOT_EXERCISED、停用模块收到事件拒绝、旧代际拒绝、未完成API拒绝、返回码不替代自然退出、重复物理注册拒绝、Synthetic降级拒绝、精确父启动器检查及其他观察器拒绝等。
- 2项独立载荷协议检查通过：合格字段投递和旧代际隔离；错误RF4 SHA在资源请求前拒绝。该两项使用模拟后端ACK、不安装Hook，不能计作真实RF4载荷验收。
- 原Agent读表达式一致、生成源Node语法、完整指纹校验均通过。
- 实际自有native进程的加载模块记录确认MSVCP140/VCRUNTIME140/VCRUNTIME140_1/ucrtbase，并将实际CRT文件SHA纳入清单；Frida17.26.2的Python源码、_frida.pyd、Python EXE/运行DLL均固定校验。

开发中仅补齐必要诊断：载荷协议首次测试发现stale_drops缺少输出，补充只读统计后通过；依赖探针首次在native loader未完成前查询失败，改为等待自有程序首个资源请求后再读自身模块。未进行RF4重试。所有原始运行目录保留。依赖探针旧expected_probe_exit标签见补充更正文件，原模块路径和SHA证据不变。

## 冻结基线与签入

MF2已有真实活跃成功目录保持有效：E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf1h4e14\mf2\integrated-candidate\runs\MF2_FIX_20261119_110336_352748。基线摘要另存evidence/MF2_ACTIVE_BASELINE.json。冻结R4/Agent、MF2实现、MF3已接受Host/Broker及全部旧证据/尝试锁均未改动。

新候选清单SHA256：129edb2b88c454ef422ae96f1ed8a212d2792f4dfd4f65c09f1640181861b225
Native EXE SHA256：de1e03192f2b4c57e2fbfa66ce77c549ed5535ed90601bcd590b2895440d22f9
复用Broker SHA256：20a23be33fdbe28c6480a1a3fe82cae1dc6bec2807b4bef16852d635b3d17745
MF2冻结清单：d953206aae72c10c2852fe1f10f2057e175bcac0354ecd6ad35b8abcfbe68a4d
本候选固定27个文件与59个冻结/运行依赖。每次入口和Worker都核对，不在运行时自动重生成或接受指纹。旧候选清单备份保留。SHA用于主控审核签入，不依赖可编辑Ready文件作为授权。

## 文件与差异

- src/multimod_runtime.cpp / build/Release/mf3_multimod_runtime.exe：唯一Host中的三个只读测试模块、明确来源入口与状态输出。
- include/rf4_mod/v1/data_bus.hpp / src/data_bus.cpp：原Bus独立覆盖，差异在evidence/data_bus.*.diff；不改原MF3。
- agent_builder.py / src/bridge_prelude.js / bridge_exports.js：复用冻结Agent/Broker的拼接适配、逻辑租约、原生证据转发；不增加对象读取。
- session_runtime.py：单Session与Native管道接线，MF2 API清理直接复用。
- diagnostic_once_1d.py / census_guard.py / integrity.py：独占前检、原普查策略小适配、签名与最终结果核对。
- CMakeLists、tests、tools：独立构建、最小验证及人工离线签入工具。签入脚本不由运行入口调用。
- CANDIDATE_MANIFEST.json、evidence/CANDIDATE_SEAL.json、READY_FOR_RF4_MULTIMOD_REGRESSION.json、原始验收记录与差异。

## 一次真实测试判定

PASS 必须同时具备：RF4_READONLY来源、实际独立确认Worker自然退出0、单Session、三模块/三阶段状态与4→2→4租约一致、物理注册2/释放2、停用Reel期间零投递而HUD有投递、重启后代际2正常投递、两个消费者收到同一实际Widget事件、Metrics实际收到Probe事件、合格Widget载荷进入HUD、重启后直接Reel候选载荷进入Reel、全部清理ACK且无inflight与错误。OS Detach另列false。

BLOCKED：任何前置/指纹/实例/入口/历史锁失败，源身份或载荷错误、旧代际被错误接收、重复Hook、停止模块收到消息、Agent异常、原生Host异常、API/Worker退出未确认或共享资源未收束。不自动重试、不清锁。

NOT_EXERCISED：清理与结构安全均通过，但任一阶段缺少必要真实事件，或未取得合格Widget/Reel载荷，无法证明完整场景。不能拿单模块或仅清理成功冒充多MOD通过；不自动扩大10秒或再次Attach。

## 待主控授权的一次性命令

不应在此次离线任务中执行。先正常重启到清单签入时间之后的全新离线客户端，进入钓场正常视角，确保原生UI可见并关闭其他观察器。执行后立即回游戏，前约15秒每约1秒正常切换装备渔轮的鱼竿，覆盖10秒观察窗的三阶段。无需上鱼、锁轮或高负荷。

```powershell
Run-Copy {
    $candidate = 'E:\RF4-Go-Project\RF4-OverloadFish_System\research\MOD-FRAMEWORK\mf3\rf4-candidate'
    $seal = '129edb2b88c454ef422ae96f1ed8a212d2792f4dfd4f65c09f1640181861b225'
    $clients = @(Get-Process -Name rf4_x64 -ErrorAction SilentlyContinue)
    if ($clients.Count -ne 1) { throw '需要唯一、全新且已获授权的离线RF4客户端' }
    if (-not $clients[0].Path) { throw '无法确定客户端路径，停止' }
    $dll = Join-Path (Split-Path -Parent $clients[0].Path) 'GameAssembly.dll'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    Write-Host '请立即回到钓场正常视角；前15秒每约1秒正常切换装备渔轮的鱼竿。无需上鱼或高负荷。'
    & 'E:\RF4-Go-Project\RF4-Fishing-HUD-DATA\.build-venv\Scripts\python.exe' `
        -B "$candidate\diagnostic_once_1d.py" --execute-after-approval `
        --manifest-sha256 $seal --pid $clients[0].Id --dll $dll
    if ($LASTEXITCODE -ne 0) { throw '未通过或未充分触发；保留证据并停止，不重试、不清锁' }
}
```

证据保留于本候选runs/MF2_FIX_*；退出0=PASS，3=NOT_EXERCISED，2=BLOCKED。没有提供自动重采路径。完成准备后停止，等待主控授权。
