# Offline only. No path, alias or password is passed to the publisher.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Set-Location -LiteralPath $PSScriptRoot
$jar = 'b545f2e247e44364e59e19057da0af10499b83c10113c50c7bd1508ed3ff018f'
if ((Get-FileHash -LiteralPath '.\apksigner.jar').Hash -ne $jar) { throw 'Signing tool changed' }
. "$PSScriptRoot\Runtime-OST.ps1"
if (!(Test-Path -LiteralPath '.\OfflineSign.class' -PathType Leaf)) { throw 'Extract OfflineSign.class from the full kit ZIP.' }
$testArgs = @()
if ($env:GITHUB_ACTIONS -eq 'true' -and $env:OST_FIXTURE) { $testArgs += $env:OST_FIXTURE }
& $Java -cp 'apksigner.jar;.' OfflineSign @testArgs
if ($LASTEXITCODE -ne 0) { throw 'Signing stopped. No upload was performed.' }
