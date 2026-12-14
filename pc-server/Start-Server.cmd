@echo off
if exist "%~dp0Start-Server.exe" (
    start "" "%~dp0Start-Server.exe"
    exit /b
)
start "" /min "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -STA -WindowStyle Hidden -File "%~dp0launch.ps1"
