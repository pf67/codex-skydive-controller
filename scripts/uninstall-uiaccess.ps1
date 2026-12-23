<#
.SYNOPSIS
  Cleanly uninstalls AIRI SkydiveBridge UIAccess binary and removes the local self-signed cert.
#>
$ErrorActionPreference = 'Stop'

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Start-Process powershell.exe -Verb RunAs -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"") -Wait
  exit $LASTEXITCODE
}

Get-Process -Name 'SkydiveBridge' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 300

$installDir = 'C:\Program Files\AIRI\SkydiveBridge'
if (Test-Path $installDir) {
  Remove-Item -Path $installDir -Recurse -Force
  Write-Host "Removed $installDir"
}

$subject = 'CN=AIRI Skydive Bridge Local'
foreach ($store in @('Cert:\LocalMachine\My', 'Cert:\LocalMachine\Root', 'Cert:\LocalMachine\TrustedPublisher')) {
  Get-ChildItem $store | Where-Object { $_.Subject -eq $subject } | ForEach-Object {
    Remove-Item $_.PSPath -Force
    Write-Host "Removed cert from $store ($($_.Thumbprint))"
  }
}

Write-Host "Uninstall complete."
