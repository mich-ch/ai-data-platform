# Collects everything Claude needs to review a fast-track day into docs/checks/day-NN.txt
param([Parameter(Mandatory = $true)][int]$Day)
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$out = "docs\checks\day-{0:D2}.txt" -f $Day
New-Item -ItemType Directory -Force (Split-Path $out) | Out-Null

function Section([string]$Title, [scriptblock]$Cmd) {
    "`n===== $Title ====="
    try { & $Cmd 2>&1 | Out-String } catch { "ERROR: $_" }
}

$py = ".venv\Scripts\python.exe"
$report = @("Fast-track check for day $Day, generated $(Get-Date -Format s)")
$report += Section "Tool versions" { py --version; git --version; (code --version)[0]; (gh --version)[0] }
$report += Section "Git status"    { git status --short --branch }
$report += Section "Recent commits" { git log --oneline -10 }
$report += Section "Tracked files" { git ls-files }
$report += Section "Python packages" { & $py -m pip list --format=freeze }
$report += Section "Snowflake checks" { & $py scripts\check_snowflake.py $Day }

$report | Set-Content -Encoding utf8 $out
Write-Host "Saved $out. Now commit and push it."