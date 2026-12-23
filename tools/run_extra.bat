@echo off
cd /d "%~dp0.."
set "LOG=%CD%\tools\run_log2.txt"
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo [%date% %time%] extra runs start: P3 run1, P2 runs 2-3 >> "%LOG%"
"%PY%" pipeline\run_llm.py run --provider ollama --model gpt-oss:20b --prompts P3 --workers 1 --out runs --seed-run 1 >> "%LOG%" 2>&1
echo [%time%] gpt-oss P3 done >> "%LOG%"
"%PY%" pipeline\run_llm.py run --provider ollama --model llama3.1:8b --prompts P3 --workers 1 --out runs --seed-run 1 >> "%LOG%" 2>&1
echo [%time%] llama P3 done >> "%LOG%"
"%PY%" pipeline\run_llm.py run --provider ollama --model gpt-oss:20b --prompts P2 --workers 1 --out runs --seed-run 2 >> "%LOG%" 2>&1
"%PY%" pipeline\run_llm.py run --provider ollama --model gpt-oss:20b --prompts P2 --workers 1 --out runs --seed-run 3 >> "%LOG%" 2>&1
echo [%time%] gpt-oss P2 repeats done >> "%LOG%"
"%PY%" pipeline\run_llm.py run --provider ollama --model llama3.1:8b --prompts P2 --workers 1 --out runs --seed-run 2 >> "%LOG%" 2>&1
"%PY%" pipeline\run_llm.py run --provider ollama --model llama3.1:8b --prompts P2 --workers 1 --out runs --seed-run 3 >> "%LOG%" 2>&1
echo [%time%] EXTRA_DONE >> "%LOG%"
echo Finished. You can close this window.
timeout /t 30
