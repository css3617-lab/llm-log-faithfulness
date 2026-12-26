@echo off
cd /d "%~dp0.."
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*rev_chain.bat*' -or ($_.CommandLine -like '*pipeline\run_llm.py*' -and ($_.CommandLine -like '*runs_rev*' -or $_.CommandLine -like '*runs_t07*')) } | Where-Object { $_.ProcessId -ne $PID } | ForEach-Object { 'stopping ' + $_.ProcessId + ' ' + $_.Name; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" > "%CD%\tools\stop_rev_log.txt" 2>&1
echo STOP_DONE >> "%CD%\tools\stop_rev_log.txt"
