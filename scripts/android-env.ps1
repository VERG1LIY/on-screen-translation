# Dot-source this script from PowerShell before running Gradle, adb, or the emulator.
$projectRoot = Split-Path -Parent $PSScriptRoot
$isolatedRoot = Join-Path $projectRoot '.local'
$env:JAVA_HOME = Join-Path $isolatedRoot 'jdk'
$env:ANDROID_HOME = Join-Path $isolatedRoot 'sdk'
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$env:ANDROID_USER_HOME = Join-Path $isolatedRoot 'android-user'
$env:ANDROID_EMULATOR_HOME = $env:ANDROID_USER_HOME
$env:ANDROID_AVD_HOME = Join-Path $isolatedRoot 'avd'
$env:GRADLE_USER_HOME = Join-Path $isolatedRoot 'gradle-user'
$env:TEMP = Join-Path $isolatedRoot 'tmp'
$env:TMP = $env:TEMP
$env:ADB_SERVER_SOCKET = 'tcp:localhost:5038'
$env:ANDROID_ADB_SERVER_PORT = '5038'

foreach ($directory in @($env:ANDROID_USER_HOME, $env:ANDROID_AVD_HOME, $env:GRADLE_USER_HOME, $env:TEMP)) {
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
}
$env:Path = "$env:JAVA_HOME\bin;$env:ANDROID_HOME\platform-tools;$env:ANDROID_HOME\emulator;$env:Path"
