# Windows PowerShell 5.1+ / PowerShell 7. Arguments never contain an API key.
$ErrorActionPreference = 'Stop'
$scriptFile = Join-Path $PSScriptRoot 'setup.py'
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    & py.exe -3 -B $scriptFile @args
} elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
    & python.exe -B $scriptFile @args
} else {
    Write-Error 'Python 3.9+ required. QQ 1056378062'
    exit 1
}
exit $LASTEXITCODE
