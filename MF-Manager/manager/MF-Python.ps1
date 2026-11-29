# Windows PowerShell 5.1 passes only paths and switch tokens to Python.
function Invoke-MFPythonProbe {
    param(
        [Parameter(Mandatory)][string]$Command,
        [string[]]$Prefix = @(),
        [Parameter(Mandatory)][string]$Profile,
        [string]$Context = $Command
    )

    $probe = Join-Path $PSScriptRoot 'mf_python_probe.py'
    if (-not (Test-Path -LiteralPath $probe -PathType Leaf)) {
        throw '[MF_PYTHON_PROBE_FILE] 安装包缺少 mf_python_probe.py，请重新解压完整发行包。'
    }
    # Windows PowerShell can wrap native stderr as ErrorRecord. Capture it without
    # aborting before we can examine the actual process exit code and JSON reply.
    $ErrorActionPreference = 'Continue'
    $previousExit = $global:LASTEXITCODE
    try {
        $global:LASTEXITCODE = $null
        $output = @(& $Command @Prefix -I -B $probe $Profile 2>&1 | ForEach-Object { $_.ToString() })
        $code = $global:LASTEXITCODE
    } finally {
        $global:LASTEXITCODE = $previousExit
    }
    $reply = $null
    $replies = @($output | Where-Object { $_ -match '^\s*\{' })
    if ($replies.Count -eq 1) {
        try { $reply = $replies[0] | ConvertFrom-Json -ErrorAction Stop } catch {}
    }
    if ($null -eq $code -or $null -eq $reply -or $reply.protocol -ne 'mf-python-probe-v1') {
        $detail = $output -join ' '
        if ($detail.Length -gt 600) { $detail = $detail.Substring(0, 600) }
        $label = if ($Prefix.Count -and $code -in (101..113) -and -not $replies.Count) { 'MF_PYTHON_LAUNCHER' } else { 'MF_PYTHON_PROBE_TRANSPORT' }
        throw "[$label] $Context 未取得 Python 检测回执（退出码 $code）。$detail"
    }
    $detected = "Python $($reply.version) / $($reply.platform) / $($reply.bits) 位"
    switch ("$code/$($reply.category)") {
        '0/ok' {
            if (-not $reply.executable -or -not (Test-Path -LiteralPath $reply.executable -PathType Leaf)) {
                throw "[MF_PYTHON_PROBE_TRANSPORT] $Context 返回了无效的解释器路径。"
            }
            return $reply
        }
        '2/version' { throw "[MF_PYTHON_VERSION] $Context 为 $detected。需要 Windows CPython 3.9 AMD64。" }
        '3/component' { throw "[MF_PYTHON_COMPONENT] $Context 缺少或无法初始化 $($reply.component)。$($reply.detail)" }
        '4/dependency' { throw "[MF_PYTHON_DEPENDENCY] $Context 无法加载 $($reply.component)。$($reply.detail)" }
        '5/arguments' { throw "[MF_PYTHON_PROBE_ARGUMENTS] $Context 检测参数未正确传入。$($reply.detail)" }
        default { throw "[MF_PYTHON_PROBE_TRANSPORT] $Context 返回了不一致的检测回执（$code/$($reply.category)）。" }
    }
}

function Resolve-MFPythonPath {
    param([Parameter(Mandatory)][string]$Requested)
    if (-not (Test-Path -LiteralPath $Requested -PathType Leaf)) {
        throw "[MF_PYTHON_PATH] -Python 应指定 python.exe 的完整路径。找不到文件 $Requested"
    }
    $resolved = (Resolve-Path -LiteralPath $Requested).ProviderPath
    if ($resolved -match '[\\/]Microsoft[\\/]WindowsApps[\\/]python(?:3)?\.exe$') {
        throw '[MF_PYTHON_PATH] 指定路径是 WindowsApps 的 Python 别名，请使用实际 python.exe。'
    }
    return $resolved
}

function Select-MFPython {
    param([string]$Requested, [string]$Venv, [string]$DeveloperPython, [string]$Profile)
    if ($Requested) {
        $path = Resolve-MFPythonPath $Requested
        return Invoke-MFPythonProbe -Command $path -Profile $Profile -Context "-Python ($path)"
    }
    if (Test-Path -LiteralPath $Venv -PathType Leaf) {
        return Invoke-MFPythonProbe -Command $Venv -Profile $Profile -Context '本包 .venv'
    }

    $failure = $null
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        try {
            return Invoke-MFPythonProbe -Command $launcher.Path -Prefix @('-3.9-64') -Profile $Profile -Context 'Python Launcher (py -3.9-64)'
        } catch {
            $failure = $_.Exception.Message
        }
    }
    if ($DeveloperPython -and (Test-Path -LiteralPath $DeveloperPython -PathType Leaf)) {
        return Invoke-MFPythonProbe -Command $DeveloperPython -Profile $Profile -Context '工作区开发虚拟环境'
    }
    if ($failure) { throw $failure }
    throw '[MF_PYTHON_LAUNCHER] 未找到 Windows Python Launcher (py.exe)。请运行包内 Python 安装程序，或用 -Python 指定实际解释器。'
}


