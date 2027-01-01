@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
set "ROOT=%CD%"
set "CHAT=%ROOT%\.local\cs2"
set "OLD=%ROOT%\.local\pc-server"
set "UV_CACHE_DIR=%CHAT%\cache"
set "UV_PYTHON_INSTALL_DIR=%CHAT%\python"
set "UV_PYTHON_INSTALL_BIN=0"
set "UV_NO_CONFIG=1"
set "UV_LINK_MODE=copy"
set "MODEL=HY-MT1.5-1.8B-Q4_K_M.gguf"
set "PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
echo OST CS2 - Windows x64, text only. No Whisper or audio packages.
echo Downloads missing Python, llama.cpp and the HY-MT model (about 1.2 GB).
if /i not "%~1"=="--yes" (
  choice /m "Continue"
  if errorlevel 2 exit /b 1
)
if not exist "%CHAT%" mkdir "%CHAT%" || goto fail
if exist "%OLD%\venv\Scripts\pythonw.exe" goto engine
if exist "%CHAT%\venv\Scripts\pythonw.exe" goto engine
call :fetch "https://github.com/astral-sh/uv/releases/download/0.9.21/uv-x86_64-pc-windows-msvc.zip" "uv.zip" "d27952e73183ef8f6ee8c2a50cf8b3f2e08e01b6a9279a00a85cb261ea8d8337" || goto fail
"%PS%" -NoProfile -Command "Expand-Archive -LiteralPath ($env:CHAT+'\uv.zip') -DestinationPath ($env:CHAT+'\uv') -Force -ErrorAction Stop" || goto fail
"%CHAT%\uv\uv.exe" venv --managed-python --python 3.12 "%CHAT%\venv" || goto fail
:engine
if exist "%OLD%\llama-b8146\llama-server.exe" goto model
if exist "%CHAT%\llama-b8146\llama-server.exe" goto model
call :fetch "https://github.com/ggml-org/llama.cpp/releases/download/b8146/llama-b8146-bin-win-cpu-x64.zip" "llama.zip" "bb0738aff3b1ad68e0df498ea81802d68e4bca17653f35c5728b786380ba53f5" || goto fail
"%PS%" -NoProfile -Command "Expand-Archive -LiteralPath ($env:CHAT+'\llama.zip') -DestinationPath ($env:CHAT+'\llama-b8146') -Force -ErrorAction Stop" || goto fail
if not exist "%CHAT%\llama-b8146\llama-server.exe" goto fail
:model
if exist "%ROOT%\..\model\%MODEL%" goto done
if exist "%ROOT%\model\%MODEL%" goto done
if exist "%CHAT%\model\%MODEL%" goto done
if not exist "%CHAT%\model" mkdir "%CHAT%\model" || goto fail
call :fetch "https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/resolve/0d49e6cb9e01f6c0896186fc3c6f261cac94f9dd/%MODEL%" "model\%MODEL%" "4383ac0c3c8e476de98ff979c2a3f069f8c4fb385e7860cf2d28da896cc477c7" || goto fail
:done
echo Ready. Launch Start-CS2.exe.
if /i not "%~1"=="--yes" pause
exit /b 0

:fetch
set "FILE=%CHAT%\%~2"
echo Downloading %~2
"%SystemRoot%\System32\curl.exe" --proto "=https" --proto-redir "=https" -fL --retry 2 -o "%FILE%.partial" "%~1" || exit /b 1
"%PS%" -NoProfile -Command "if ((Get-FileHash -LiteralPath ($env:FILE+'.partial') -Algorithm SHA256 -ErrorAction Stop).Hash -ne '%~3') {throw 'SHA256 mismatch'}" || exit /b 1
move /y "%FILE%.partial" "%FILE%" >nul || exit /b 1
exit /b 0

:fail
echo Installation failed. See the error above. Existing models were not replaced.
if /i not "%~1"=="--yes" pause
exit /b 1
