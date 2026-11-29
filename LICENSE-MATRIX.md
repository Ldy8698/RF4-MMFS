# LICENSE-MATRIX

最近核查日期为 2026-11-29。范围为本地 RF4-MMFS 审查稿及其锁定依赖。**BLOCKED** 表示现有依据不足以批准本项目公开或分发。许可文本存在时，表中的许可仅适用于该文本所覆盖的内容。

| 文件或组件 | 来源及作者证据 | 当前许可 | 公开源码 | 再分发二进制 | 授权证明与处理 |
| --- | --- | --- | --- | --- | --- |
| MF Manager、FrameworkHost、DataBus、Broker、C++ SDK | 维护版 MF 源树与负责人确认 | 经确认的原创代码为 [MIT](MF-Manager/LICENSE) | 可，依 MIT 与声明范围 | 原创代码可，组合发行物依各依赖条件 | 第三方内容沿用各自条款 |
| High-Pressure、Unity 构建脚本和 shader | 维护版高压源树，作者贡献未逐一确认 | 未找到组件许可 | 不在公开范围 | 新分发 BLOCKED | 现有 ZIP 保留。原创权利与 Unity 输出仍可单独补证 |
| Fish Fight HUD、编辑器与打包适配 | 维护版 HUD 源树，作者贡献未逐一确认 | 未找到组件许可 | 不在公开范围 | 新分发 BLOCKED | 现有 ZIP 保留。图像和字体按独立权利核对 |
| MODServer 已确认的上游源码 | OpenFisherCommunity／fish-localserver-simulate contributors | MIT | 可，保留声明 | 可，保留声明 | 上游与本地 LICENSE 一致适用其覆盖部分 |
| MODServer 本项目新增源码 | 本地维护版改动，贡献权属待确认 | 适用范围待确认 | BLOCKED | BLOCKED | 明确作者及新增代码许可。保留上游声明 |
| go-pinyin | mozillazg，模块及上游许可证 | MIT | 可，依许可 | 可，依许可 | 保留 MODServer/docs/licenses/go-pinyin-LICENSE |
| 其余 Go 依赖 | go.mod、go.sum 和干净模块缓存中的 LICENSE／NOTICE | 多种，见 Go 依赖证据 | 依各许可 | 条件式 | 源码库保留引用。发包需按实际链接版本带上应随附的通知 |
| Python 3.9.13、Tcl/Tk | Python 与 Tcl/Tk 官方工具链、随发行物声明 | PSF 与 Tcl/Tk 各自条款 | 依各许可 | 条件式 | 核对出包实际文件及解释器、Tcl/Tk 的随附声明 |
| Windows C# / Visual C++ 组件 | Microsoft 构建工具及可再分发运行时 | 对应工具和可再分发清单 | 依微软条款 | 条件式 | 编译工具本体不入发行包。按实际携带的 DLL 核对官方再分发清单 |
| Frida 17.26.2 | 发布 wheel 的 METADATA、COPYING | wxWindows Library Licence 3.1 | 依许可 | 条件式 | wheel 不入库。二进制发包核对 COPYING 与组件声明 |
| PySide6 Essentials/Addons、shiboken6 6.8.3 | 发布 wheel 元数据、Qt 官方说明 | 元数据列 LGPL-3.0-only／GPL-2.0-only／GPL-3.0-only | 依对应部分条款 | 条件式 | wheel 不入库。按实际 Qt 模块、选用条款及通知要求复核 |
| Qt WebEngine 与 Chromium | Qt 6.8 官方许可证说明，构建包含 WebEngine 动态库与辅助进程 | Qt 与 Chromium 多种许可 | 依对应文件 | BLOCKED，通知和适用义务核对未闭合 | 核对相关源码可获取方式、声明和适用条款再发布新组合包 |
| Pillow、psutil、PyYAML、typing-extensions | 对应版本公开 wheel 元数据 | HPND、BSD-3-Clause、MIT、PSF-2.0 | 依各许可 | 条件式 | 发包保留各依赖要求的许可与归属 |
| Unity 编辑器、Unity UI 1.0.0 与引擎模块 | Unity Technologies。Unity UI 的本地 PackageCache 有 LICENSE.md | uGUI 为 Unity Companion License，编辑器和引擎适用各自条款 | 依 Unity 条款 | BLOCKED，待核对实际要分发的内容 | 只提交项目配置和引用。包与编辑器从官方渠道取得 |
| RF4 图标、HUD 美术、Unity 输入图像与 Bundle | 维护版图标和图像，逐件权属与授权范围待确认 | 未核实 | BLOCKED | BLOCKED | 待确认清单中列出本地路径。Bundle 必须继承所有输入的合规要求 |
| static.sqlite3、wire blobs、内嵌游戏数据及 compat_parts.json | 维护版 Go 数据与运行输入，逐项来源待确认 | 未核实 | BLOCKED | BLOCKED | 确认每份数据的来源与再分发权限。上游代码 MIT 不能替代资产证据 |
| 游戏本体、私钥、TLS、存档和个人日志 | 玩家或第三方本地材料 | 不属于项目发行物 | BLOCKED | BLOCKED | 全部排除。历史分发文件维持原状，独立复核 |

## 证据

