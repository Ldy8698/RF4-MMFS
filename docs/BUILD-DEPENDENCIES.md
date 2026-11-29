# 构建依赖完整性

2026-11-28 Windows 实测。干净检出由 Git 已跟踪文件与当前未忽略候选文件组成，位于独立目录，未复制开发者维护版运行输入。

| 环节 | 仓库内依赖 | 合法外部依赖入口 | 仅本地输入与验证结果 |
| --- | --- | --- | --- |
| 管理器 Python | 源码、Frida agent、依赖清单 | CPython 3.9.13 x64；版本固定的公开 Python 包 | 全新 venv 安装和 pip check 通过。干净检出的 Broker 自有进程测试通过。带高压界面的装配需要 Unity Bundle。 |
| C++ SDK | FrameworkHost、DataBus、ConfigStore、接口与测试 | CMake、MSVC C++20、Windows SDK | 干净检出能编译静态库和示例。新增独立输入协议测试通过。旧研究夹具需要另存的历史证据，仍为参考。 |
| High-Pressure | 模块、锁轮状态机、原生适配、Unity 工程、shader | Frida、Node.js、Unity 2022.3.62f3 与按 manifest 解析的包 | Unity 在独立本地工作区重建通过。干净检出的高压装配因缺发行 Bundle 被实际阻断。 |
| Fish Fight HUD | Tk/Pillow 源码、布局、编辑器、MF 包装脚本 | CPython 的 Tcl/Tk、Pillow 与 Frida | 美术待确认，并保持为本地输入。包含这些输入时，HUD ZIP 构建、导入和清理通过。 |
| MODServer | 完整 Go 源码、配置模板、go.mod、go.sum、wire 索引 | Go 1.27.3 与公开 Go Modules | 干净检出可执行 go build ./...。索引足以满足 go:embed，但不提供九份 wire payload。缺 static.sqlite3 的存储测试按预期失败。正式运行前必须按许可补齐两类数据。 |
| Windows 组合包 | Python 编译和打包脚本、C# Launcher 源码 | Windows .NET Framework csc 和上述依赖 | 图标、HUD 美术、Unity Bundle、静态库和服务端运行输入补齐后可构建。验收包使用维护版既有服务端 EXE、已知正常的 Bundle 与界面素材。新编译 Go 和新生成 Bundle 另作独立检查。 |

## 补齐输入的方式

- 发布时由权利人明确哪些输入可随源码或 Release 提供。仅允许本地使用的文件按构建指南放入对应路径。
- 在缺 wire payload 或静态库的状态下，Go 编译可用于源代码检查。完整运行和 Go 全量用例须用经批准的实际数据或正式替代数据。
- 初次检测时旧系统 Go 缓存的 systray v1.2.2 未通过 go mod verify。比对差异仅见其示例 386 EXE。最终 Go 结果来自独立重新下载、已校验的缓存。
- Windows 发布构建过滤 wheel 的 direct_url.json，避免在成品中带出本机 wheel 来源路径。依赖许可元数据保留。
- 工件打包成功与再分发审核为独立结论。参见[授权矩阵](../LICENSE-MATRIX.md)。
