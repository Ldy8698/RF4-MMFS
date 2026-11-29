# RF4 MF Windows 管理器

默认入口为 PySide6 版。管理器负责连接游戏和调度 MF 扩展，高压模块由 MF 启用。MODServer 保持独立运行。

## 安装和启动

发行包内附 Windows x64 Python 3.9 的离线依赖。先准备带 Tcl/Tk 与 venv 的 Python 3.9 x64。系统没有该版本时，可手动运行包内 prerequisites/python-3.9.13-amd64.exe。如果从下载的 ZIP 解压，先在资源管理器属性中为下载 ZIP 执行「解除锁定」，再解压到可写目录。安装脚本兼容 Windows PowerShell 5.1。它优先使用本包已有的 .venv，首次安装通过 Python Launcher 选择 Python 3.9 AMD64。可用 -Python 指定实际 python.exe 的完整路径。进入包含脚本的目录后运行一次安装。

```powershell
function Run-Copy { param([scriptblock]$Command) & $Command }
Run-Copy {
    .\Setup-MFManager.ps1
    if ($LASTEXITCODE -ne 0) { throw 'MF 依赖安装失败' }
    .\Start-MF.ps1
}
```

项目内可通过绝对路径直接运行 MF-Manager\manager\Start-MF.ps1。用 -Python 指定其他已安装依赖的解释器。安装与启动均区分 Python 版本或架构、Tcl/Tk 或 venv 组件、第三方依赖和检测参数错误。旧版使用 .\Start-MF.ps1 -Legacy。

## 页面和操作

1. **概览**显示本机 RF4 进程、MF 会话和 MODServer，可刷新进程、连接及断开 MF。由玩家自行启动离线 RF4。
2. **拓展模块**扫描 modules/<模块 ID>/module.json，也可直接导入模块 ZIP 或目录。已有版本先停用、卸载，再安装新版。卸载移至 uninstalled 便于恢复，模块数据留在原目录。配置中的 MF 连接后自动加载适用于单个模块。
3. **MODServer**复用既有隔离启动脚本及控制中心。先到设置选取 Start-MODServer.ps1、上游配置和隔离运行目录。原启动脚本默认使用 9500。管理器会检查监听者的程序及实际配置路径。停止服务后，Launcher 控制中心继续驻留，便于再次启动或从托盘正常退出。同步卡片显示 SQLite 中的待提交和待发送批次。
4. **运行记录**按级别、来源和关键词过滤，选中记录查看详情，可导出当前筛选结果为 JSONL。模块完整 JSONL 仍在模块数据目录。
5. **设置**保存 RF4 路径、服务器配置、模块数据目录、浅色／深色和启动行为。更换数据目录须先断开 MF。默认沿用 MF 的 data 目录，切换到其他目录后读取该目录的配置。

正常使用时，先启用 MODServer，由玩家打开离线 RF4，随后从概览连接，再在「拓展模块」启用高压模块。设置中选定的隔离服运行目录可作为高压模块的默认来源，已保存的模块专属目录仍优先。高压模块原有开发者调整窗口、观察板及数据目录入口在模块卡片内。

## 检查和回退

- Windows 管理器静态装配验证可运行 .\Start-MF.ps1 -Smoke。冒烟模式打开界面并自动退出，跳过自动连接和自动启动。
- 源码工作区可运行 .\.venv\Scripts\python.exe -B verify_manager.py -v 以及 verify_workflow.py。后者需要 Node.js。
- 原高压独立入口仍可从原独立包使用。先断开当前 MF 会话，再切换入口。
- MF 支持 schema 1 模块清单，字段包括 id、name、version、entry、defaults、tools。模块入口由宿主在启用时加载。模块包允许执行 Python 和已授权的 Agent 代码，只导入可信来源。
