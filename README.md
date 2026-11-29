# RF4-MMFS

RF4-MMFS 是面向 Russian Fishing 4 本地离线环境的社区 MOD 框架。MF Manager 管理会话和独立模块。高压博鱼和 Fish Fight HUD 通过 MF 共享游戏事件。MODServer 是独立的 Go 服务端。玩家数据存放于本地运行目录。

| 组件 | 用途与源码 |
| --- | --- |
| MF Manager | [Python 管理器和 FrameworkHost](MF-Manager/manager)、[JS DataBus 与 Broker](MF-Manager/manager/agent.js)、[C++ SDK](MF-Manager/sdk)、[生产桥接](MF-Manager/bridge) |
| High-Pressure | [高压搏鱼模块](Modules/High-Pressure/README.md)，以现有 ZIP 分发 |
| Fish-Fight-HUD | [搏鱼 HUD 模块](Modules/Fish-Fight-HUD/README.md)，以现有 ZIP 分发 |
| MODServer | [Go 源码、协议与持久化](MODServer/internal)、[入口](MODServer/cmd)、[构建脚本](MODServer/build.ps1)、[配置模板](MODServer/config.example.yaml) |

## 玩家下载

- [MF Manager Windows x64](https://github.com/Ldy8698/RF4-MMFS/releases/tag/MF-Manager-v1.0.0)
- [MODServer Windows x64](https://github.com/Ldy8698/RF4-MMFS/releases/tag/MODServer-v1.0.0)
- [Fish Fight HUD ZIP](Modules/Fish-Fight-HUD/RF4-Fish-Fight-HUD-MF.zip)
- [High-Pressure ZIP](Modules/High-Pressure/RF4-HighPressure-MF-Module.zip)

先解压管理器和服务器，再在管理器设置中选择服务端的 launcher.exe。模块通过「拓展模块 → 导入 ZIP」安装。

## 开发与许可

Windows 工具链、组件构建和本地资源准备见[构建指南](docs/BUILD.md)。许可证与权限待核对项见[第三方声明](docs/THIRD-PARTY.md)。MODServer 源码基于 [RF4 Server Simulator](https://github.com/OpenFisherCommunity/rf4_server_simulator)，上游 [MIT 许可证](MODServer/LICENSE)随对应源码保留。MF Manager、MF Framework 与 C++ SDK 的已确认原创代码采用 [MIT](MF-Manager/LICENSE)。各组件及素材的许可分别记录。

## 公开发布准备

源码审查范围为 MF Manager、MF Framework、C++ SDK 和 MODServer。两款玩法扩展沿用独立 ZIP 分发。

本地审查状态和完整回归见 [验收记录](docs/REVIEW.md)。[授权矩阵](LICENSE-MATRIX.md) 与 [BLOCKED 文件清单](docs/BLOCKED-ASSETS.md) 记录了需要权利人确认的代码和资源。公开检出可以独立编译 SDK 与 Go 源码，完整可运行组合仍需按构建指南准备有权使用的本地输入。

[待签认的授权事项](docs/OPEN-SOURCE-AUTHORIZATION.md)记录组件许可与分发边界。
