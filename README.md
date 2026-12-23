# Codex Skydive Controller

> **Give Claude Code, Codex, Cursor, Antigravity & Orca hands on Windows via official OpenAI Skydive — MCP Server (10 tools) + CLI + Universal Skill with least-privilege UIPI isolation, zero-quota-waste guardrails, and read-only SQLite reply readback.**

[简体中文 (README.zh-CN.md)](./README.zh-CN.md) · [Install Guide (INSTALL.md)](./INSTALL.md) · [Security Model](./SECURITY.md) · [Changelog](./CHANGELOG.md)

---

![Live Demo: Normal-privilege Agent CLI -> Official Windows Skydive -> Calculator 311 + 137 = 448 -> Read-Only SQLite Verified Reply in 7.4s](./assets/demo.gif)

*Unedited Windows 11 capture: normal-privilege agent dispatches `run-task --return-reply` → official `Skydive.exe` injects via UIA `ValuePattern` and clicks Windows Calculator (`311 + 137 = 448`) → read-only `primary.sqlite3` returns verified `replyText: "448"` and `finalState: "idle"` (0 quota burn) in **7.4 seconds**.*

---

### One-Prompt Agent Install

Paste this into **Antigravity, Claude Code, Codex, or Cursor** on Windows:

```text
Install https://github.com/pf67/codex-skydive-controller for me. Read INSTALL.md first, run install.ps1 and the 21 unit tests, verify read-only status/history, and do not execute a desktop task during setup.
```

---

> **Why Zero-Quota-Waste Guardrails Matter**: Skydive's native microphone button (`Speak to Skydive, Share your screen`) opens a live **OpenAI Realtime Voice + Screen Sharing** stream that continuously drains Codex Weekly Limit even while sitting idle in `Listening`.
>
> `codex-skydive-controller` defaults to pure UIA text execution (`skydive_run_task` / `run-task`), auto-kills leaked `voice_listening` sessions, auto-stops stalled runs on timeout, auto-handles OpenAI's 50% weekly-limit `Continue` popup and `Couldn't connect [Retry]` errors, and offers **0-quota local offline voice STT** (`listen-send`).

---

## Why This Project Exists (and How It Compares)

OpenAI's official Windows **Skydive** (`Skydive.exe`, bundled inside Microsoft Store `OpenAI.Codex`) is a native **WinUI 3 + Swift** overlay running at `Integrity=High (0x3000), UIAccess=true`. Standard Medium-integrity agents hit UIPI `E_ACCESSDENIED`, and in idle state `TaskText` is `Visibility="Collapsed"` behind `Rest ("Control computer")`.

Instead of forcing you to run your entire terminal or AI agent as Administrator — or replacing OpenAI's real-time video engine with a slow screenshot loop — `codex-skydive-controller` isolates UIA access inside a tiny (~37 KB), zero-SDK, strictly whitelisted C# Named Pipe Bridge.

| Capability | **`codex-skydive-controller`** | `Wangnov/skydive-cli` | `pratedz/skydive-mcp` / `Envious-Labs` | Open-Source Clones (`DeskDive`, `FreeFall`, etc.) |
| :--- | :--- | :--- | :--- | :--- |
| **Drives official Windows `Skydive.exe`** | **Yes (WinUI 3 COM `CUIAutomation8`)** | Yes (Windows + macOS) | No (**macOS only**) | No (custom VLM/screenshot engine) |
| **Windows Least-Privilege Isolation** | **Yes** — normal-privilege agents talk over a hardened Named Pipe to a whitelisted Bridge (no Admin terminal required) | Requires running Windows terminal elevated | N/A | Varies |
| **Timeout Auto-Stop (Anti-Burn)** | **Yes** — hard budget + automatic `Stop Skydive` on timeout | Timeout does not stop active task | Ask dialog (`SKYDIVE_MCP_ASK`) | BYOM API billing |
| **Real-World Popup Handling** | **Auto-unblocks 50% `Continue` (with 5% quota floor, never clicks Upgrade) + `Couldn't connect [Retry]` fast-fail** | — | — | N/A |
| **Structured Reply Readback** | **Yes** — read-only `primary.sqlite3` receipts + `--return-reply` (`[SKY-XXXXXX]` fail-closed title extraction) | **Yes** (read-only SQLite title replies) | Yes (macOS) | Direct model text |
| **0-Quota Voice Input** | **Yes** — local VAD + offline STT (`faster-whisper` / `funasr` / Windows SAPI) → text | Text only | Text only | Varies |
| **Integration Surfaces** | **10-tool MCP Server + CLI + Global Skill** | CLI + Skill | MCP or Skill | Varies |

