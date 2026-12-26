param([string]$ProgressFile, [string]$ReadyFile, [switch]$InstallGpu, [switch]$VerifyOnly, [switch]$ForceVerify)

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

function Show-Stage($text) {
    if ($ProgressFile) { Set-Content -LiteralPath $ProgressFile -Value $text -Encoding UTF8 }
    Write-Host $text
}

function Get-Sha256($path) {
    $stream = [IO.File]::OpenRead($path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
        $stream.Dispose()
    }
}

function Install-Zip($name, $url, $sha256, $folder, $exe) {
    $destination = Join-Path $runtime $folder
    $marker = Join-Path $destination '.archive-sha256'
    if ((Test-Path -LiteralPath $marker) -and (Get-Content -Raw -LiteralPath $marker).Trim() -eq $sha256) {
        $existing = Get-ChildItem -LiteralPath $destination -Filter $exe -File -Recurse | Select-Object -First 1
        if ($existing) { return $existing.FullName }
    }

    $archive = Join-Path $runtime $name
    if (!(Test-Path -LiteralPath $archive)) {
        Show-Stage "Downloading $name..."
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile "$archive.partial"
        if ((Get-Sha256 "$archive.partial") -ne $sha256) {
            throw "Hash mismatch: $name"
        }
        Move-Item -LiteralPath "$archive.partial" -Destination $archive
    }
    if ((Get-Sha256 $archive) -ne $sha256) {
        throw "Hash mismatch: $archive"
    }
    Expand-Archive -LiteralPath $archive -DestinationPath $destination -Force
    $binary = Get-ChildItem -LiteralPath $destination -Filter $exe -File -Recurse | Select-Object -First 1
    if (!$binary) { throw "Missing $exe in $name" }
    Set-Content -LiteralPath $marker -Value $sha256
    return $binary.FullName
}

if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'This launcher requires Windows x64.' }
if ($InstallGpu) {
    $gpu = Install-Zip 'llama-b8146-bin-win-vulkan-x64.zip' 'https://github.com/ggml-org/llama.cpp/releases/download/b8146/llama-b8146-bin-win-vulkan-x64.zip' '9cb5fa5727dd382a5de0391d2874ea49f5feaf472759399f94ed4ccb17914819' 'llama-b8146-vulkan' 'llama-server.exe'
    Write-Host "Vulkan engine installed: $gpu"
    exit 0
}
Show-Stage 'Checking the launcher and translation engine...'
$gpu = Join-Path $runtime 'llama-b8146-vulkan\llama-server.exe'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$hash = Get-Sha256 $requirements
# Git may check out identical requirements with CRLF instead of LF.
$normalized = (Get-Content -LiteralPath $requirements -Raw).Replace("`r`n", "`n")
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $lfHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($normalized)))).Replace('-', '').ToLowerInvariant()
    $crlfHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($normalized.Replace("`n", "`r`n"))))).Replace('-', '').ToLowerInvariant()
} finally { $sha.Dispose() }
$compatibleHashes = @($hash, $lfHash, $crlfHash)
$reuse = $false
$tools = $env:OST_TOOLS_DIR
$toolsConfig = Join-Path $runtime 'tools-path.txt'
if (!$tools -and (Test-Path -LiteralPath $toolsConfig)) {
    $tools = (Get-Content -LiteralPath $toolsConfig -Raw).Trim()
}
if ($tools) {
    $candidatePython = Join-Path $tools 'venv\Scripts\python.exe'
    $candidateLlama = Join-Path $tools 'llama-b8146\llama-server.exe'
    $candidateStamp = Join-Path $tools 'requirements.sha256'
    $candidateMarker = Join-Path $tools 'llama-b8146\.archive-sha256'
    if ((Test-Path -LiteralPath $candidatePython) -and
        (Test-Path -LiteralPath $candidateLlama) -and
        (Test-Path -LiteralPath $candidateStamp) -and
        (Test-Path -LiteralPath $candidateMarker) -and
        ($compatibleHashes -contains (Get-Content -Raw -LiteralPath $candidateStamp).Trim()) -and
        ((Get-Content -Raw -LiteralPath $candidateMarker).Trim() -eq 'bb0738aff3b1ad68e0df498ea81802d68e4bca17653f35c5728b786380ba53f5')) {
        $python = $candidatePython
        $llama = $candidateLlama
        $venv = Join-Path $tools 'venv'
        $reuse = $true
        Show-Stage 'Reusing compatible installed runtime...'
    }
}
if (!$reuse) {
    $uv = Install-Zip 'uv-x86_64-pc-windows-msvc.zip' 'https://github.com/astral-sh/uv/releases/download/0.9.21/uv-x86_64-pc-windows-msvc.zip' 'd27952e73183ef8f6ee8c2a50cf8b3f2e08e01b6a9279a00a85cb261ea8d8337' 'uv' 'uv.exe'
    $llama = Install-Zip 'llama-b8146-bin-win-cpu-x64.zip' 'https://github.com/ggml-org/llama.cpp/releases/download/b8146/llama-b8146-bin-win-cpu-x64.zip' 'bb0738aff3b1ad68e0df498ea81802d68e4bca17653f35c5728b786380ba53f5' 'llama-b8146' 'llama-server.exe'
    $venv = Join-Path $runtime 'venv'
    $python = Join-Path $venv 'Scripts\python.exe'
    if (!(Test-Path -LiteralPath $python)) {
        Show-Stage 'Preparing the isolated Python environment...'
        & $uv venv --managed-python --python 3.12 $venv
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python venv.' }
    }
    $stamp = Join-Path $runtime 'requirements.sha256'
    if (!(Test-Path -LiteralPath $stamp) -or (Get-Content -Raw -LiteralPath $stamp).Trim() -ne $hash) {
        Show-Stage 'Installing audio and model dependencies...'
        & $uv pip install --python $python --requirement $requirements
        if ($LASTEXITCODE -ne 0) { throw 'Could not install server dependencies.' }
        Set-Content -LiteralPath $stamp -Value $hash
    }
}

$models = Join-Path (Split-Path -Parent $root) 'model'
if ($VerifyOnly) {
    $verifyArgs = @((Join-Path $PSScriptRoot 'server.py'), '--runtime', $runtime, '--models', $models, '--llama', $llama, '--verify-only')
    if ($ForceVerify) { $verifyArgs += '--force-verify' }
    & $python -B @verifyArgs
    exit $LASTEXITCODE
}
if ($ReadyFile) {
    Show-Stage 'Opening the application...'
    $script = Join-Path $PSScriptRoot 'server.py'
    $pythonw = Join-Path $venv 'Scripts\pythonw.exe'
    $arguments = '"{0}" --runtime "{1}" --models "{2}" --llama "{3}" --ready-file "{4}" --gpu-llama "{5}"' -f $script, $runtime, $models, $llama, $ReadyFile, $gpu
    $app = Start-Process -FilePath $pythonw -ArgumentList $arguments -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    while (!(Test-Path -LiteralPath $ReadyFile)) {
        if ($app.HasExited) { throw 'Application startup failed. See server.log.' }
        if ([DateTime]::UtcNow -gt $deadline) { throw 'Application startup timed out. See server.log.' }
        Start-Sleep -Milliseconds 120
    }
    exit 0
}
& $python (Join-Path $PSScriptRoot 'server.py') --runtime $runtime --models $models --llama $llama --gpu-llama $gpu
exit $LASTEXITCODE
