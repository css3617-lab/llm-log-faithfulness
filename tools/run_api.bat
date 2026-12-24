@echo off
cd /d "%~dp0.."
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo [%date% %time%] API run start >> tools\api_run_log.txt
echo Running the commercial models listed in tools\api_models.txt ...
echo Progress and spend are written to tools\api_run_log.txt. Keep this window open.
"%PY%" -u pipeline\run_api.py run >> tools\api_run_log.txt 2>&1
echo [%date% %time%] API run end >> tools\api_run_log.txt
echo Finished. You can close this window.
timeout /t 60
