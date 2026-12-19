@echo off
title Murshid - Qwen3-4B evaluation
set PYTHONUTF8=1
cd /d "%~dp0.."
set LMS=%USERPROFILE%\.lmstudio\bin\lms.exe
set LOGS=..\logs
echo Unloading the slow model...
"%LMS%" unload --all > "%LOGS%\qwen_unload.log" 2>&1
echo Waiting for the previous test run to stop...
:waitprev
findstr /c:"LLM_TEST_DONE" "%LOGS%\llm_test.log" >nul 2>&1 || (timeout /t 10 /nobreak >nul & goto waitprev)
echo Loading Qwen3-4B on the GPU...
"%LMS%" load qwen/qwen3-4b-2507 --identifier murshid-llm --gpu max --context-length 16384 -y > "%LOGS%\qwen_load.log" 2>&1
"%LMS%" ps >> "%LOGS%\qwen_load.log" 2>&1
(echo MURSHID_MODEL=openai:murshid-llm& echo MURSHID_BASE_URL=http://localhost:1234/v1& echo MURSHID_API_KEY=lm-studio& echo MURSHID_LMS_MODEL=qwen/qwen3-4b-2507) > .env
echo Running the 30-question evaluation (create_agent)...
".venv\Scripts\python.exe" -m eval.run_eval --engine agent --tag qwen > "%LOGS%\eval_qwen_agent.log" 2>&1
echo Running the 30-question evaluation (manual bind_tools loop)...
".venv\Scripts\python.exe" -m eval.run_eval --engine manual --tag qwen > "%LOGS%\eval_qwen_manual.log" 2>&1
echo QWEN_DONE>> "%LOGS%\eval_qwen_manual.log"
