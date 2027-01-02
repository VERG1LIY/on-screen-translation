@echo off
setlocal
cd /d "%~dp0"
set "JAVA_TOOL_OPTIONS="
set "JDK_JAVA_OPTIONS="
set "_JAVA_OPTIONS="
java -version
if errorlevel 1 goto done
powershell.exe -NoProfile -File "%~dp0Sign-OST.ps1"
:done
pause
