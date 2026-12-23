param(
  [switch]$StopRunning
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw "csc.exe not found at $csc" }

$binDir = Join-Path $root 'bin'
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

$adminOut = Join-Path $binDir 'SkydiveBridge.exe'
$running = Get-Process -Name 'SkydiveBridge' -ErrorAction SilentlyContinue
if ($running) {
  $locksTarget = $false
  foreach ($p in $running) {
    try {
      if ($p.Path -and ($p.Path.ToLowerInvariant() -eq $adminOut.ToLowerInvariant())) { $locksTarget = $true }
    } catch { }
  }
  if ($locksTarget) {
    if ($StopRunning) {
      Write-Host "Stopping running SkydiveBridge before rebuild..."
      python (Join-Path $root 'python\skydive_cli.py') bridge-stop 2>$null | Out-Null
      Start-Sleep -Milliseconds 500
    } else {
      throw "SkydiveBridge.exe is currently running and locking $adminOut. Run with -StopRunning (or stop via 'skydive_cli.py bridge-stop') and then restart via scripts\start-bridge-uac.ps1."
    }
  }
}

$src = Join-Path $root 'bridge\SkydiveBridge.cs'
$adminManifest = Join-Path $root 'bridge\SkydiveBridge.admin.manifest'
$uiaccessManifest = Join-Path $root 'bridge\SkydiveBridge.uiaccess.manifest'

$refs = @(
  '/r:System.dll',
  '/r:System.Core.dll',
  '/r:System.Web.Extensions.dll',
  '/r:System.Drawing.dll',
  '/r:System.Windows.Forms.dll'
)

Write-Host "Building Admin variant -> $adminOut"
& $csc /nologo /optimize+ /platform:x64 /target:exe "/win32manifest:$adminManifest" "/out:$adminOut" @refs $src
if ($LASTEXITCODE -ne 0) { throw "Failed building SkydiveBridge.exe" }

$uiaccessOut = Join-Path $binDir 'SkydiveBridge.uiaccess.exe'
Write-Host "Building UIAccess variant -> $uiaccessOut"
& $csc /nologo /optimize+ /platform:x64 /target:exe "/win32manifest:$uiaccessManifest" "/out:$uiaccessOut" @refs $src
if ($LASTEXITCODE -ne 0) { throw "Failed building SkydiveBridge.uiaccess.exe" }

Write-Host "Build succeeded!"
Get-Item $adminOut, $uiaccessOut | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
