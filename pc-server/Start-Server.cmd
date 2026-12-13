@echo off
powershell.exe -NoProfile -File "%~dp0bootstrap.ps1"
if errorlevel 1 pause
