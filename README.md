# Codex Skydive Controller

> **Control OpenAI Codex Skydive (`Control computer` WinUI 3 floating bar on Windows) programmatically via Text Input, Native Microphone Voice Toggle, or Offline TTS Virtual-Mic Injection — packaged as a whitelisted local UIA Bridge + CLI + MCP Server + Universal Agent Skill.**

[中文文档 (README.zh-CN.md)](./README.zh-CN.md) · [Security Model](./SECURITY.md)

---

## Why This Exists

OpenAI's **Skydive** (`Skydive.exe`, bundled with Microsoft Store `OpenAI.Codex`) is a native **WinUI 3 + Swift** desktop overlay running at `Integrity=High (0x3000), UIAccess=true`. Two Windows quirks make naive desktop automation fail against it:

1. **UIPI `E_ACCESSDENIED`**: Medium-integrity scripts/agents cannot call COM `IUIAutomation` or `SendInput` against a `High + UIAccess` window.
2. **Collapsed Editor in Idle State**: In `Skydive.xaml`, the actual `TextBox` (`AutomationId="TaskText"`) starts with `Visibility="Collapsed"`. Idle inspection only sees 2 buttons: `Rest` (`Control computer`) and `Mic` (`Speak to Skydive`). Invoking `Rest` (or sending `Ctrl+Shift+Space`) reveals `TaskText` as a native WinUI `Edit` control supporting direct **`IUIAutomationValuePattern.SetValue()`** for full Unicode/CJK text input and exact readback verification.

**Key Finding**: A standard user-approved elevated (`High 0x3000`) C# Bridge using native COM `CUIAutomation8` cleanly traverses Skydive's WinUI 3 `DesktopChildSiteBridge` with zero self-signed `UIAccess` certificate required (an optional Microsoft-documented `UIAccess=true` installer is also included if a future Windows build tightens UIPI).

---

## Architecture

```mermaid
flowchart LR
  A["AI Agent / Antigravity / agy CLI / Codex / Orca"] -->|"MCP (7 tools)"| M["mcp/mcp-server.mjs<br/>(Node.js stdio JSON-RPC 2.0)"]
  A -->|"Skill CLI Fallback"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (User ACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000, Strictly Whitelisted)"]
  B -->|"Native COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"Offline Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable Silent Loopback / Explicit Acoustic)"]
  V -.->|"Audio into Mic"| S
```

### Features
- **Zero-SDK C# Build**: Compiles `SkydiveBridge.exe` (~36 KB) using Windows built-in `.NET Framework 4.x csc.exe` — no .NET SDK or NuGet needed.
- **Native Text Input (`send-text`)**: Expands Skydive, writes Unicode/CJK directly via UIA `ValuePattern.SetValue` (with clipboard backup/restore fallback), supports `--no-submit` dry-run drafting, `Enter` or `Ctrl+Enter` (`--reopen-on-complete`), and `--wait-sec` live status polling (`WorkingTitle` timeline).
- **Native Voice Control (`voice`)**: Zero-cursor-hijack UIA `InvokePattern` toggle for Skydive's `Mic` (`Speak to Skydive`) and deterministic `Stop Skydive` termination.
- **Offline TTS → Virtual Mic (`speak`)**: Uses zero-network Windows SAPI (`Microsoft Huihui Desktop` / `Microsoft Zira Desktop` + `ffmpeg` 48kHz stereo WAV, optional `edge-tts` with SAPI fallback). Auto-detects true local-loopback virtual cables (`VB-Cable` / `VoiceMeeter`) while rejecting non-loopback virtual drivers (`ToDesk Virtual Audio`, etc.) and refusing unprompted speaker blasts under `audio_mode="auto"`.
- **MCP Server + Universal Skill**: Exposes 7 MCP tools (`skydive_status`, `skydive_open`, `skydive_send_text`, `skydive_voice_control`, `skydive_speak_command`, `skydive_stop`, `skydive_list_audio`) and installs a global deduplicated Skill discoverable by Antigravity Desktop, `agy` CLI, subagents, Codex, and Orca.

---

## Quick Start (Windows 10/11)

### Prerequisites
- Windows 10/11 with OpenAI Codex (`Skydive.exe`) installed
- Python 3.10+ (`pip install -r python/requirements.txt`)
- Node.js 18+ (for the zero-dependency MCP Server)
- Optional: `ffmpeg` on `PATH` (for 48kHz WAV normalization) and [VB-Cable](https://vb-audio.com/Cable/) (`winget install VB-Audio.VirtualCable`) for silent TTS → virtual microphone loopback

### 1. Clone & One-Command Install
```powershell
git clone https://github.com/pf67/codex-skydive-controller.git
cd codex-skydive-controller
pip install -r python/requirements.txt
.\install.ps1
```
`install.ps1` compiles the C# Bridge, installs the global Antigravity MCP Plugin (`~/.gemini/config/plugins/codex-skydive-controller`), installs the canonical Skill (`~/.agents/skills/codex-skydive-control` + Junction in `~/.gemini/config/skills/codex-skydive-control`), and runs the full unit + MCP protocol test suite.

### 2. Start the Elevated Bridge (One UAC Click)
```powershell
.\scripts\start-bridge-uac.ps1
```

### 3. Verify & Control Skydive
```powershell
# Inspect Bridge, UIA accessibility, controls & top-bar screenshot
python .\python\skydive_cli.py status --screenshot

# Safe dry-run draft (writes text without submitting)
python .\python\skydive_cli.py send-text --text "Hello Skydive!" --no-submit
python .\python\skydive_cli.py stop

# Execute a real task and wait for completion
python .\python\skydive_cli.py send-text --text "Open Google Chrome" --wait-sec 45

# Toggle Skydive's native microphone for human voice input
python .\python\skydive_cli.py voice --action start
python .\python\skydive_cli.py voice --action stop

# Check audio devices / VB-Cable readiness, and inject TTS speech
python .\python\skydive_cli.py list-audio
python .\python\skydive_cli.py speak --text "Open Notepad" --audio-mode auto
```

---

## MCP Tools Reference

When registered via `install.ps1` (or `orca bot tools add` pointing to `node <repo>\mcp\mcp-server.mjs`), the `codex_skydive` MCP server exposes:

| Tool | Purpose |
| :--- | :--- |
| `skydive_status` | Query Bridge/Skydive health, UIA tree, `workingTitle`, `draftText`, control rects, optional PNG screenshot |
| `skydive_open` | Launch (`chatgpt-desktop.exe --open-skydive`) or focus/expand Skydive |
| `skydive_send_text` | Type and optionally submit a text command (`Enter` / `Ctrl+Enter`) with optional completion wait |
| `skydive_voice_control` | `start` / `stop` / `toggle` / `expand` Skydive's native microphone UI |
| `skydive_speak_command` | Synthesize offline SAPI TTS (or play an audio file) into Skydive's voice input |
| `skydive_stop` | Click `Stop Skydive` (or send documented double-`Esc`), optionally hiding the composer |
| `skydive_list_audio` | Inspect WASAPI/MME devices and detect true loopback virtual cables |

---

## Uninstall
```powershell
.\uninstall.ps1
# If you also ran .\scripts\install-uiaccess.ps1:
.\scripts\uninstall-uiaccess.ps1
```

## License
[MIT](./LICENSE)
