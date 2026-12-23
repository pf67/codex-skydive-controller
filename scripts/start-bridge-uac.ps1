param(
  [switch]$PreferAdmin,
  [switch]$ProbeOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$uiaccessInstalled = 'C:\Program Files\AIRI\SkydiveBridge\SkydiveBridge.exe'
$adminExe = Join-Path $root 'bin\SkydiveBridge.exe'

if (-not (Test-Path $adminExe)) {
  Write-Host "Bridge binary missing; building first..."
  & (Join-Path $PSScriptRoot 'build-bridge.ps1')
}

# Stop existing bridge if running
$existing = Get-Process -Name 'SkydiveBridge' -ErrorAction SilentlyContinue
if ($existing) {
  Write-Host "Stopping existing SkydiveBridge (PID=$($existing.Id -join ','))..."
  python (Join-Path $root 'python\skydive_cli.py') bridge-stop 2>$null | Out-Null
  Start-Sleep -Milliseconds 400
}

if ((-not $PreferAdmin) -and (Test-Path $uiaccessInstalled)) {
  Write-Host "Launching installed UIAccess Bridge via Windows Shell: $uiaccessInstalled"
  # Microsoft requirement: launch UIAccess executable via Windows Shell (UseShellExecute) so token gets UIAccess=1
  if ($ProbeOnly) {
    Start-Process -FilePath $uiaccessInstalled -ArgumentList '--probe-once','--include-tree'
  } else {
    Start-Process -FilePath $uiaccessInstalled -WindowStyle Hidden
  }
} else {
  Write-Host "Launching Elevated (Admin) Bridge via standard UAC prompt: $adminExe"
  if ($ProbeOnly) {
    Start-Process -FilePath $adminExe -ArgumentList '--probe-once' -Verb RunAs -Wait
  } else {
    Start-Process -FilePath $adminExe -Verb RunAs -WindowStyle Hidden
  }
}

if (-not $ProbeOnly) {
  Write-Host "Waiting for Bridge Named Pipe to come online..."
  $sessionFile = Join-Path $env:LOCALAPPDATA 'AIRI\skydive-bridge\session.json'
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 300
    if (Test-Path $sessionFile) {
      $out = python (Join-Path $root 'python\skydive_cli.py') status 2>&1
      if ($LASTEXITCODE -eq 0) {
        Write-Host "Bridge is ONLINE!"
        Write-Host $out
        exit 0
      }
    }
  }
  Write-Warning "Timed out waiting for Bridge session. If UAC was declined, run this script again and approve UAC."
  exit 1
}
