# Start the LM Studio server and (optionally) load a model as "murshid-llm".
param([string]$Model = "", [int]$Context = 16384, [string]$Gpu = "")
. (Join-Path $PSScriptRoot "common.ps1")
Start-Transcript -Path (Join-Path $logs "lmstudio.log") -Force | Out-Null
$lms = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
if (-not (Test-Path $lms)) { Write-Output "LMS_NOT_FOUND $lms"; Stop-Transcript | Out-Null; exit 1 }
Invoke-Logged "lms_version" $lms @("version")
Invoke-Logged "lms_ls" $lms @("ls")
Invoke-Logged "lms_ls_json" $lms @("ls", "--json")
Invoke-Logged "lms_server" $lms @("server", "start")
if ($Model) {
    Invoke-Logged "lms_unload" $lms @("unload", "--all")
    $loadArgs = @("load", $Model, "--identifier", "murshid-llm", "--context-length", "$Context", "-y")
    if ($Gpu) { $loadArgs += @("--gpu", $Gpu) }
    Invoke-Logged "lms_load" $lms $loadArgs
}
Invoke-Logged "lms_ps" $lms @("ps")
try { (Invoke-RestMethod -Uri "http://localhost:1234/v1/models" -TimeoutSec 15).data | ForEach-Object { Write-Output "API_MODEL $($_.id)" } }
catch { Write-Output "API_NOT_REACHABLE $_" }
Write-Output "LMSTUDIO_DONE"
Stop-Transcript | Out-Null
