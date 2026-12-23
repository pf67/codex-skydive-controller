<#
.SYNOPSIS
  Universal portable wrapper for invoking Codex Skydive Controller from any Antigravity,
  agy CLI, Codex, or Orca process regardless of current working directory.
.EXAMPLE
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" status --screenshot
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" send-text --text "Open Calculator" --wait-sec 30
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" voice --action start
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" start-bridge
#>
param(
  [Parameter(ValueFromRemainingArguments = $true)]
  [string[]]$ForwardArgs
)

$ErrorActionPreference = 'Stop'

function Resolve-SkydiveHome {
  if ($env:CODEX_SKYDIVE_HOME -and (Test-Path (Join-Path $env:CODEX_SKYDIVE_HOME 'python\skydive_cli.py'))) {
    return $env:CODEX_SKYDIVE_HOME
  }

  $installJson = Join-Path $env:LOCALAPPDATA 'AIRI\skydive-bridge\install.json'
  if (Test-Path $installJson) {
    try {
      $cfg = Get-Content -LiteralPath $installJson -Raw -Encoding UTF8 | ConvertFrom-Json
      if ($cfg.installRoot -and (Test-Path (Join-Path $cfg.installRoot 'python\skydive_cli.py'))) {
        return $cfg.installRoot
      }
    } catch {}
  }

  $repoCandidate = Resolve-Path (Join-Path $PSScriptRoot '..\..\..') -ErrorAction SilentlyContinue
  if ($repoCandidate -and (Test-Path (Join-Path $repoCandidate.Path 'python\skydive_cli.py'))) {
    return $repoCandidate.Path
  }

  throw "Could not locate codex-skydive-controller installation. Run install.ps1 from the repository or set CODEX_SKYDIVE_HOME."
}

$homeDir = Resolve-SkydiveHome
if (-not $ForwardArgs -or $ForwardArgs.Count -eq 0) {
  $ForwardArgs = @('status')
}

$first = $ForwardArgs[0].ToLowerInvariant()
if ($first -eq 'start-bridge') {
  $rest = if ($ForwardArgs.Count -gt 1) { $ForwardArgs[1..($ForwardArgs.Count - 1)] } else { @() }
  & (Join-Path $homeDir 'scripts\start-bridge-uac.ps1') @rest
  exit $LASTEXITCODE
}

if ($first -eq 'install-uiaccess') {
  & (Join-Path $homeDir 'scripts\install-uiaccess.ps1')
  exit $LASTEXITCODE
}

$pythonBin = if ($env:SKYDIVE_BRIDGE_PYTHON) { $env:SKYDIVE_BRIDGE_PYTHON } else { 'python' }
$cliPath = Join-Path $homeDir 'python\skydive_cli.py'
& $pythonBin $cliPath @ForwardArgs
exit $LASTEXITCODE
