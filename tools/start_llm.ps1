# Used by START_MURSHID.bat: make sure LM Studio's server runs and the model is loaded as "murshid-llm".
# Never fatal: without LM Studio the app still runs with the offline engine.
. (Join-Path $PSScriptRoot "common.ps1")
$lms = Join-Path $env:USERPROFILE ".lmstudio\bin\lms.exe"
if (-not (Test-Path $lms)) { Write-Output "LM Studio not found: the offline engine still works."; exit 0 }
$model = $null
$envFile = Join-Path $code ".env"
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) { if ($line -match "^\s*MURSHID_LMS_MODEL\s*=\s*(.+)$") { $model = $Matches[1].Trim() } }
}
$pick = Join-Path $PSScriptRoot "lms_model.txt"   # optional: the LM Studio model key to use, one line
if (Test-Path $pick) { $first = (Get-Content $pick | Where-Object { $_.Trim() } | Select-Object -First 1); if ($first) { $model = $first.Trim() } }
& $lms server start 2>&1 | Out-Null
$loaded = (& $lms ps 2>&1 | Out-String)
if ($model -and $loaded -match "murshid-llm" -and $loaded -notmatch [regex]::Escape($model)) {
    Write-Output "LM Studio: switching murshid-llm to $model..."
    & $lms unload murshid-llm 2>&1 | Out-Null
    $loaded = ""
}
if ($loaded -match "murshid-llm") {
    Write-Output "LM Studio: model murshid-llm is ready."
} elseif ($model) {
    Write-Output "LM Studio: loading $model (about 30 seconds)..."
    & $lms load $model --identifier murshid-llm --context-length 16384 -y 2>&1 | Out-Null
    if ((& $lms ps 2>&1 | Out-String) -match "murshid-llm") { Write-Output "LM Studio: ready." }
    else { Write-Output "LM Studio: could not load the model; use the offline engine." }
} else {
    Write-Output "LM Studio: set MURSHID_LMS_MODEL in .env to load a model automatically."
}
