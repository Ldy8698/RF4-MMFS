param([string]$Python, [string]$Check, [switch]$Legacy, [switch]$Smoke)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'MF-Python.ps1')

$existing = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
$developer = Join-Path $PSScriptRoot '../../../RF4-Fishing-HUD-DATA/.build-venv/Scripts/python.exe'
$profile = if ($Check) { 'core' } elseif ($Legacy) { 'legacy' } else { 'manager' }
try {
    $selected = Select-MFPython -Requested $Python -Venv $existing -DeveloperPython $developer -Profile $profile
} catch {
    if ($_.Exception.Message -match '\[MF_PYTHON_DEPENDENCY\]') {
        throw "$($_.Exception.Message) 请先运行 $(Join-Path $PSScriptRoot 'Setup-MFManager.ps1')。"
    }
    throw
}

if ($Check) {
    & $selected.executable (Join-Path $PSScriptRoot 'mf_ui.py') --check $Check
} elseif ($Legacy) {
    & $selected.executable (Join-Path $PSScriptRoot 'mf_ui.py')
} else {
    $arguments = @((Join-Path $PSScriptRoot 'mf_manager.py'))
    if ($Smoke) { $arguments += '--smoke' }
    & $selected.executable @arguments
}
exit $LASTEXITCODE
