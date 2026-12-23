---
name: codex-skydive-control
description: >-
  Control OpenAI Codex Skydive ("Control computer" floating WinUI 3 overlay on Windows) via
  text input, native microphone toggle, or offline TTS virtual-microphone audio injection using
  the whitelisted local UIA Bridge. Works from any Antigravity desktop session, `agy` CLI
  process, subagent, Codex, or Orca bot via MCP tools (`codex_skydive.*`) or the portable Skill
  CLI helper (`scripts/invoke-skydive.ps1`). Use whenever the user asks to operate, send
  text/voice commands to, monitor, or stop Codex Skydive.
---

# Codex Skydive Control Runbook

## 1. How to Call (MCP First, Universal CLI Fallback)

Every Antigravity process can operate Skydive through either path:

1. **Preferred — MCP Server `codex_skydive`** (auto-loaded when the global plugin `codex-skydive-controller` is active):
   - `skydive_status` (`include_tree`, `capture_screenshot`)
   - `skydive_open`
   - `skydive_send_text` (`text`, `submit`, `reopen_on_complete`, `clear_existing`, `wait_sec`)
   - `skydive_voice_control` (`action`: `start` | `stop` | `toggle` | `expand`)
   - `skydive_speak_command` (`text` | `audio_file`, `voice`, `tts_engine`, `rate`, `audio_mode`, `output_device`, `stop_mic_after`, `wait_sec`)
   - `skydive_stop` (`hide`)
   - `skydive_list_audio`
2. **Universal CLI Fallback** (works in `agy` headless mode, subagents without MCP, Codex, or Orca terminals from any working directory):
   ```powershell
   & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" <subcommand> [args...]
   ```

## 2. Architecture & Security Boundary

- `Skydive.exe` (inside Microsoft Store `OpenAI.Codex`) runs at `Integrity=High (0x3000), UIAccess=true`.
- Standard `Medium (0x2000)` processes receive `E_ACCESSDENIED` from Windows UIPI when attempting UIA or `SendInput`.
- The local C# Bridge (`SkydiveBridge.exe`) runs at standard elevated `High (0x3000)` (user-approved via one UAC prompt — no self-signed cert required on tested Windows builds) and enforces:
  1. **Strict target whitelist**: only touches processes matching `*\WindowsApps\OpenAI.Codex_*\app\resources\skydive\Skydive.exe`.
  2. **Hardened IPC**: current-user-only Named Pipe DACL + `Medium` mandatory label (`S:(ML;;NW;;;ME)`) + per-session 256-bit random Bearer Token.
  3. **Zero UAC/UIPI bypass**: never silently elevates; requires explicit user UAC approval when the Bridge is not yet running.

## 3. Standard Execution Flow

### Step 1: Check Bridge & Skydive Status
Call `skydive_status` (or CLI):
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" status --screenshot
```
- If `bridgeRunning: false`: ask the user to approve one standard UAC prompt by running (or let them authorize you to invoke):
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" start-bridge
  ```
- If `bridgeRunning: true` and `uiaAccessible: false` with `E_ACCESSDENIED`: inform the user that this Windows build requires matching `UIAccess=true`, and offer the documented installer:
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" install-uiaccess
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" start-bridge
  ```

### Step 2: Send a Text Command
Use `skydive_send_text` (or CLI):
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" send-text --text "打开谷歌浏览器" --wait-sec 45
```
- Under the hood: expands Skydive (`Rest` UIA `InvokePattern` or `Ctrl+Shift+Space`), writes text directly into `TaskText` via native UIA `ValuePattern.SetValue` (with clipboard backup/restore fallback for multiline/special text), submits with `Enter` (or `Ctrl+Enter` when `--reopen-on-complete` is set), and optionally polls `WorkingTitle` / `state` until `idle`.
- Pass `--no-submit` (or `submit: false`) to stage a draft for human review before sending.

### Step 3: Voice Input Control
- **Human microphone mode** (activate Skydive's native mic button so the user speaks directly):
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" voice --action start
  ```
  Stop voice session cleanly (`Stop Skydive` prioritized):
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" voice --action stop
  ```
- **Agent TTS → Virtual Microphone injection**:
  1. Check audio routing via `skydive_list_audio` (`list-audio`).
  2. Default TTS engine is **offline Windows SAPI** (`Microsoft Huihui Desktop` for Chinese, `Microsoft Zira Desktop` for English + `ffmpeg` 48kHz stereo WAV) with zero network dependency.
  3. Under `audio_mode="auto"`, playback only runs when a true local-loopback virtual cable (e.g., `VB-Cable`: `CABLE Input` / `CABLE Output`) is detected; it refuses to blast speakers unprompted (and rejects non-loopback virtual devices like `ToDesk Virtual Audio`).
  4. Only pass `--audio-mode acoustic` if the user explicitly approves audible speaker playback into their physical microphone.

### Step 4: Emergency Stop & Monitoring
- Wait for an in-flight task: `invoke-skydive.ps1 wait --timeout-sec 120`
- Stop immediately: `skydive_stop` (`invoke-skydive.ps1 stop` or `stop --hide`).
