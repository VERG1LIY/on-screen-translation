# Offline only. No path, alias or password is passed to the publisher.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Set-Location -LiteralPath $PSScriptRoot
$jar = 'b545f2e247e44364e59e19057da0af10499b83c10113c50c7bd1508ed3ff018f'
if ((Get-FileHash -LiteralPath '.\apksigner.jar').Hash -ne $jar) { throw 'Signing tool changed' }
& java -cp apksigner.jar OfflineSign.java
if ($LASTEXITCODE -ne 0) { throw 'Signing stopped. No upload was performed.' }
