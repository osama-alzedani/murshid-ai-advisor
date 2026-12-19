# Shared paths and helpers for the Murshid scripts.
$ErrorActionPreference = "Continue"
$code = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $code
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$vpy = Join-Path $code ".venv\Scripts\python.exe"

function Invoke-Logged([string]$name, [string]$exe, [string[]]$argList) {
    $out = Join-Path $logs "$name.out.log"
    $err = Join-Path $logs "$name.err.log"
    $p = Start-Process -FilePath $exe -ArgumentList $argList -WorkingDirectory $code `
        -RedirectStandardOutput $out -RedirectStandardError $err -NoNewWindow -Wait -PassThru
    Write-Output "[$name] exit code $($p.ExitCode)"
    Get-Content $out -Tail 12 -ErrorAction SilentlyContinue
    Get-Content $err -Tail 12 -ErrorAction SilentlyContinue
}
