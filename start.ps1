$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$python = '.venv/Scripts/python.exe'
& $python -c 'import flask, pyodbc, PIL, waitress, tzdata'
if ($LASTEXITCODE -ne 0) {
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $python seed.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python run.py
