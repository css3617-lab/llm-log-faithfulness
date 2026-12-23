@echo off
cd /d "%~dp0.."
set "LOG=%CD%\tools\run_log.txt"
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo [%date% %time%] full run start, num_ctx 49152, gpt-oss think=low >> "%LOG%"
echo Generating summaries with gpt-oss:20b (P0, P1, P2) ...
"%PY%" pipeline\run_llm.py run --provider ollama --model gpt-oss:20b --prompts P0,P1,P2 --workers 1 --out runs >> "%LOG%" 2>&1
echo [%time%] gpt-oss:20b done >> "%LOG%"
echo Generating summaries with llama3.1:8b (P0, P1, P2) ...
"%PY%" pipeline\run_llm.py run --provider ollama --model llama3.1:8b --prompts P0,P1,P2 --workers 1 --out runs >> "%LOG%" 2>&1
echo [%time%] RUN_DONE >> "%LOG%"
echo Finished. You can close this window.
timeout /t 30
