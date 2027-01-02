@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0Publish-OST.ps1"
pause
