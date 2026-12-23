<#
.SYNOPSIS
  Cleanly removes global Antigravity plugin, global Skill links/files, install.json,
  and stops any running SkydiveBridge process.
#>
$ErrorActionPreference = 'Continue'
$repoRoot = $PSScriptRoot

Write-Host "Stopping running SkydiveBridge (if any)..."
python (Join-Path $repoRoot 'python\skydive_cli.py') bridge-stop 2>$null | Out-Null

$geminiSkillLink = Join-Path $env:USERPROFILE '.gemini\config\skills\codex-skydive-control'
if (Test-Path $geminiSkillLink) {
  $item = Get-Item -LiteralPath $geminiSkillLink -Force
  if ($item.LinkType) { $item.Delete() } else { Remove-Item -LiteralPath $geminiSkillLink -Recurse -Force }
  Write-Host "Removed $geminiSkillLink"
}

$canonicalSkillDir = Join-Path $env:USERPROFILE '.agents\skills\codex-skydive-control'
if (Test-Path $canonicalSkillDir) {
  Remove-Item -LiteralPath $canonicalSkillDir -Recurse -Force
  Write-Host "Removed $canonicalSkillDir"
}

$pluginDir = Join-Path $env:USERPROFILE '.gemini\config\plugins\codex-skydive-controller'
if (Test-Path $pluginDir) {
  Remove-Item -LiteralPath $pluginDir -Recurse -Force
  Write-Host "Removed $pluginDir"
}

$installJson = Join-Path $env:LOCALAPPDATA 'AIRI\skydive-bridge\install.json'
if (Test-Path $installJson) {
  Remove-Item -LiteralPath $installJson -Force
  Write-Host "Removed $installJson"
}

Write-Host "Uninstall complete. (If you also ran scripts\install-uiaccess.ps1, run scripts\uninstall-uiaccess.ps1 to remove the Program Files copy and local cert.)"
