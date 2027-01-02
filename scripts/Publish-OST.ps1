# The only upload payload is the verified APK. No keystore input or password.
[CmdletBinding()]
param([switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$Repo = 'VERG1LIY/on-screen-translation'
$Tag = 'v0.8.1-android.1'
$Output = Join-Path $PSScriptRoot 'OST-Android.apk'
$Signer = Join-Path $PSScriptRoot 'apksigner.jar'
function Assert-OstCommand([string]$Task) {
    if ($LASTEXITCODE -ne 0) { throw "$Task failed ($LASTEXITCODE)" }
}
foreach ($Name in 'OST-Android.apk','signed.sha256','apksigner.jar') {
    $Item = Get-Item -LiteralPath (Join-Path $PSScriptRoot $Name)
    if ($Item.PSIsContainer -or ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Regular files required' }
}
if ((Get-FileHash -LiteralPath $Signer).Hash -ne 'b545f2e247e44364e59e19057da0af10499b83c10113c50c7bd1508ed3ff018f') { throw 'Signing tool changed' }
$Hash = (Get-FileHash -LiteralPath $Output).Hash.ToLowerInvariant()
if ($Hash -ne (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'signed.sha256') -Raw).Trim()) { throw 'APK changed after signing' }
. "$PSScriptRoot\Runtime-OST.ps1"
$Report = & $Java -jar $Signer verify --print-certs $Output
Assert-OstCommand 'Signature verification'
$Line = @($Report | Where-Object { $_ -match '^Signer #1 certificate SHA-256 digest: [0-9a-f]{64}$' })
if ($Line.Count -ne 1) { throw 'Unexpected signer' }
$Digest = ($Line[0] -split ' ')[-1]
$Pin = Join-Path $env:LOCALAPPDATA 'OST\signing\certificate.sha256'
if ($VerifyOnly -and $env:GITHUB_ACTIONS -eq 'true') { $Pin = Join-Path (Split-Path -Parent $env:OST_FIXTURE) 'certificate.sha256' }
if (!(Test-Path -LiteralPath $Pin) -or (Get-Content -LiteralPath $Pin -Raw).Trim() -ne $Digest) { throw 'Certificate mismatch' }
Write-Host "Public fingerprint: $Digest"
if ($VerifyOnly) { return }
Get-Command gh | Out-Null
gh auth status --hostname github.com
Assert-OstCommand 'GitHub CLI login'
$Draft = gh release view $Tag --repo $Repo --json isDraft --jq .isDraft
Assert-OstCommand 'Draft lookup'
if ($Draft -ne 'true') { throw 'Expected an unpublished release draft' }
$Names = @(gh secret list --repo $Repo --json name --jq '.[].name')
Assert-OstCommand 'Repository secrets check'
if ((Read-Host "Type PUBLISH to release OST-Android.apk in $Repo") -cne 'PUBLISH') { return }
if ($Names -notcontains 'OST_CERT_SHA256') {
    gh secret set OST_CERT_SHA256 --body $Digest --repo $Repo
    Assert-OstCommand 'Saving public certificate fingerprint'
}
if ((Get-FileHash -LiteralPath $Output).Hash -ne $Hash) { throw 'File changed' }
gh release upload $Tag $Output --repo $Repo --clobber
Assert-OstCommand 'Signed APK upload'
gh workflow run publish-stable-android.yml --ref main --repo $Repo -f "apk_sha256=$Hash"
Assert-OstCommand 'Publication request'
Write-Host "Verification started. Check https://github.com/$Repo/actions/workflows/publish-stable-android.yml"
