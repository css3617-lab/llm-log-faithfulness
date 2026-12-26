@echo off
cd /d "%~dp0.."
set "LOG=%CD%\tools\rev_log.txt"
set "INFO=%CD%\tools\env_info.txt"
echo [%date% %time%] revision runs start >> "%LOG%"
echo === ollama --version === > "%INFO%"
ollama --version >> "%INFO%" 2>&1
echo === ollama list === >> "%INFO%"
ollama list >> "%INFO%" 2>&1
echo === ollama show gpt-oss:20b === >> "%INFO%"
ollama show gpt-oss:20b >> "%INFO%" 2>&1
echo === ollama show llama3.1:8b === >> "%INFO%"
ollama show llama3.1:8b >> "%INFO%" 2>&1
echo === nvidia-smi === >> "%INFO%"
nvidia-smi >> "%INFO%" 2>&1
echo INFO_DONE >> "%INFO%"
start "REV RUN gpt-oss - keep this window open" cmd /c "%CD%\tools\rev_chain.bat" gpt-oss:20b A
start "REV RUN llama - keep this window open" cmd /c "%CD%\tools\rev_chain.bat" llama3.1:8b B
echo Two run windows were started. Keep them open until they close by themselves. You can close this window.
timeout /t 15
