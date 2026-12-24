@echo off
cd /d "%~dp0.."
set "PY=%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not exist "%PY%" set "PY=python"
echo Checking API keys and models (keys are never shown) ...
"%PY%" pipeline\run_api.py check > tools\api_check_log.txt 2>&1
type tools\api_check_log.txt
echo.
echo Done. You can close this window.
timeout /t 60
