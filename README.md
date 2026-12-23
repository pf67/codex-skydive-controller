# Codex Skydive Controller

> **Control OpenAI Codex Skydive (`Control computer` WinUI 3 floating bar on Windows) programmatically via Text Input, Native Microphone Voice Toggle, or Offline TTS Virtual-Mic Injection — packaged as a whitelisted local UIA Bridge + CLI + MCP Server + Universal Agent Skill.**

[中文文档 (README.zh-CN.md)](./README.zh-CN.md) · [Security Model](./SECURITY.md)

---

> **Quota Alert (`Listening` Burn Protection)**: Skydive's native microphone button (`Speak to Skydive, Share your screen`) opens a live **OpenAI Realtime Multimodal Voice + Screen Sharing** session that continuously consumes Codex Weekly Limit even while sitting idle in `Listening`.
>
> For **0-quota voice listening**, use `listen-send` (`skydive_listen_and_send`), which performs local microphone VAD + offline STT (`faster-whisper` / `whisper` / `funasr` / built-in Windows SAPI) and dispatches the recognized text via `send-text`. Native Realtime mic commands (`voice start` / `speak`) are guarded behind explicit `--allow-realtime-quota` opt-in, and `speak` automatically stops the mic inside a `finally` block.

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
  A["AI Agent / Antigravity / agy CLI / Codex / Orca"] -->|"MCP (10 tools)"| M["mcp/mcp-server.mjs<br/>(Node.js stdio JSON-RPC 2.0)"]
  A -->|"Skill CLI Fallback"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (User ACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000, Strictly Whitelisted)"]
  B -->|"Native COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"Read-Only SQLite (?mode=ro)"| D["primary.sqlite3<br/>(Task Receipts & Title Reply Readback)"]
  C -->|"Offline Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable Silent Loopback / Explicit Acoustic)"]
  V -.->|"Audio into Mic"| S
```

### Features
- **Zero-SDK C# Build**: Compiles `SkydiveBridge.exe` (~36 KB) using Windows built-in `.NET Framework 4.x csc.exe` — no .NET SDK or NuGet needed.
- **Native Text Input (`send-text`)**: Expands Skydive, writes Unicode/CJK directly via UIA `ValuePattern.SetValue` (with clipboard backup/restore fallback), supports `--no-submit` dry-run drafting, `Enter` or `Ctrl+Enter` (`--reopen-on-complete`), and `--wait-sec` live status polling (`WorkingTitle` timeline).
- **Agent-First Zero-Waste Runner (`run-task` / `skydive_run_task`)**: Built specifically for autonomous AI Agents to drive Skydive with **zero wasted Codex Weekly Limit**:
  1. Auto-halts any leaked `voice_listening` session before starting;
  2. Refuses duplicate overlapping runs when Skydive is already `running` (`busy: true`);
  3. Dispatches concise text directly via UIA `ValuePattern` (never opens quota-burning Realtime Voice);
  4. Auto-unblocks OpenAI's weekly-limit blue `Continue` prompt (`paused_usage_prompt`) by default while strictly whitelisting only `Continue`/`Resume` (never `Upgrade`/`Buy`) and respecting a remaining-quota floor (`--min-weekly-limit-pct 5`);
  5. Detects `Couldn't connect to Skydive [Retry]` (`connection_error`): retries once automatically, then fails fast and stops cleanly with Windows TUN/UWP loopback diagnostics instead of waiting out the full timeout;
  6. Enforces a hard execution budget (`--timeout-sec`, default `60s`) with **`auto_stop_on_timeout=True` by default** — automatically clicking `Stop Skydive` if a task stalls or loops!
