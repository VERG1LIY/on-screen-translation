$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root '.local\pc-server'
$env:TEMP = Join-Path $runtime 'tmp'
$env:TMP = $env:TEMP
$env:UV_CACHE_DIR = Join-Path $runtime 'uv-cache'
$env:UV_PYTHON_CACHE_DIR = Join-Path $runtime 'python-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime 'python'
$env:UV_PYTHON_BIN_DIR = Join-Path $runtime 'python-bin'
$env:UV_PYTHON_INSTALL_BIN = '0'
$env:UV_NO_CONFIG = '1'
$env:UV_LINK_MODE = 'copy'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HOME = Join-Path $runtime 'hf'
$env:HF_HUB_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
New-Item -ItemType Directory -Force -Path $runtime,$env:TEMP | Out-Null

function Install-Zip($name, $url, $sha256, $folder, $exe) {
    $destination = Join-Path $runtime $folder
    $marker = Join-Path $destination '.archive-sha256'
    if ((Test-Path -LiteralPath $marker) -and (Get-Content -Raw -LiteralPath $marker).Trim() -eq $sha256) {
        $existing = Get-ChildItem -LiteralPath $destination -Filter $exe -File -Recurse | Select-Object -First 1
        if ($existing) { return $existing.FullName }
    }

    $archive = Join-Path $runtime $name
    if (!(Test-Path -LiteralPath $archive)) {
        Write-Host "Downloading $name"
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile "$archive.partial"
        if ((Get-FileHash -LiteralPath "$archive.partial" -Algorithm SHA256).Hash -ne $sha256) {
            throw "Hash mismatch: $name"
        }
        Move-Item -LiteralPath "$archive.partial" -Destination $archive
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $sha256) {
        throw "Hash mismatch: $archive"
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $destination -Force
    $binary = Get-ChildItem -LiteralPath $destination -Filter $exe -File -Recurse | Select-Object -First 1
    if (!$binary) { throw "Missing $exe in $name" }
    Set-Content -LiteralPath $marker -Value $sha256
    return $binary.FullName
}

if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'This launcher requires Windows x64.' }
$uv = Install-Zip 'uv-x86_64-pc-windows-msvc.zip' 'https://github.com/astral-sh/uv/releases/download/0.9.21/uv-x86_64-pc-windows-msvc.zip' 'd27952e73183ef8f6ee8c2a50cf8b3f2e08e01b6a9279a00a85cb261ea8d8337' 'uv' 'uv.exe'
$llama = Install-Zip 'llama-b7761-bin-win-cpu-x64.zip' 'https://github.com/ggml-org/llama.cpp/releases/download/b7761/llama-b7761-bin-win-cpu-x64.zip' '969cc12651031ba13b12590494e11af63f52ce1c0320d9f2828a83322f990e8b' 'llama-b7761' 'llama-server.exe'
$venv = Join-Path $runtime 'venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    & $uv venv --managed-python --python 3.12 $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python venv.' }
}
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$stamp = Join-Path $runtime 'requirements.sha256'
$hash = (Get-FileHash -LiteralPath $requirements -Algorithm SHA256).Hash
if (!(Test-Path -LiteralPath $stamp) -or (Get-Content -Raw -LiteralPath $stamp).Trim() -ne $hash) {
    & $uv pip install --python $python --requirement $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Could not install server dependencies.' }
    Set-Content -LiteralPath $stamp -Value $hash
}
$models = Join-Path (Split-Path -Parent $root) 'model'
& $python (Join-Path $PSScriptRoot 'server.py') --runtime $runtime --models $models --llama $llama
exit $LASTEXITCODE
