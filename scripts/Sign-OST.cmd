@echo off
setlocal
cd /d "%~dp0" || exit /b 1
powershell.exe -NoProfile -File "%~dp0Sign-OST.ps1"
set "result=%errorlevel%"
pause
exit /b %result%