- [上游 MODServer 许可证](https://github.com/OpenFisherCommunity/rf4_server_simulator/blob/main/LICENSE)与 [本地保留文本](MODServer/LICENSE)。
- [Qt 许可说明](https://doc.qt.io/qt-6/licensing.html)与 [Qt 6.8 WebEngine 许可说明](https://doc.qt.io/qt-6.8/qtwebengine-licensing.html)。
- [Unity UI 包说明](https://docs.unity3d.com/Packages/com.unity.ugui@1.0/manual/index.html)。具体许可核对本地构建取得的包文本。
- [Go 依赖证据](docs/GO-DEPENDENCIES.md) · [未确认文件清单](docs/BLOCKED-ASSETS.md)。

## 方案建议

保留 MODServer 上游 MIT 及第三方原声明。取得贡献者授权后，仅对拟公开的 MF Manager、MF Framework、C++ SDK 和 MODServer 新增部分选择组件级许可。High-Pressure 与 Fish Fight HUD 保持现有分发结构。若目标是与 MODServer 上游协作，MIT 是简单候选。若项目需要明确专利授权条款，可评估 Apache-2.0，并保留第三方原有声明。[Apache-2.0 条款](https://www.apache.org/licenses/LICENSE-2.0)

美术、商标、数据、Unity 组件和 Qt 二进制各自审查和记录，待权利人确认后再决定公开范围。

## Phase 3 签认前的权属证据与范围

| 组件或代码族 | 发现的传承与证据 | 待确认点 |
| --- | --- | --- |
| MF Manager | 管理器 mf_manager.py 与 维护版的相同文件逐字节一致。manager_backend.py 与 Windows 入口是同套维护树中的管理实现。PySide6 等由依赖清单单独引入。 | 本项目候选代码。缺贡献者名册、权利链和授权书，公开 BLOCKED。 |
| MF Framework | mf_host.py、broker.js 与维护版逐字节一致。MF3 准备报告记录 FrameworkHost、Broker，以及 MF2 Agent 清理与适配的继承关系。 | 项目内部历史继承，尚不能据此确认早期贡献者授权。与 SDK、生产桥接分别签认。 |
| C++ SDK | CMake 直接编译 candidate 的 FrameworkHost、当前 DataBus 及 support 的 ConfigStore。json_private.hpp 为树内直接实现，检查范围未发现外部 JSON 库声明。CMake 只有本地静态库链接和标准／系统工具链。 | 候选和 support 的项目历史代码须一并确认。无声明的文件保持 BLOCKED。 |
| High-Pressure | module.py 与维护版一致。wear-native-publisher.py 引用历史 native-xmm 实现，payload 内另含 HUD 代码副本。Unity 工程把程序生成的纹理和 approved 输入图像一并打包。 | 模块源码及 Unity 不在本轮公开范围。来源记录供本地维护。 |
| Fish Fight HUD | state_art.py 与维护版从独立 HUD 项目带入的文件一致。packaging 是 MF 包装层，UI 原项目、素材和包装层分别核对。 | 整个模块源码退出公开范围。原 HUD 项目作者及各素材授权仍未确认。 |
| MODServer 上游与本地新增 | 与上游 main 固定归档比较 1,082 个文件，12 个字节相同，826 个仅文本换行或 BOM 不同，214 个内容不同，30 个未见于比较版本。其中 fatigue_dynamic.go、overload_friction_mod.go、wear_native_final.go 三者在两个比较版本均未出现。 | 相同文件作为强来源线索，差异和缺席只建立人工排查范围，不能证明本项目原创。分别核对混合文件中的上游代码、项目贡献和第三方片段。 |

来源比对以 [MODServer 文件级索引](docs/MODSERVER-PROVENANCE.tsv) 为准。比较 GitHub 上游归档提交 34100944c0cf1584541f329c3b631a184e97db16 与本机 v0.1.9 源码参考。维护版 version.json 提到预览标签 5780b56，但该标签归档请求返回 404，未以其他版本冒充确切分叉基线。上游和本地保留的 MIT 与 go-pinyin 声明文本，经换行、BOM 和末行换行归一化一致。九个 wire blob 与两个上游比较版本逐字节相同。compat_parts.json 文本一致。静态库与两个比较版本均不同。上述数据均保留 BLOCKED，来源相同的证据不能解释素材本身的授权范围。[上游比较提交](https://github.com/OpenFisherCommunity/rf4_server_simulator/commit/34100944c0cf1584541f329c3b631a184e97db16)

## 组件级方案比较

MIT 便于与 MODServer 上游协作，核心交付义务是保留版权和许可声明。Apache-2.0 对贡献者专利许可、终止、修改标记及适用 NOTICE 有更明确规定。MF Manager、Framework、SDK 可分别选 MIT 或 Apache-2.0，建议以各自依赖和贡献者签认为依据。MODServer 上游部分保留 MIT。新增改动如需采用其他许可证，按文件或改动范围记录，保留既有 MIT 声明。许可选择不影响两款模块的私有维护状态。[MIT 原文](https://opensource.org/license/mit) · [Apache-2.0 原文](https://www.apache.org/licenses/LICENSE-2.0)

## 负责人确认

已收到负责人对授权和最终本地源码提交的确认。[确认记录](docs/OPEN-SOURCE-AUTHORIZATION.md#负责人确认与本地提交)注明提交边界。负责人随后选定 MF Manager、MF Framework 和 C++ SDK 的已确认原创代码采用 [MIT](MF-Manager/LICENSE)，并同意推送独立审查分支。历史核查行保留作来源记录。
