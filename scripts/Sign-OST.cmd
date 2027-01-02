@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0Sign-OST.ps1"
pause
