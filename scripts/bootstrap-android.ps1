$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\android-env.ps1"
$downloadsRoot = Join-Path $isolatedRoot 'downloads'
$extractionRoot = Join-Path $isolatedRoot 'extract'
New-Item -ItemType Directory -Force -Path $downloadsRoot, $extractionRoot | Out-Null

function Install-Archive {
    param(
        [string] $FileName,
        [string] $Url,
        [string] $Sha256,
        [string] $ArchiveFolder,
        [string] $InstallFolder
    )
    $destination = Join-Path $isolatedRoot $InstallFolder
    if (Test-Path -LiteralPath $destination) { return }
    $archive = Join-Path $downloadsRoot $FileName
    if (!(Test-Path -LiteralPath $archive)) {
        Write-Host "Downloading $FileName"
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile "$archive.partial"
        Move-Item -LiteralPath "$archive.partial" -Destination $archive
    }
    $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    if ($hash -ne $Sha256) { throw "SHA256 mismatch for $archive. Check the file and retry." }
    $staging = Join-Path $extractionRoot $FileName
    New-Item -ItemType Directory -Force -Path $staging, (Split-Path -Parent $destination) | Out-Null
    & tar.exe -xf $archive -C $staging
    if ($LASTEXITCODE -ne 0) { throw "Could not extract $FileName" }
    Move-Item -LiteralPath (Join-Path $staging $ArchiveFolder) -Destination $destination
}

Install-Archive 'jdk.zip' `
    'https://download.visualstudio.microsoft.com/download/pr/0c51dbc9-60e3-4f86-8bb5-c028c9b7fc63/b628e110a3ef603aa695752b657879ae/microsoft-jdk-17.0.21.1-windows-x64.zip' `
    '364901796b376c427b4a0ff1caebc7ed37c0b055d6a1846b2e2258fc3b166683' 'jdk-17.0.21.1+2' 'jdk'
Install-Archive 'gradle.zip' 'https://downloads.gradle.org/distributions/gradle-8.9-bin.zip' `
    'd725d707bfabd4dfdc958c624003b3c80accc03f7037b5122c4b1d0ef15cecab' 'gradle-8.9' 'gradle'
Install-Archive 'commandlinetools-win-17093898_latest.zip' 'https://dl.google.com/android/repository/commandlinetools-win-17093898_latest.zip' `
    '38b020bc7228564ced7ca5657410569f2528e1a64d4987d9a3eb5ca19c2fdf4a' 'cmdline-tools' 'sdk\cmdline-tools\latest'
Install-Archive 'platform-35-ext15_r01.zip' 'https://dl.google.com/android/repository/platform-35-ext15_r01.zip' `
    'a93712aedd4f851d9cf1f7281f7c4fe5581ce03a9df37ffc8c53a487eadf311f' 'android-35-ext15' 'sdk\platforms\android-35-ext15'
Install-Archive 'build-tools_r35_windows.zip' 'https://dl.google.com/android/repository/build-tools_r35_windows.zip' `
    '5753c679a1b90bcf6fbc9945a2ce39dfb9e74f1df0831a1e1866ae5b594326f0' 'android-15' 'sdk\build-tools\35.0.0'
Install-Archive 'platform-tools_r37.0.4-win.zip' 'https://dl.google.com/android/repository/platform-tools_r37.0.4-win.zip' `
    '03970b47fa3fa4115287c1ed1a47226bbee4d7af467abf42b31ddcdbac02722a' 'platform-tools' 'sdk\platform-tools'
