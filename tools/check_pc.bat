@echo off
echo Checking PC hardware. Please wait...
powershell -NoProfile -Command "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | Format-List; Get-CimInstance Win32_ComputerSystem | Select-Object @{n='RAM_GB';e={[math]::Round($_.TotalPhysicalMemory/1GB,1)}} | Format-List; Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | Format-List; Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}} | Format-Table -AutoSize; 'ollama: ' + [bool](Get-Command ollama -ErrorAction SilentlyContinue); 'python: ' + [bool](Get-Command python -ErrorAction SilentlyContinue)" > "%~dp0pc_info.txt" 2>&1
nvidia-smi >> "%~dp0pc_info.txt" 2>&1
echo Done. You can close this window.
timeout /t 5
