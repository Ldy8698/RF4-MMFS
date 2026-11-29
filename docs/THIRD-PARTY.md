# 第三方与许可状态

| 内容 | 盘点结果 |
| --- | --- |
| MODServer | 维护版源码随附 fish-localserver-simulate contributors 的 MIT 许可证。保留上游名称、许可证和说明，覆盖范围以组件原声明为准。 |
| go-pinyin | 原源码中的 MODServer/docs/licenses/go-pinyin-LICENSE 原样保留，其他 Go 依赖由 go.mod 和 go.sum 声明。 |
| MF、高压、Fish Fight HUD 项目源码 | 维护版未找到独立许可证文件。由项目权利人决定授权范围。仓库根目录目前未指定统一许可证。 |
| RF4 图标、HUD 美术、Unity 运行素材、静态数据库和 wire 数据 | 当前维护版没有可确认这些内容均允许再分发的记录。相关素材、数据库、预生成 Unity Bundle 和 wire 二进制作为本地构建输入。可能来自上游资产的 Go 内嵌 JSON 表和文档截图也需要逐项确认。 |
| Frida 17.26.2 | 维护版 Python 包元数据标为 wxWindows Library Licence 3.1。 |
| PySide6 和 shiboken6 6.8.3 | 维护版 Python 包元数据列出 LGPL-3.0-only、GPL-2.0-only 或 GPL-3.0-only。Qt WebEngine 的随附声明须在二进制发行时单独核对。 |
| Pillow、psutil、PyYAML、typing-extensions | 维护版元数据分别标为 HPND、BSD-3-Clause、MIT、PSF-2.0。 |
| Unity | 工程通过 Packages/manifest.json 声明依赖。Unity 编辑器与运行 DLL 由工具链提供。 |

以上是源码和现有依赖元数据盘点。新公开发布前需要确认项目源码授权，以及素材与数据的再分发权限。现有 Release 和模块历史 ZIP 保留原链接。

## Phase 2 证据与发布状态

以 [授权矩阵](../LICENSE-MATRIX.md) 为状态记录。Go 模块使用重新下载的独立缓存完成校验。Unity UI 本次从编辑器解析的包许可为 Unity Companion License。现有组成的 WebEngine／Chromium 再分发义务仍待核对。授权待确认的输入与本地排除路径见 [BLOCKED 清单](BLOCKED-ASSETS.md)。

## Phase 3 资产与发行物证据

- 管理器图标实际来自打包输入 tools/windows/assets/RF4-Official-Manager.ico。维护记录将其视为 RF4 官方标志，尚无对嵌入 EXE、公开源树、分发 ZIP 的书面许可。项目版权声明无权授权 RF4 标志。
- 独立 HUD 的美术由 native-source 下的 artkit 和 clean_theme 提供。高压 Unity 脚本明确读取 approved/layers 中的填充和 alpha 遮罩，同时自行生成势能环纹理。程序生成、人工修订和外来材料应分项签认。Unity Bundle 是有依赖关系的派生产物，素材与 Unity 组件的许可分别复核。
- wire 索引列出版本和载荷指纹。九个本地 blob 与两个比较版本一致。静态 SQLite 仅以只读方式核对目录结构，见到 22 张表，表名未显示明显账号或凭证字段。此检查不足以判断数据来源或再分发权限。compat_parts.json 在上游有对应文本。详见[逐文件比对](MODSERVER-PROVENANCE.tsv)。
- Go 依赖的 81 个模块许可证或通知文件位置已记录。C++ SDK 的构建命令只显式链接本地静态库。MSVC 和 Windows SDK 来自外部工具链。若二进制携带 CRT，按实际文件逐项核对官方可再分发清单。[Microsoft Visual C++ 再分发说明](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files)
- PySide6 6.8.3 的组合包样本包含 QtWebEngineProcess.exe、WebEngine 动态库和资源。样本保留 wheel 的 LicenseRef-Qt-Commercial.txt 及元数据，未找到独立 Chromium 通知汇编。商业条款文本不能证明本项目持有商业许可证。待选定适用方式并补齐实际通知、对应源码获取安排及其他适用义务后再审新二进制。[Qt 6.8 WebEngine 许可说明](https://doc.qt.io/qt-6.8/qtwebengine-licensing.html)
- Unity UI 维持依赖声明方式，编辑器和包由官方渠道安装。Unity Companion License 的适用范围需结合具体使用和派生产物核对。[Unity Companion License](https://unity.com/legal/licenses/unity-companion-license)
