$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$models = Join-Path $PWD 'dist\model'
$rev = 'ef77d90526ccd62cde3808ee70626a01e5cf83e4'
$voice = "$models\hf-cache\models--Systran--faster-distil-whisper-small.en\snapshots\$rev"
New-Item $voice -ItemType Directory -Force | Out-Null
$gguf = 'HY-MT1.5-1.8B-Q4_K_M.gguf'
curl.exe -fsSL --retry 3 "https://huggingface.co/tencent/HY-MT1.5-1.8B-GGUF/resolve/0d49e6cb9e01f6c0896186fc3c6f261cac94f9dd/$gguf" -o "$models\$gguf"
if ($LASTEXITCODE) { throw "GGUF download failed" }
foreach ($name in 'config.json','model.bin','tokenizer.json','vocabulary.json') {
    curl.exe -fsSL --retry 3 "https://huggingface.co/Systran/faster-distil-whisper-small.en/resolve/$rev/$name" -o "$voice\$name"
    if ($LASTEXITCODE -and $name -ne 'vocabulary.json') { throw "Whisper download failed: $name" }
}
$proc = Start-Process .\dist\OST.exe -ArgumentList '--check-ost' -PassThru
if (!$proc.WaitForExit(180000)) {
    if (Test-Path .\dist\check.log) { Get-Content .\dist\check.log }
    throw "Integration test timeout"
}
Get-Content .\dist\check.log -Encoding utf8
if ($proc.ExitCode -or !(Select-String -Quiet -SimpleMatch 'OST_CHECK_OK' -Path .\dist\check.log)) { throw "Integration failed" }