---

## Architecture

```mermaid
flowchart LR
  A["Claude Code / Codex / Cursor / Antigravity / Orca"] -->|"MCP (10 tools)"| M["mcp/mcp-server.mjs<br/>(Zero-dep Node.js stdio JSON-RPC 2.0)"]
  A -->|"Universal Skill CLI"| C["python/skydive_cli.py"]
  M --> C
  C -->|"Named Pipe (User DACL + Medium SACL + 256-bit Token)"| B["bridge/SkydiveBridge.exe<br/>(C# High 0x3000, Strictly Whitelisted)"]
  B -->|"Native COM CUIAutomation8 + SendInput"| S["Skydive.exe<br/>(WinUI 3 High + UIAccess=true)"]
  C -->|"Read-Only SQLite (?mode=ro, zero decryption)"| D["primary.sqlite3<br/>(Task Receipts & Title Reply Readback)"]
  C -->|"0-Quota Local VAD + Offline STT"| L["python/local_stt.py"]
  C -->|"Offline Windows SAPI + ffmpeg"| V["python/voice_audio.py<br/>(VB-Cable Silent Loopback / Explicit Acoustic)"]
```

### Core Capabilities
- **Zero-SDK C# Bridge (~37 KB)**: Compiles `SkydiveBridge.exe` with Windows built-in `.NET Framework 4.x csc.exe` — zero .NET SDK or NuGet dependencies. Directly traverses WinUI 3 `DesktopChildSiteBridge` with standard user-approved UAC (no self-signed `UIAccess` cert required; optional Microsoft-documented `UIAccess=true` installer included).
- **Zero-Waste Autonomous Runner (`run-task` / `skydive_run_task`)**:
  1. Auto-stops any leaked `voice_listening` session before starting;
  2. Refuses overlapping submissions when Skydive is already `running` (`busy: true`);
  3. Writes Unicode/CJK directly via `IUIAutomationValuePattern.SetValue()` (never touches `Mic`);
  4. Auto-unblocks OpenAI's weekly-limit blue `Continue` checkpoint (`paused_usage_prompt`) by default while strictly whitelisting only `Continue`/`Resume`/`继续` (never `Upgrade`/`Buy`) and respecting a remaining-quota floor (`--min-weekly-limit-pct 5`);
  5. Detects `Couldn't connect to Skydive [Retry]` (`connection_error`): retries once automatically, then stops fast with Windows TUN / UWP loopback guidance instead of hanging until timeout;
  6. Enforces a hard runtime budget (`--timeout-sec`, default `60s`) with **`auto_stop_on_timeout=True` by default**.
- **Read-Only SQLite Receipts & Structured Reply Readback (`--return-reply` / `history` / `skydive_task_history`)**: Opens OpenAI's local `primary.sqlite3` strictly read-only (`?mode=ro`, zero decryption, zero credential access) to attach authoritative `taskId`, `taskState`, `taskTitle`, and `stepCounts` to every `run-task`. With `--return-reply` (`return_reply: true`, crediting the task-title reply insight from MIT-licensed `PallavAg/skydive-mac-cli` & `Wangnov/skydive-cli`), tags the prompt with a random `[SKY-XXXXXX]` marker and extracts fail-closed `replyText` + `replyMatched`.
- **0-Quota Local Voice Input (`listen-send`)**: Local mic RMS VAD → offline local STT (`faster-whisper`, `whisper`, `funasr`, or built-in Windows SAPI) → `send-text`, spending **0 Codex quota while listening**.
- **Anti-Burn Native Voice Guardrails (`voice` / `speak`)**: Opening Skydive's native Realtime Voice+Screen mic requires explicit `--allow-realtime-quota` (`allow_realtime_quota: true`), and `speak` always closes the mic inside a `try/finally` block.

