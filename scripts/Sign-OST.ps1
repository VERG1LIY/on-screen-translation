# Release-owner tool. Use the complete verified kit, never a loose APK.
[CmdletBinding()]
param([switch]$TestOnly)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$Repo = 'VERG1LIY/on-screen-translation'
$Tag = 'v0.8.1-android.1'
$Unsigned = Join-Path $PSScriptRoot 'next-unsigned.apk'
$Signer = Join-Path $PSScriptRoot 'apksigner.jar'
$Output = Join-Path $PSScriptRoot 'OST-Android.apk'
$HomeDir = Join-Path $env:USERPROFILE '.ost-signing'
function Assert-OstCommand([string]$Task) {
    if ($LASTEXITCODE -ne 0) { throw "$Task failed ($LASTEXITCODE)" }
}
if ($TestOnly) {
    if ($env:GITHUB_ACTIONS -ne 'true') { throw 'CI only' }
    $HomeDir = Join-Path $env:RUNNER_TEMP 'ost-test-key'
}
$Key = Join-Path $HomeDir 'ost.p12'
$Pin = Join-Path $HomeDir 'certificate.sha256'
if ((Get-FileHash $Signer).Hash -ne 'b545f2e247e44364e59e19057da0af10499b83c10113c50c7bd1508ed3ff018f') { throw 'Signing tool changed' }
$Hash = (Get-FileHash $Unsigned).Hash
if ($Hash -ne (Get-Content (Join-Path $PSScriptRoot 'unsigned.sha256') -Raw).Trim()) { throw 'APK changed' }
Get-Command java,keytool | Out-Null
if (!$TestOnly) {
    Get-Command gh | Out-Null
    gh auth status --hostname github.com
    Assert-OstCommand 'GitHub CLI login'
    $Names = @(gh secret list --repo $Repo --json name --jq '.[].name')
    Assert-OstCommand 'Repository secrets check'
    $Pinned = $Names -contains 'OST_CERT_SHA256'
    if ($Pinned -and !(Test-Path $Key)) { throw "Restore the original key at $Key. Do not generate a replacement." }
}
New-Item -ItemType Directory -Force -Path $HomeDir | Out-Null
if (!(Test-Path $Key) -and (Test-Path $Pin)) { throw 'Restore the matching signing key from backup.' }
if ($TestOnly) {
    $env:OST_LOCAL_PASSWORD = 'temporary-test-only'
} else {
    Write-Host "Local signing key: $Key"
    if (!(Test-Path $Key)) { Write-Host 'First use. Choose a unique password and keep an offline backup of the key and password.' }
    $Password = Read-Host 'Local signing password (12+ ASCII characters)' -AsSecureString
    $env:OST_LOCAL_PASSWORD = [System.Net.NetworkCredential]::new('', $Password).Password
}
try {
    if ($env:OST_LOCAL_PASSWORD -notmatch '^[!-~]{12,}$') { throw 'Use 12+ ASCII characters without spaces' }
    if (!(Test-Path $Key)) {
        & keytool -genkeypair -storetype PKCS12 -keystore $Key -storepass:env OST_LOCAL_PASSWORD -alias ost -keyalg RSA -keysize 3072 -validity 12000 -dname 'CN=OST, O=VERG1LIY'
        Assert-OstCommand 'Key creation'
    }
    & java -jar $Signer sign --ks $Key --ks-key-alias ost --ks-pass env:OST_LOCAL_PASSWORD --v1-signing-enabled false --v4-signing-enabled false --out $Output $Unsigned
    Assert-OstCommand 'APK signing'
} finally {
    Remove-Item Env:OST_LOCAL_PASSWORD -ErrorAction SilentlyContinue
    if (!$TestOnly) { $Password.Dispose() }
}
$Report = & java -jar $Signer verify --print-certs $Output
Assert-OstCommand 'Signature verification'
$Line = @($Report | Where-Object { $_ -match '^Signer #1 certificate SHA-256 digest: [0-9a-f]{64}$' })
if ($Line.Count -ne 1) { throw 'Unexpected signer' }
$Digest = ($Line[0] -split ' ')[-1]
if ((Test-Path $Pin) -and (Get-Content $Pin -Raw).Trim() -ne $Digest) { throw 'Certificate mismatch' }
Set-Content -Path $Pin -Value $Digest -Encoding ASCII
Write-Host "Certificate: $Digest"
if ($TestOnly) { return }
if (!$Pinned) {
    gh secret set OST_CERT_SHA256 --body $Digest --repo $Repo
    Assert-OstCommand 'Saving public certificate fingerprint'
}
$Draft = gh release view $Tag --repo $Repo --json isDraft --jq .isDraft
Assert-OstCommand 'Draft lookup'
if ($Draft -ne 'true') { throw 'Expected an unpublished release draft' }
gh release upload $Tag $Output --repo $Repo --clobber
Assert-OstCommand 'Signed APK upload'
gh workflow run publish-stable-android.yml --ref main --repo $Repo -f "apk_sha256=$((Get-FileHash $Output).Hash.ToLowerInvariant())"
Assert-OstCommand 'Publication request'
Write-Host "Verification started. Check https://github.com/$Repo/actions/workflows/publish-stable-android.yml"
Write-Host "Back up $Key and keep the password safe."
