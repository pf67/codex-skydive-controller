<#
.SYNOPSIS
  One-command installer for Codex Skydive Controller:
  1. Compiles C# Bridge binaries via Windows built-in csc.exe (zero .NET SDK required)
  2. Registers install location at %LOCALAPPDATA%\AIRI\skydive-bridge\install.json
  3. Installs canonical global Skill at %USERPROFILE%\.agents\skills\codex-skydive-control
     and links %USERPROFILE%\.gemini\config\skills\codex-skydive-control -> canonical Skill
  4. Installs global Antigravity MCP Plugin at %USERPROFILE%\.gemini\config\plugins\codex-skydive-controller
  5. Runs unit & MCP protocol verification tests
  6. Optionally launches the Bridge via standard UAC when -StartBridge is specified
#>
param(
  [switch]$SkipBuild,
  [switch]$SkipTests,
  [switch]$StartBridge
)

$ErrorActionPreference = 'Stop'
$repoRoot = $PSScriptRoot

Write-Host "=== 1. BUILD WHITELISTED C# BRIDGE ==="
if (-not $SkipBuild) {
  & (Join-Path $repoRoot 'scripts\build-bridge.ps1')
}

Write-Host "`n=== 2. WRITE MACHINE-LOCAL INSTALL POINTER ==="
$stateDir = Join-Path $env:LOCALAPPDATA 'AIRI\skydive-bridge'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$installMeta = [ordered]@{
  installRoot = $repoRoot
  cliPath = (Join-Path $repoRoot 'python\skydive_cli.py')
  mcpServerPath = (Join-Path $repoRoot 'mcp\mcp-server.mjs')
  startScriptPath = (Join-Path $repoRoot 'scripts\start-bridge-uac.ps1')
  installUiAccessScriptPath = (Join-Path $repoRoot 'scripts\install-uiaccess.ps1')
  installedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
}
$installJsonPath = Join-Path $stateDir 'install.json'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($installJsonPath, ($installMeta | ConvertTo-Json -Depth 4), $utf8NoBom)
Write-Host "Wrote $installJsonPath"

Write-Host "`n=== 3. INSTALL GLOBAL CANONICAL SKILL (Antigravity / agy CLI / Codex / Orca) ==="
$canonicalSkillDir = Join-Path $env:USERPROFILE '.agents\skills\codex-skydive-control'
$canonicalSkillScripts = Join-Path $canonicalSkillDir 'scripts'
New-Item -ItemType Directory -Force -Path $canonicalSkillScripts | Out-Null
Copy-Item -LiteralPath (Join-Path $repoRoot 'skills\codex-skydive-control\SKILL.md') -Destination (Join-Path $canonicalSkillDir 'SKILL.md') -Force
Copy-Item -LiteralPath (Join-Path $repoRoot 'skills\codex-skydive-control\scripts\invoke-skydive.ps1') -Destination (Join-Path $canonicalSkillScripts 'invoke-skydive.ps1') -Force
Write-Host "Installed canonical Skill -> $canonicalSkillDir"

# Link into ~/.gemini/config/skills/codex-skydive-control via Directory Junction (deduplicated canonical path)
$geminiSkillsRoot = Join-Path $env:USERPROFILE '.gemini\config\skills'
New-Item -ItemType Directory -Force -Path $geminiSkillsRoot | Out-Null
$geminiSkillLink = Join-Path $geminiSkillsRoot 'codex-skydive-control'
if (Test-Path $geminiSkillLink) {
  $item = Get-Item -LiteralPath $geminiSkillLink -Force
  if ($item.LinkType) {
    $item.Delete()
  } else {
    Remove-Item -LiteralPath $geminiSkillLink -Recurse -Force
  }
}
New-Item -ItemType Junction -Path $geminiSkillLink -Target $canonicalSkillDir | Out-Null
Write-Host "Linked Antigravity global Skill -> $geminiSkillLink -> $canonicalSkillDir"

Write-Host "`n=== 4. INSTALL GLOBAL ANTIGRAVITY MCP PLUGIN ==="
$pluginDir = Join-Path $env:USERPROFILE '.gemini\config\plugins\codex-skydive-controller'
$pluginScriptsDir = Join-Path $pluginDir 'scripts'
New-Item -ItemType Directory -Force -Path $pluginScriptsDir | Out-Null
Copy-Item -LiteralPath (Join-Path $repoRoot 'plugin\plugin.json') -Destination (Join-Path $pluginDir 'plugin.json') -Force
Copy-Item -LiteralPath (Join-Path $repoRoot 'plugin\mcp_config.json') -Destination (Join-Path $pluginDir 'mcp_config.json') -Force

# Remove legacy duplicate plugin-local skill dir if present (skill is linked globally above to avoid duplicates)
$legacyPluginSkills = Join-Path $pluginDir 'skills'
if (Test-Path $legacyPluginSkills) {
  Remove-Item -LiteralPath $legacyPluginSkills -Recurse -Force
}

$mcpFileUrl = 'file:///' + ((Join-Path $repoRoot 'mcp\mcp-server.mjs') -replace '\\', '/')
$shimContent = "import '$mcpFileUrl'`n"
[System.IO.File]::WriteAllText((Join-Path $pluginScriptsDir 'mcp-server.mjs'), $shimContent, $utf8NoBom)
Write-Host "Installed Antigravity MCP Plugin -> $pluginDir (pointing to $mcpFileUrl)"

if (-not $SkipTests) {
  Write-Host "`n=== 5. RUN UNIT & MCP PROTOCOL VERIFICATION TESTS ==="
  $pythonBin = if ($env:SKYDIVE_BRIDGE_PYTHON) { $env:SKYDIVE_BRIDGE_PYTHON } else { 'python' }
  & $pythonBin (Join-Path $repoRoot 'tests\test_skydive_bridge.py')
  if ($LASTEXITCODE -ne 0) { throw "Verification tests failed (exit $LASTEXITCODE)." }
}

if ($StartBridge) {
  Write-Host "`n=== 6. LAUNCH BRIDGE VIA UAC ==="
  & (Join-Path $repoRoot 'scripts\start-bridge-uac.ps1')
} else {
  Write-Host "`nInstallation complete! To start the elevated Bridge (1 UAC click), run:"
  Write-Host "  & '$(Join-Path $repoRoot 'scripts\start-bridge-uac.ps1')'"
}
