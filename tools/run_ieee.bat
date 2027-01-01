@echo off
cd /d "%~dp0.."
set "LOG=%CD%\tools\ieee_log.txt"
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo Gemini runs for the IEEE Access revision are in progress. Please keep this window open.
echo [%date% %time%] gemini judge (free tier) >> "%LOG%"
"%PY%" -u pipeline\judge.py --provider gemini --model gemini-3.5-flash-lite --items bench\judge_items.json --bench bench --out runs_judge --sleep 6 >> "%LOG%" 2>&1
echo [%time%] judge exit %errorlevel% >> "%LOG%"
echo [%date% %time%] gemini neutral prompts P1n,P2n,P3n (free tier) >> "%LOG%"
"%PY%" -u pipeline\run_llm.py run --provider gemini --model gemini-3.5-flash-lite --prompts P1n,P2n,P3n --workers 1 --out runs_api --sleep 6 --price-in 0 --price-out 0 --max-usd 0 >> "%LOG%" 2>&1
echo [%time%] run exit %errorlevel% >> "%LOG%"
echo [%time%] IEEE_DONE >> "%LOG%"
echo Finished. You can close this window.
timeout /t 30
