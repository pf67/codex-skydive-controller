<#
.SYNOPSIS
  Installs AIRI SkydiveBridge with Microsoft-documented UIAccess=true support:
  1. Creates a local self-signed code-signing certificate (CN=AIRI Skydive Bridge Local)
  2. Installs the public cert into LocalMachine\Root and LocalMachine\TrustedPublisher
  3. Signs SkydiveBridge.uiaccess.exe via Windows SDK signtool.exe
  4. Copies the signed binary to C:\Program Files\AIRI\SkydiveBridge\SkydiveBridge.exe
  Run once as Administrator (will self-elevate via standard UAC prompt if not elevated).
#>
$ErrorActionPreference = 'Stop'

# Self-elevate via standard UAC if needed
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host "Requesting Administrator UAC elevation to install signed UIAccess Bridge into Program Files..."
  Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"") -Wait
  exit $LASTEXITCODE
}

$root = Split-Path -Parent $PSScriptRoot
$srcExe = Join-Path $root 'bin\SkydiveBridge.uiaccess.exe'
if (-not (Test-Path $srcExe)) {
  & (Join-Path $PSScriptRoot 'build-bridge.ps1')
}

$signtool = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin' -Recurse -Filter 'signtool.exe' -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -like '*\x64\signtool.exe' } | Select-Object -Last 1 -ExpandProperty FullName
if (-not $signtool) { throw "signtool.exe not found in Windows Kits 10." }

$subject = 'CN=AIRI Skydive Bridge Local'
$cert = Get-ChildItem Cert:\LocalMachine\My | Where-Object { $_.Subject -eq $subject -and $_.HasPrivateKey } | Select-Object -First 1
if (-not $cert) {
  Write-Host "Generating local self-signed CodeSigning cert: $subject"
  $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $subject -CertStoreLocation Cert:\LocalMachine\My -KeyLength 2048 -HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears(5)
}

$cerPath = Join-Path $env:TEMP 'airi-skydive-bridge-local.cer'
Export-Certificate -Cert $cert -FilePath $cerPath -Force | Out-Null
Import-Certificate -FilePath $cerPath -CertStoreLocation Cert:\LocalMachine\Root | Out-Null
Import-Certificate -FilePath $cerPath -CertStoreLocation Cert:\LocalMachine\TrustedPublisher | Out-Null
Remove-Item $cerPath -Force -ErrorAction SilentlyContinue

# Stop running bridge before replacing executable
Get-Process -Name 'SkydiveBridge' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 400

$installDir = 'C:\Program Files\AIRI\SkydiveBridge'
New-Item -ItemType Directory -Force -Path $installDir | Out-Null
$destExe = Join-Path $installDir 'SkydiveBridge.exe'
Copy-Item -Path $srcExe -Destination $destExe -Force

Write-Host "Signing $destExe with thumbprint $($cert.Thumbprint)..."
& $signtool sign /fd SHA256 /sm /sha1 $cert.Thumbprint $destExe
if ($LASTEXITCODE -ne 0) { throw "signtool sign failed with exit code $LASTEXITCODE" }

& $signtool verify /pa $destExe
if ($LASTEXITCODE -ne 0) { throw "signtool verify failed with exit code $LASTEXITCODE" }

Write-Host "SUCCESS! Installed & signed UIAccess Bridge at: $destExe"
Write-Host "Note: launch it via standard (non-elevated) Windows Shell using start-bridge-uac.ps1 so Windows assigns UIAccess=1."
