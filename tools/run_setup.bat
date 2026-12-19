@echo off
title Murshid setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_python.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lmstudio.ps1" -Model "openai-gpt-oss-20b-abliterated-uncensored-neo-imatrix" -Gpu 0.5
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0llm_test.ps1" -SkipEval
