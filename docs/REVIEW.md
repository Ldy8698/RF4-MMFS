# 本地源码审查

源码来源为开发者维护版。README、打包路径适配、依赖清单和排除规则属于本次整理。GitHub 原 main 与两个 v1.0.0 标签是本地历史基线。两个已跟踪模块 ZIP 留在原位置，保留玩家下载链接。

## 排除清单

- Python 虚拟环境、wheel 缓存、pyc、Unity Library、编译产物、调试缓存、测试场景输出。
- 游戏 EXE、DLL，玩家数据库和 data，运行配置、私钥、能力令牌、TLS 文件、日志。
- 许可待核查的图标、美术、Unity Bundle、Go wire 二进制和静态数据库保留给本地测试，通过 .gitignore 排除。
- 已有发行 ZIP 仅保留历史兼容，两份最终玩家发行之外的验证构建产物存放本地测试目录。

## 目录对应关系

| 维护版 | 审查仓库 |
| --- | --- |
| MF框架/运行版 | MF-Manager/manager |
| MF框架/源码/MF3、生产桥接 | MF-Manager/sdk、MF-Manager/bridge |
| MF框架/运行版/modules/rf4.high-pressure | Modules/High-Pressure |
| 高压模块/源码/research/NATIVE-UI-02 | Modules/High-Pressure/Unity |
| dependencies/RF4-Fishing-HUD-DATA/src、tools/mf-hud-01 | Modules/Fish-Fight-HUD/native-source、packaging |
| MODServer/源码 | MODServer |
| tools/release-01 | tools/windows |

构建回归结果见本文末尾。

## Phase 1 历史记录

| 项目 | 结果 |
| --- | --- |
| MF Manager 与 SDK | 便携管理器 EXE 冒烟通过，MF 源码模块装配及单 Session／共享 Broker 两项测试通过。CMake Release x64 SDK 和示例程序编译通过。 |
| Fish Fight HUD | 便携 HUD 运行时、编辑器、原生状态映射、模块 ZIP 导入和清理回归通过。 |
| High-Pressure | R2.1 状态机、切竿恢复、倍率授权、原生自有进程及资源释放回归通过。 |
| MODServer 源码 | go build ./... 通过。首次 go test ./... 中唯一报告的失败为 WEAR-01 测试引用仓库外配置。改用仓库内已保留的 native-extra-wear.example.json 后，该单项复测通过。修正后未重跑全量套件。 |
| Windows 组合包 | 从审查源码及本地构建输入成功生成，1,298 项文件校验通过。隔离实例的 Launcher、GameServer、Gateway、SQLite 迁移、参数重载和退出测试通过。 |
| Git 候选审查 | 用 Git 的候选文件列表核对大小、排除路径和常见私钥／访问令牌标记。历史 ZIP 差异为空，远端 main 与两个 v1.0.0 标签的提交值与盘点时一致。 |

本地编译使用归档内同版本的可用技术输入。禁止自动公开的输入由 .gitignore 列出。全新公开检出仍需有权使用的素材、wire 数据及静态库才能完成对应构建。组件许可及资产授权待项目权利人确认。本次验证采用 Windows 离线环境及自有测试进程，RF4 实机与 Unity 编辑器重建另行验证。

## Phase 2 最终复验

### 测试结果

| 验证项 | 结果 |
| --- | --- |
| MF Manager 完整测试 | 6/6。窗口、五页、导入、卸载、配置、日志、真实隔离服务端重启和 SQLite 状态均通过。 |
| 单 Session 与共享 Broker | 2/2。双模块共享物理 Hook，停用和重新启用、隔离数据与会话清理通过。 |
| C++ SDK | 用候选源码的独立副本编译 Release x64。独立测试覆盖事件派发、租约、模块重启、回收与非法身份。历史 SDK 研究夹具仍需档案材料。 |
| High-Pressure | R2.1 状态机、普通与完美额度、授权撤销、切竿重新关联、自有进程回归通过。 |
| Unity | Unity 2022.3.62f3 用维护版的本地素材在独立目录重建，两个 Canvas 路径的势能仪表和五瓶验证通过。 |
| Fish Fight HUD | 精度、状态上限、编辑器、共存、导入与清理回归通过。 |
| MODServer | 干净 Go 模块缓存中，go mod verify、go test ./... -count=1、go build ./... 均退出 0。 |
| Windows 组合包 | 重建和 1,296 项文件校验通过。Launcher EXE 冒烟与隔离服务端启停、SQLite WAL 迁移、启动参数与热更新通过。新包排除了 wheel 本地来源记录。 |
| 干净检出 | 公开 Python 依赖安装和 pip check、C++ 构建、Go 编译通过。缺少本地 Bundle 的高压装配与缺静态库的 Go 存储用例均已证实无法完成。 |

MF 集成测试夹具改用仓库的默认配置模板，并为独立运行实例生成随机凭证。Go 挖饵测试固定测试状态游标，消除系统时钟跨秒导致的自然恢复差异。两处改动限测试代码。组合包不使用这些测试数据。

### 拟公开目录

```text
MF-Manager/              Python 宿主与管理器、C++ SDK、桥接
Modules/High-Pressure/   玩法源码、构建输入说明、Unity 工程
Modules/Fish-Fight-HUD/  HUD、编辑器、MF 打包脚本
MODServer/               Go 服务端、配置模板、构建与测试
tools/windows/           Windows 打包和依赖清单
docs/                    构建、验收、第三方证据与排除清单
LICENSE-MATRIX.md        逐项授权状态
README.md                项目入口
```

两个历史模块 ZIP 保留原下载路径。编译验证产物、运行数据和授权待确认的本地输入由排除规则管理。待确认的内嵌数据仍在本地审查稿，用于核对来源。

### 发布结论

**BLOCKED，等待人工确认。** 权利人需要确认 MF、SDK、高压、HUD 与 MODServer 新增源码的授权。图标、美术、Unity Bundle、静态库和 wire 数据需要明确再分发依据或替代。新 Windows 二进制还需关闭 WebEngine／Chromium 的许可通知及对应义务。此次验证没有启动 RF4 实机。公开仓库、Releases 和 v1.0.0 标签未由本阶段修改。

- [授权矩阵](../LICENSE-MATRIX.md) · [未确认文件](BLOCKED-ASSETS.md)
- [构建依赖与干净检出](BUILD-DEPENDENCIES.md) · [Go 依赖证据](GO-DEPENDENCIES.md)

## Phase 3 当前公开范围

2026-11-29 起，公开源码候选为 MF Manager、MF Framework、C++ SDK 和 MODServer。High-Pressure 与 Fish Fight HUD 保留本地源码和现有玩家分发入口。前文关于两个模块的源码布局与集成测试属于维护工作区记录。当前授权与范围由 [人工确认单](OPEN-SOURCE-AUTHORIZATION.md) 和 [许可证矩阵](../LICENSE-MATRIX.md) 管理。
