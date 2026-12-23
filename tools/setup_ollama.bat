@echo off
cd /d "%~dp0.."
set "LOG=%CD%\tools\setup_log.txt"
set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
echo [%date% %time%] setup start > "%LOG%"
if exist "%OLLAMA%" goto installed
echo Downloading the Ollama installer from ollama.com ...
echo [%time%] downloading installer >> "%LOG%"
curl.exe -L -sS --fail -o "%TEMP%\OllamaSetup.exe" https://ollama.com/download/OllamaSetup.exe >> "%LOG%" 2>&1
if errorlevel 1 (
  echo DOWNLOAD_FAILED >> "%LOG%"
  goto end
)
for %%A in ("%TEMP%\OllamaSetup.exe") do echo installer bytes %%~zA >> "%LOG%"
echo Installing Ollama ...
echo [%time%] installing >> "%LOG%"
"%TEMP%\OllamaSetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
:installed
if not exist "%OLLAMA%" (
  echo INSTALL_NOT_FOUND >> "%LOG%"
  goto end
)
echo INSTALLED >> "%LOG%"
curl.exe -s --max-time 5 http://127.0.0.1:11434/api/version >> "%LOG%" 2>&1
if errorlevel 1 (
  echo starting ollama server >> "%LOG%"
  start "ollama" /min "%OLLAMA%" serve
  timeout /t 15 /nobreak > nul
)
echo Downloading model gpt-oss:20b (14 GB) ...
echo [%time%] pull gpt-oss:20b >> "%LOG%"
"%OLLAMA%" pull gpt-oss:20b > "%CD%\tools\pull_gptoss.txt" 2>&1
if errorlevel 1 echo PULL_FAILED gpt-oss:20b >> "%LOG%"
echo Downloading model llama3.1:8b (4.9 GB) ...
echo [%time%] pull llama3.1:8b >> "%LOG%"
"%OLLAMA%" pull llama3.1:8b > "%CD%\tools\pull_llama.txt" 2>&1
if errorlevel 1 echo PULL_FAILED llama3.1:8b >> "%LOG%"
"%OLLAMA%" list >> "%LOG%" 2>&1
echo Running a 2-scenario smoke test ...
echo [%time%] smoke test >> "%LOG%"
python pipeline\run_llm.py run --provider ollama --model gpt-oss:20b --prompts P1 --limit 2 --workers 1 --out runs_smoke >> "%LOG%" 2>&1
python pipeline\run_llm.py run --provider ollama --model llama3.1:8b --prompts P1 --limit 2 --workers 1 --out runs_smoke >> "%LOG%" 2>&1
echo [%time%] SETUP_DONE >> "%LOG%"
:end
echo Finished. You can close this window.
timeout /t 30
