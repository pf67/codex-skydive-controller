$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) { throw "csc.exe not found at $csc" }

$binDir = Join-Path $root 'bin'
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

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

$adminOut = Join-Path $binDir 'SkydiveBridge.exe'
Write-Host "Building Admin variant -> $adminOut"
& $csc /nologo /optimize+ /platform:x64 /target:exe "/win32manifest:$adminManifest" "/out:$adminOut" @refs $src
if ($LASTEXITCODE -ne 0) { throw "Failed building SkydiveBridge.exe" }

$uiaccessOut = Join-Path $binDir 'SkydiveBridge.uiaccess.exe'
Write-Host "Building UIAccess variant -> $uiaccessOut"
& $csc /nologo /optimize+ /platform:x64 /target:exe "/win32manifest:$uiaccessManifest" "/out:$uiaccessOut" @refs $src
if ($LASTEXITCODE -ne 0) { throw "Failed building SkydiveBridge.uiaccess.exe" }

Write-Host "Build succeeded!"
Get-Item $adminOut, $uiaccessOut | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize
