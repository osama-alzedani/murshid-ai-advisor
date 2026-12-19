@echo off
title Murshid LLM diagnostic
set PYTHONUTF8=1
cd /d "%~dp0.."
".venv\Scripts\python.exe" eval\diag_llm.py > "..\logs\diag.out.log" 2>&1
