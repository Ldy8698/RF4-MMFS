param([string]$Python, [string]$Wheelhouse)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'MF-Python.ps1')

$environment = Join-Path $PSScriptRoot '.venv'
$existing = Join-Path $environment 'Scripts/python.exe'
if ($Python -or -not (Test-Path -LiteralPath $existing -PathType Leaf)) {
    $base = Select-MFPython -Requested $Python -Venv $existing -Profile setup
    Write-Host "安装解释器：$($base.executable) · Python $($base.version) $($base.bits) 位 · Tcl $($base.tcl)"
}
if (-not (Test-Path -LiteralPath $existing -PathType Leaf)) {
    & $base.executable -I -m venv $environment
    if ($LASTEXITCODE -ne 0) {
        throw "[MF_PYTHON_VENV] 创建 .venv 失败（退出码 $LASTEXITCODE）。"
    }
}
$venv = Invoke-MFPythonProbe -Command $existing -Profile install -Context '安装目标 .venv'
$requirements = Join-Path $PSScriptRoot 'requirements-manager.txt'
if ($Wheelhouse -and -not (Test-Path -LiteralPath $Wheelhouse -PathType Container)) {
    throw "[MF_PYTHON_WHEELHOUSE] 依赖目录不存在：$Wheelhouse"
}
if (-not $Wheelhouse) { $Wheelhouse = Join-Path $PSScriptRoot 'wheels' }
$arguments = @('--isolated', 'install', '--disable-pip-version-check', '-r', $requirements)
if (Test-Path -LiteralPath $Wheelhouse -PathType Container) {
    $arguments += @('--no-index', '--find-links', $Wheelhouse)
}
& $venv.executable -I -m pip @arguments
if ($LASTEXITCODE -ne 0) {
    throw "[MF_PYTHON_PIP] 安装失败（退出码 $LASTEXITCODE）。请查看上面的 pip 原始错误。"
}
$ready = Invoke-MFPythonProbe -Command $existing -Profile manager -Context '安装后的 .venv'
Write-Host "MF 安装完成：$($ready.executable) · Python $($ready.version) · Tcl $($ready.tcl)"
exit 0
