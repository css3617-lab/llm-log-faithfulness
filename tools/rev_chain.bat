@echo off
echo Revision runs for %1 are in progress. Please keep this window open.
cd /d "%~dp0.."
set "LOG=%CD%\tools\rev_log_%2.txt"
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo [%date% %time%] %1 neutral prompts P1n,P2n,P3n, temperature 0 >> "%LOG%"
"%PY%" pipeline\run_llm.py run --provider ollama --model %1 --prompts P1n,P2n,P3n --workers 1 --out runs_rev --seed-run 1 >> "%LOG%" 2>&1
echo [%time%] exit code %errorlevel% >> "%LOG%"
echo [%time%] NEUTRAL_DONE >> "%LOG%"
for %%S in (1 2 3) do (
  echo [%time%] %1 P2n temperature 0.7 seed %%S >> "%LOG%"
  "%PY%" pipeline\run_llm.py run --provider ollama --model %1 --prompts P2n --workers 2 --out runs_t07 --seed-run %%S --temperature 0.7 >> "%LOG%" 2>&1
)
if exist bench\judge_items.json (
  echo [%time%] judge step >> "%LOG%"
  "%PY%" pipeline\judge.py --model %1 --items bench\judge_items.json --bench bench --out runs_judge >> "%LOG%" 2>&1
)
echo [%time%] CHAIN_DONE >> "%LOG%"