- **Read-Only SQLite Task Receipts & Structured Reply Readback (`--return-reply` / `history` / `skydive_task_history`)**: Opens OpenAI's local `primary.sqlite3` strictly read-only (`?mode=ro`, zero decryption, zero credential access) to attach authoritative `taskId`, `taskState`, `taskTitle`, and `stepCounts` to every `run-task`. With `--return-reply` (`return_reply: true`, inspired by MIT-licensed `PallavAg/skydive-mac-cli` & `Wangnov/skydive-cli`), appends a random end-marker `[SKY-XXXXXX]` and extracts fail-closed `replyText` + `replyMatched` from the completed task title!
- **0-Quota Local Voice Input (`listen-send`)**: Records local mic with RMS VAD (or reads an audio file), transcribes **100% locally offline** (`faster-whisper` GPU/CPU, `whisper`, `funasr`, or zero-install built-in Windows SAPI), and dispatches via `send-text` — **zero Codex weekly quota spent while listening or pausing**.
- **Anti-Burn Guardrails on Native Realtime Voice (`voice` / `speak`)**: Opening Skydive's native Realtime Voice+Screen mic requires explicit `--allow-realtime-quota` (`allow_realtime_quota: true`) opt-in; `speak` defaults to `stop_mic_after=True` inside a `try/finally` block so Skydive is never left dangling in `Listening`.
- **MCP Server + Universal Skill**: Exposes 10 MCP tools (led by `skydive_run_task` and `skydive_task_history`) and installs a global deduplicated Skill discoverable by Antigravity Desktop, `agy` CLI, subagents, Codex, and Orca.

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

# PRIMARY Agent Command: bounded execution with pre-flight busy/voice-leak check + auto-stop on timeout
python .\python\skydive_cli.py run-task --text "Open Google Chrome and stop immediately once focused" --timeout-sec 45

# Structured answer readback (extracts verified replyText read-only from local primary.sqlite3)
python .\python\skydive_cli.py run-task --text "Calculate 311 + 137 in Calculator and return only the number" --return-reply --timeout-sec 45

# 0-quota, 0-UAC read-only inspection of recent official Skydive tasks
python .\python\skydive_cli.py history --limit 10

# Safe dry-run draft (writes text without submitting)
python .\python\skydive_cli.py send-text --text "Hello Skydive!" --no-submit
python .\python\skydive_cli.py stop

# 0-quota local voice input (local mic VAD -> local offline STT -> send-text)
python .\python\skydive_cli.py listen-send --language zh-CN --wait-sec 45

# Native Realtime Voice+Screen mic (WARNING: drains weekly limit while Listening; requires explicit opt-in)
python .\python\skydive_cli.py voice --action start --allow-realtime-quota
python .\python\skydive_cli.py voice --action stop

# Check audio devices, VB-Cable & local STT engines
python .\python\skydive_cli.py list-audio
python .\python\skydive_cli.py speak --text "Open Notepad" --audio-mode auto --allow-realtime-quota
```

---

## MCP Tools Reference

When registered via `install.ps1` (or `orca bot tools add` pointing to `node <repo>\mcp\mcp-server.mjs`), the `codex_skydive` MCP server exposes:

| Tool | Purpose |
| :--- | :--- |
| `skydive_run_task` | **[Primary Agent Entrypoint · Zero Waste]** Pre-flight busy & voice-leak guard + text submit + hard timeout + guaranteed `auto_stop_on_timeout` |
| `skydive_status` | Query Bridge/Skydive health, UIA tree, `workingTitle`, `draftText`, control rects, optional PNG screenshot |
| `skydive_open` | Launch (`chatgpt-desktop.exe --open-skydive`) or focus/expand Skydive |
| `skydive_send_text` | **[Lowest Quota]** Type and optionally submit a text command (`Enter` / `Ctrl+Enter`) with optional completion wait |
| `skydive_listen_and_send` | **[0-Quota Voice]** Local mic VAD (or audio file) -> offline local STT -> `send_text` (never leaves Skydive `Listening`) |
| `skydive_voice_control` | `stop` always allowed; `start`/`toggle`/`expand` require explicit `allow_realtime_quota: true` guard |
| `skydive_speak_command` | Synthesize offline SAPI TTS into Skydive native mic (requires `allow_realtime_quota: true`; auto-closes mic in `finally`) |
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