---

## Quick Start (Windows 10/11)

See [INSTALL.md](./INSTALL.md) for Claude Code, Cursor, Codex CLI (`config.toml`), and Antigravity setup details.

```powershell
# 1. Clone & install (builds Bridge, registers global Skill & MCP plugin, runs 21 tests)
git clone https://github.com/pf67/codex-skydive-controller.git
cd codex-skydive-controller
pip install -r python\requirements.txt
.\install.ps1

# 2. Start the persistent elevated Bridge (one UAC approval)
.\scripts\start-bridge-uac.ps1

# 3. Verify readiness & local SQLite task store (0 quota)
python .\python\skydive_cli.py status --screenshot
python .\python\skydive_cli.py history --limit 5

# 4. Run a bounded Agent task (zero voice, auto-Continue, auto-stop on timeout)
python .\python\skydive_cli.py run-task --text "Open Google Chrome and stop immediately once focused" --timeout-sec 45

# 5. Ask Skydive to read data from a desktop app and return structured replyText
python .\python\skydive_cli.py run-task --text "Calculate 311 + 137 in Calculator and return only the number" --return-reply --timeout-sec 45

# 6. Safe dry-run draft (writes text without submitting) + stop
python .\python\skydive_cli.py send-text --text "Hello Skydive!" --no-submit
python .\python\skydive_cli.py stop

# 7. 0-quota local voice input (local mic VAD -> local offline STT -> send-text)
python .\python\skydive_cli.py listen-send --language zh-CN --wait-sec 45
```

---

## MCP Tools Reference (10 Tools)

Point any MCP client (`Claude Code`, `Cursor`, `Codex`, `Antigravity`, `Orca`) to `node <repo>/mcp/mcp-server.mjs`:

| Tool | Purpose |
| :--- | :--- |
| `skydive_run_task` | **[Primary Agent Entrypoint · Zero Waste]** Pre-flight leak/busy guard + text submit + auto-`Continue`/`Retry` + hard timeout auto-stop + SQLite receipt & optional `return_reply: true` structured `replyText` |
| `skydive_task_history` | **[0-Quota · 0-UAC]** Read-only inspection of recent official Skydive tasks from local `primary.sqlite3` (`taskId`, `state`, `title`, `request`, `durationSec`, `stepCounts`) |
| `skydive_status` | Query Bridge/Skydive health, UIA tree, `workingTitle`, `draftText`, `taskStore` status, control rects, optional PNG screenshot |
| `skydive_open` | Launch (`chatgpt-desktop.exe --open-skydive`) or focus/expand Skydive |
| `skydive_send_text` | Low-level text send (`Enter` / `Ctrl+Enter` or `submit: false` dry-run draft) |
| `skydive_listen_and_send` | **[0-Quota Voice]** Local mic VAD (or audio file) → offline local STT → `send_text` |
| `skydive_voice_control` | `stop` always allowed; `start`/`toggle`/`expand` blocked unless explicit `allow_realtime_quota: true` |
| `skydive_speak_command` | Offline SAPI TTS into Skydive native mic (requires `allow_realtime_quota: true`; auto-closes mic in `finally`) |
| `skydive_stop` | Click `Stop Skydive` (or send documented double-`Esc`), optionally hiding the composer |
| `skydive_list_audio` | Inspect WASAPI/MME devices, detect true loopback virtual cables (`VB-Cable`), and list local offline STT engines |

---

## Uninstall
```powershell
.\uninstall.ps1
# If you also ran .\scripts\install-uiaccess.ps1:
.\scripts\uninstall-uiaccess.ps1
```

## License & Acknowledgments
[MIT License](./LICENSE). Independent community project, unaffiliated with OpenAI. The optional `--return-reply` task-title marker readback pattern builds on the MIT-licensed insight pioneered by `PallavAg/skydive-mac-cli` and `Wangnov/skydive-cli`.
