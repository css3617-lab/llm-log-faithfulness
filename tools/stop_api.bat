@echo off
cd /d "%~dp0.."
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*tools\run_api.bat*' -or $_.CommandLine -like '*pipeline\run_api.py*' -or $_.CommandLine -like '*pipeline\run_llm.py*' } | Where-Object { $_.ProcessId -ne $PID } | ForEach-Object { 'stopping ' + $_.ProcessId + ' ' + $_.Name; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" > "%CD%\tools\stop_api_log.txt" 2>&1
echo STOP_DONE >> "%CD%\tools\stop_api_log.txt"
