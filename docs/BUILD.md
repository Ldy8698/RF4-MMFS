# Windows 开发与构建

- MF Manager 和模块打包使用 CPython 3.9.13 AMD64，含 Tcl/Tk。Python 依赖见 tools/windows/requirements-build.txt。
- SDK 使用 CMake 3.18+、支持 C++20 的 MSVC 和 Windows SDK。
- MODServer 使用 go.mod 指定的 Go 1.27.3。
- 高压 Unity uGUI Bundle 使用 Unity 2022.3.62f3。Fish Fight HUD 采用 Tk/Pillow。
- 高压 JavaScript 回归需要 Node.js。

## Go 与 SDK

在 MODServer 目录执行 go test ./... 和 go build ./...，再运行 .\build.ps1 生成 bin 中的四个程序。干净检出可编译。完整运行需补齐 assets/config_wire/type_1.bin 至 type_9.bin 与 server_data/static.sqlite3。测试和运行只使用有权使用的输入。复现结果见[构建依赖完整性](BUILD-DEPENDENCIES.md)。

从仓库根目录执行：

```powershell
cmake -S .\MF-Manager\sdk -B .\.build\sdk -A x64
cmake --build .\.build\sdk --config Release
py -3.9-64 -B .\MF-Manager\sdk\tests\verify_public_sdk.py .\.build\sdk\Release\mf3_multimod_runtime.exe
```

## 公开候选构建边界

管理器源码运行请参见 [MF Manager](../MF-Manager/manager/README.md)。上述 SDK 与 Go 编译可独立进行。Phase 3 公开检出只含两个模块的玩家说明和现有 ZIP。源码态的双模块集成测试及组合包构建使用本地维护工作区。

## 维护者本地组合包与模块包

1. 将 Python 依赖安装到独立虚拟环境。安装命令为 python -m pip install -r tools/windows/requirements-build.txt。
2. 将独立 MODServer 运行文件置于 MODServer/local-runtime，包含 bin、server_data、LICENSE 和 native-extra-wear.json。打包时使用 tools/windows/default.json。
3. 放入已获授权的 UI 素材和管理器图标。维护者可以从本地维护版准备。高压 Unity 工程通过 Modules/High-Pressure/Unity/Build-NativeHud.ps1 构建，Bundle 放到该模块 payload/research/NATIVE-UI-02/UnityProject/BundleGaugeClean。Fish Fight HUD 美术放到 native-source 对应路径。ZIP 中的游戏内显示资源需完成再分发确认。
4. 从根目录执行以下命令。dist 下出现便携包和 HUD ZIP。高压模块可用同一构建脚本的 module(stage) 函数单独生成，打包时保留 rf4.high-pressure/module.json 所在目录。

```powershell
$csc = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
py -3.9-64 -X utf8 -B .\tools\windows\build.py --site .\.venv\Lib\site-packages --csc $csc
```

使用独立目录解压验证。用包内 runtime/python.exe 执行 tools/windows/verify_portable.py 和 Modules/Fish-Fight-HUD/packaging/verify.py。高压状态机及原生自有进程验证入口为 Modules/High-Pressure/payload/research/LOCK-BC-V2.4/verify-lock-bc-v2-windows.py。MF 源码回归入口为 MF-Manager/manager/verify_workflow.py，沿用工作区 SDK 与自有目标验证。SDK 下的 focused_checks.py 依赖历史研究证据目录，保留作参考。
