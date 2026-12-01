# RF4-MMFS

RF4-MMFS 是面向 Russian Fishing 4 本地离线环境的社区 MOD 框架。MF Manager 负责连接游戏、管理 MF 会话和装载扩展。MODServer 是可单独运行的本地 Go 服务端。玩家数据保存在各自的运行目录。

[核心组件](#核心组件) · [快速开始](#快速开始) · [拓展模块菜单](#拓展模块菜单) · [开发与许可](#开发与许可)

## 核心组件

| 组件 | 功能与源码 | Windows x64 |
| --- | --- | --- |
| MF Manager / MF Framework | [管理器与 FrameworkHost](MF-Manager/manager) · [生产桥接](MF-Manager/bridge) · [C++ SDK](MF-Manager/sdk) | [下载管理器](https://github.com/Ldy8698/RF4-MMFS/releases/tag/MF-Manager-v1.0.0) |
| MODServer | [Go 服务端](MODServer/internal) · [程序入口](MODServer/cmd) · [构建脚本](MODServer/build.ps1) · [配置模板](MODServer/config.example.yaml) | [下载服务端](https://github.com/Ldy8698/RF4-MMFS/releases/tag/MODServer-v1.0.0) |

## 快速开始

1. 解压 MF Manager，双击 `RF4-MF-Manager.exe`。
2. 需要本地服务端时，解压 MODServer，在管理器的「设置」里选择服务端 `bin/launcher.exe`，再从管理器启动。
3. 如需扩展功能，从下面的模块目录选择 ZIP，在管理器中打开「拓展模块 → 导入 ZIP」。

## 拓展模块菜单

以下模块按需安装。下载 ZIP 后，在 MF Manager 中选择「拓展模块 → 导入 ZIP」。

| 索引 | 模块 | 功能 | 运行要求 | 下载 |
| :---: | :--- | :--- | :--- | :---: |
| [001](Modules/Fish-Fight-HUD/README.md) | Fish Fight HUD | 实时显示鱼的疲劳、体力和疲劳增长速率，支持调整 HUD 布局。 | MF Manager | [ZIP](Modules/Fish-Fight-HUD/RF4-Fish-Fight-HUD-MF.zip) |
| [002](Modules/High-Pressure/README.md) | High-Pressure 3.0.7 | 提供锁轮势能、疲劳增幅和装备附加磨损。 | MF Manager、支持 `STACK_20` 的 MODServer | [ZIP](Modules/High-Pressure/RF4-HighPressure-MF-Module-3.0.7.zip) |

## 开发与许可

Windows 工具链、组件构建和本地资源准备见[构建指南](docs/BUILD.md)。MF Manager、MF Framework 与 C++ SDK 的已确认原创代码采用 [MIT](MF-Manager/LICENSE)。MODServer 源码基于 [RF4 Server Simulator](https://github.com/OpenFisherCommunity/rf4_server_simulator)，保留上游 [MIT 许可证](MODServer/LICENSE)。两款玩法扩展沿用独立 ZIP 分发。

[验收记录](docs/REVIEW.md) · [第三方声明](docs/THIRD-PARTY.md) · [授权矩阵](LICENSE-MATRIX.md) · [本地构建输入](docs/BLOCKED-ASSETS.md) · [授权记录](docs/OPEN-SOURCE-AUTHORIZATION.md)
