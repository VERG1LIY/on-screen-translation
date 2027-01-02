$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Get-Engine($name, $folder, $digest) {
    $archive = "$folder.zip"
    curl.exe --retry 3 -fsSL "https://github.com/ggml-org/llama.cpp/releases/download/b8146/llama-b8146-bin-win-$name-x64.zip" -o $archive
    if ($LASTEXITCODE -or (Get-FileHash $archive).Hash -ne $digest) { throw "Invalid engine archive $name" }
    Expand-Archive -LiteralPath $archive -DestinationPath $folder -Force
    if (!(Test-Path "$folder\llama-server.exe")) { throw "llama-server missing" }
    Get-ChildItem $folder -Filter *.exe | Where-Object Name -ne 'llama-server.exe' | Remove-Item
}
Get-Engine cpu llama-b8146 'bb0738aff3b1ad68e0df498ea81802d68e4bca17653f35c5728b786380ba53f5'
Get-Engine vulkan llama-b8146-vulkan '9cb5fa5727dd382a5de0391d2874ea49f5feaf472759399f94ed4ccb17914819'
python logo.py ost.ico
if ($LASTEXITCODE) {throw "Icon generation failed"}
python -m PyInstaller --clean --noconfirm --onefile --windowed --name OST --icon ost.ico --paths cs2 --collect-all rapidocr_onnxruntime --collect-all customtkinter --collect-data faster_whisper --collect-data ctranslate2 --collect-binaries ctranslate2 --collect-binaries onnxruntime --collect-all pyaudiowpatch --hidden-import pystray._win32 --copy-metadata faster-whisper --copy-metadata ctranslate2 --copy-metadata av --copy-metadata huggingface_hub --copy-metadata tokenizers --add-data "llama-b8146;llama-b8146" --add-data "llama-b8146-vulkan;llama-b8146-vulkan" --add-data "ost.ico;." ost.py
if ($LASTEXITCODE) {throw "Packaging failed"}
Get-FileHash dist\OST.exe
