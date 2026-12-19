# Murshid setup on Windows: virtual environment, packages, unit tests, offline evaluation.
. (Join-Path $PSScriptRoot "common.ps1")
Start-Transcript -Path (Join-Path $logs "setup.log") -Force | Out-Null

Write-Output "== Machine"
$cs = Get-CimInstance Win32_ComputerSystem
Write-Output ("RAM_GB {0:N1}" -f ($cs.TotalPhysicalMemory / 1GB))
Get-CimInstance Win32_VideoController | ForEach-Object { Write-Output ("GPU {0}" -f $_.Name) }
Get-CimInstance Win32_Processor | ForEach-Object { Write-Output ("CPU {0}" -f $_.Name) }
try { & nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv,noheader 2>&1 | ForEach-Object { Write-Output "NVIDIA $_" } } catch { Write-Output "NVIDIA_SMI_NOT_FOUND" }

Write-Output "== Python"
$py = $null; $pyArgs = @()
try { $v = & py -3 --version 2>&1; if ($LASTEXITCODE -eq 0) { $py = "py"; $pyArgs = @("-3"); Write-Output "py launcher: $v" } } catch {}
if (-not $py) {
    try { $v = & python --version 2>&1; if ($LASTEXITCODE -eq 0 -and "$v" -match "Python 3") { $py = "python"; Write-Output "python: $v" } } catch {}
}
if (-not $py) {
    foreach ($v in @("Python313", "Python312", "Python311", "Python310")) {
        $cand = Join-Path $env:LOCALAPPDATA "Programs\Python\$v\python.exe"
        if (Test-Path $cand) { $py = $cand; Write-Output "python: $(& $cand --version 2>&1) at $cand"; break }
    }
}
if (-not $py) { Write-Output "PYTHON_NOT_FOUND"; Stop-Transcript | Out-Null; exit 1 }

Set-Location $code
if (-not (Test-Path $vpy)) { & $py @pyArgs -m venv .venv }
Invoke-Logged "pip_upgrade" $vpy @("-m", "pip", "install", "--upgrade", "pip", "--disable-pip-version-check")
Invoke-Logged "pip_install" $vpy @("-m", "pip", "install", "-r", "requirements-llm.txt", "--disable-pip-version-check")
Invoke-Logged "pip_list" $vpy @("-m", "pip", "list", "--disable-pip-version-check")
Invoke-Logged "tests" $vpy @("-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v")
Invoke-Logged "eval_offline" $vpy @("-m", "eval.run_eval", "--engine", "offline")
Write-Output "SETUP_DONE"
Stop-Transcript | Out-Null
