# Installing Codex Skydive Controller (For Humans & AI Agents)

> **For installing AI agents (Antigravity, Claude Code, Codex, Cursor, Orca):**
> Read this file completely before running commands. Check OS, prerequisites, and existing installation first. Do **NOT** execute a live Skydive desktop task or touch Skydive's microphone during installation. Stop after verifying unit tests and read-only `status` / `history`, then tell the user how to click UAC once to start the persistent Bridge.

---

## 1. System Requirements

- **OS:** Windows 10 (22H2+) or Windows 11 x64
- **Target App:** Official OpenAI Codex / ChatGPT Desktop app with `Skydive.exe` installed
- **Python:** 3.10+ (`python --version`)
- **Node.js:** 18+ (`node --version`, for the zero-dependency stdio MCP server)
- **Compiler:** Windows built-in `.NET Framework 4.x` (`C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe` — pre-installed on Windows 10/11, no .NET SDK needed)
- **Optional (Voice/Audio only):** `ffmpeg` on `PATH` and [VB-Cable](https://vb-audio.com/Cable/) (`winget install VB-Audio.VirtualCable`) for silent TTS → virtual mic loopback

---

## 2. Standard Installation (Recommended)

```powershell
# 1. Clone into a clean persistent directory (example: %USERPROFILE%\tools\codex-skydive-controller)
git clone https://github.com/pf67/codex-skydive-controller.git
cd codex-skydive-controller

# 2. Install Python dependencies (minimal: sounddevice, numpy, edge-tts optional)
pip install -r python\requirements.txt

# 3. Compile C# Bridge, register global Skill + MCP plugin, and run all 21 unit/MCP tests
.\install.ps1
```

### What `install.ps1` does (and does NOT do)
- Compiles `bin\SkydiveBridge.exe` (Admin variant) and `bin\SkydiveBridge.uiaccess.exe` (~37 KB each) using Windows built-in `csc.exe`.
- Registers the canonical Skill at `%USERPROFILE%\.agents\skills\codex-skydive-control` (plus a directory Junction at `%USERPROFILE%\.gemini\config\skills\codex-skydive-control`).
- Registers the global Antigravity MCP plugin at `%USERPROFILE%\.gemini\config\plugins\codex-skydive-controller`.
- Writes a local install pointer at `%LOCALAPPDATA%\AIRI\skydive-bridge\install.json` so `invoke-skydive.ps1` works from any working directory.
- Runs the offline unit + MCP protocol test suite (`python -m unittest discover -s tests -v`).
- **Does NOT** elevate itself, pop UAC silently, submit tasks to Skydive, or consume Codex quota.

---

## 3. Start the Persistent Elevated Bridge (One UAC Click)

Because `Skydive.exe` runs at `Integrity=High (0x3000), UIAccess=true`, Windows UIPI blocks standard Medium-integrity processes from calling COM UIA against it. Instead of running your entire AI agent or terminal as Administrator, run the strictly whitelisted Bridge once:

```powershell
.\scripts\start-bridge-uac.ps1
```

Approve the single Windows UAC prompt. The Bridge stays resident in the background listening on a hardened Named Pipe (`Current User + Administrators + SYSTEM` DACL, Medium SACL, 256-bit random session bearer token). Your normal-privilege agents and terminals never need Administrator elevation.

---

## 4. Connect to Your AI Client (MCP)

### Claude Code / Cursor / Windsurf (`mcpServers` JSON)
```json
{
  "mcpServers": {
    "codex_skydive": {
      "command": "node",
      "args": ["C:/path/to/codex-skydive-controller/mcp/mcp-server.mjs"]
    }
  }
}
```

### OpenAI Codex CLI (`~/.codex/config.toml`)
```toml
[mcp_servers.codex_skydive]
command = "node"
args = ["C:/path/to/codex-skydive-controller/mcp/mcp-server.mjs"]
```

### Antigravity / `agy` CLI
Automatically registered by `.\install.ps1` via `~/.gemini/config/plugins/codex-skydive-controller` and `~/.agents/skills/codex-skydive-control`.

---

## 5. Zero-Quota Verification Checklist

Run these read-only checks (0 Codex quota spent):

```powershell
# 1. Verify Bridge + UIA + local primary.sqlite3 task store readiness
python .\python\skydive_cli.py status

# 2. Verify 0-quota read-only SQLite task history (works even without UAC/Bridge)
python .\python\skydive_cli.py history --limit 5

# 3. Optional safe dry-run draft (writes text without submitting, then clears)
python .\python\skydive_cli.py send-text --text "Skydive controller dry-run check" --no-submit
python .\python\skydive_cli.py stop
```

---

## 6. Common Windows Troubleshooting

- **`Couldn't connect to Skydive` toast with `[Retry]`**:
  `Skydive.exe` is a Microsoft Store MSIX/UWP package (`OpenAI.Codex_2p2nqsd0c76g0`). If your proxy only enables System HTTP Proxy (without TUN mode), Windows blocks UWP apps from reaching `127.0.0.1` proxy ports. Either enable **TUN mode** in your proxy client, or grant UWP loopback exemption in an Administrator PowerShell:
  ```powershell
  CheckNetIsolation LoopbackExempt -a -n="OpenAI.Codex_2p2nqsd0c76g0"
  ```
- **Rebuilding while Bridge is running**:
  Use `.\scripts\build-bridge.ps1 -StopRunning`, then restart via `.\scripts\start-bridge-uac.ps1`.
- **Clean Uninstall**:
  ```powershell
  .\uninstall.ps1
  ```
