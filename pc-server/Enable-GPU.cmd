@echo off
powershell.exe -NoProfile -File "%~dp0bootstrap.ps1" -InstallGpu
if errorlevel 1 (echo GPU engine setup failed. CPU mode remains available.)
pause
