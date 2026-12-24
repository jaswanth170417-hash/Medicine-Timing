# Run from PowerShell with the unsigned artifact and the SHA-256 printed by CI.
param(
    [Parameter(Mandatory)][string]$UnsignedApk,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExpectedHash,
    [string]$BuildTools = "$env:ANDROID_HOME/build-tools/36.0.0"
)
$ErrorActionPreference = 'Stop'
$apk = (Resolve-Path -LiteralPath $UnsignedApk).Path
if ((Get-FileHash -LiteralPath $apk).Hash -ne $ExpectedHash) { throw 'CI checksum mismatch' }
$android = Join-Path $PSScriptRoot 'android'
$pubspec = Get-Content "$PSScriptRoot/pubspec.yaml" -Raw
if ($pubspec -notmatch '(?m)^version: ([0-9.]+)\+(\d+)\s*$') { throw 'Missing version' }
$version = $Matches[1]
$code = $Matches[2]
$info = & "$BuildTools/aapt.exe" dump badging $apk
if ($LASTEXITCODE -or !$info[0].StartsWith("package: name='com.medicinetiming.medtime' versionCode='$code' versionName='$version'") -or
    $info -notcontains "application-label:'Medicine-Timing'" -or ($info -match '^application-debuggable')) {
    throw 'Unexpected package, label, version or debug flag'
}
& "$BuildTools/zipalign.exe" -c -P 16 4 $apk
if ($LASTEXITCODE) { throw 'APK alignment check failed' }
$out = Join-Path (Split-Path $apk) "Medicine-Timing-$version.apk"
if (Test-Path -LiteralPath $out) { throw 'Use a fresh output directory' }
try {
    $env:MT_RELEASE_PASS = (Get-Content "$android/key.properties" | Where-Object { $_ -match '^password=' }) -replace '^password=', ''
    & "$BuildTools/apksigner.bat" sign --ks "$android/upload.jks" --ks-key-alias upload --ks-pass env:MT_RELEASE_PASS --out $out $apk
    if ($LASTEXITCODE) { throw 'Signing failed' }
} finally {
    $env:MT_RELEASE_PASS = $null
}
$cert = & "$BuildTools/apksigner.bat" verify --print-certs $out
if ($LASTEXITCODE -or $cert -notcontains 'Signer #1 certificate SHA-256 digest: f97860f93b77d73cca4a9a3a1e604dfa0e69609df969ec0cffd886e030f18b15') {
    throw 'Release signature verification failed'
}
$info[0]
Get-FileHash $out
