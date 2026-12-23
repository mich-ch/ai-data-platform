# Copies every NAME=value line of .env into this terminal's environment, so dbt can read it.
# Run from the repo root: .\scripts\load_env.ps1   (lasts until you close the terminal)
$envFile = Join-Path $PSScriptRoot "..\.env"
Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
        [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
    }
}
Write-Host "Loaded .env into this terminal."