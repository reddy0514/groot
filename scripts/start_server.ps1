param(
    [string]$HostAddress = "0.0.0.0",
    [int]$Port = 8765
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
python -m uvicorn server.app:app --host $HostAddress --port $Port
