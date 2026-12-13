$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\android-env.ps1"

$gradle = Join-Path $isolatedRoot 'gradle\bin\gradle.bat'
if (!(Test-Path $gradle) -or !(Test-Path "$env:JAVA_HOME\bin\java.exe")) {
    throw 'Run scripts/bootstrap-android.ps1 before building.'
}
Push-Location -LiteralPath $projectRoot
try {
    & $gradle --no-daemon :app:assembleDebug :app:lintDebug
    if ($LASTEXITCODE -ne 0) { throw "Gradle failed with exit code $LASTEXITCODE" }

    $apk = Join-Path $projectRoot 'app\build\outputs\apk\debug\app-debug.apk'
    & "$env:ANDROID_HOME\build-tools\35.0.0\apksigner.bat" verify $apk
    if ($LASTEXITCODE -ne 0) { throw 'APK signature verification failed.' }
    Get-FileHash -LiteralPath $apk -Algorithm SHA256
} finally {
    Pop-Location
}
