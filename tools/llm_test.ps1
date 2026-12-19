# Point Murshid at the LM Studio model, then run a smoke test and the full evaluation with the LLM.
param([string]$ModelId = "murshid-llm", [switch]$SkipEval)
. (Join-Path $PSScriptRoot "common.ps1")
Start-Transcript -Path (Join-Path $logs "llm_test.log") -Force | Out-Null
$envFile = Join-Path $code ".env"
@("MURSHID_MODEL=openai:$ModelId", "MURSHID_BASE_URL=http://localhost:1234/v1", "MURSHID_API_KEY=lm-studio") |
    Set-Content -Encoding ascii $envFile
Write-Output "Wrote $envFile"
Invoke-Logged "smoke_agent" $vpy @("eval\smoke.py", "--engine", "agent")
Invoke-Logged "smoke_manual" $vpy @("eval\smoke.py", "--engine", "manual")
if (-not $SkipEval) {
    Invoke-Logged "eval_agent" $vpy @("-m", "eval.run_eval", "--engine", "agent")
}
Write-Output "LLM_TEST_DONE"
Stop-Transcript | Out-Null
