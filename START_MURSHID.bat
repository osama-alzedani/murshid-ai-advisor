@echo off
title Murshid - AI Academic Advisor
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: installing Murshid, this takes a few minutes...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\setup.ps1"
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start_llm.ps1"
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep 4; Start-Process http://127.0.0.1:5000"
".venv\Scripts\python.exe" run.py
pause
