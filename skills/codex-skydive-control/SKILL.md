---
name: codex-skydive-control
description: >-
  Control OpenAI Codex Skydive ("Control computer" floating WinUI 3 overlay on Windows) via
  low-quota text input, 0-quota local-STT voice input (`listen-send`), or guarded native
  Realtime microphone control using the whitelisted local UIA Bridge. Works from any
  Antigravity desktop session, `agy` CLI process, subagent, Codex, or Orca bot via MCP tools
  (`codex_skydive.*`) or the portable Skill CLI helper (`scripts/invoke-skydive.ps1`).
  Use whenever the user asks to operate, send text/voice commands to, monitor, or stop Codex Skydive.
---

# Codex Skydive Control Runbook

## 0. CRITICAL QUOTA RULE (Read First!)
- **NEVER leave Skydive's native microphone (`Listening`) open!**
  Skydive's native `Mic` button (`Speak to Skydive, Share your screen`) opens a live **OpenAI Realtime Multimodal Voice + Continuous Screen Sharing** session that **drains Codex Weekly Limit every second**, even while sitting idle in `Listening`.
- **Always prefer**:
  1. **`skydive_send_text` (`send-text`)** whenever the instruction is already text (minimal quota: Skydive only runs for the seconds needed to perform the task).
  2. **`skydive_listen_and_send` (`listen-send`)** for voice input: records microphone with local VAD (or reads an audio file) and transcribes **100% locally offline (`faster_whisper` / `whisper` / `funasr` / `windows_sapi`) with ZERO Codex quota**, then dispatches the text via `send-text`!
- **`skydive_voice_control(start)` and `skydive_speak_command` are quota-guarded**: they refuse by default unless the user explicitly asks for OpenAI's native Realtime Voice mode (`allow_realtime_quota: true`), and `speak` always auto-stops the mic in a `finally` block!

## 1. How to Call (MCP First, Universal CLI Fallback)

1. **Preferred — MCP Server `codex_skydive`** (auto-loaded via global plugin `codex-skydive-controller`):
   - `skydive_status` (`include_tree`, `capture_screenshot`)
   - `skydive_open`
   - `skydive_send_text` (`text`, `submit`, `reopen_on_complete`, `clear_existing`, `wait_sec`)
   - `skydive_listen_and_send` (**0-quota local voice**: `audio_file`, `input_device`, `language`, `stt_engine`, `stt_model`, `submit`, `wait_sec`)
   - `skydive_voice_control` (`action`: `stop` always allowed; `start`/`toggle`/`expand` require `allow_realtime_quota: true`)
   - `skydive_speak_command` (requires `allow_realtime_quota: true`; auto-closes mic after playback)
   - `skydive_stop` (`hide`)
   - `skydive_list_audio` (lists audio devices, VB-Cable readiness, and local 0-quota STT engines)
2. **Universal CLI Fallback** (works in `agy` headless mode, subagents without MCP, Codex, or Orca from any working directory):
   ```powershell
   & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" <subcommand> [args...]
   ```

## 2. Standard Execution Flow

### Step 1: Check Bridge & Skydive Status
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" status --screenshot
```
- If `bridgeRunning: false`: ask the user to approve one UAC click via:
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" start-bridge
  ```
- If `state == "voice_listening"` unexpectedly, immediately stop it (`skydive_stop` / `voice --action stop`) so it doesn't burn weekly quota!

### Step 2: Text Command (Default & Lowest Quota)
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" send-text --text "打开谷歌浏览器" --wait-sec 45
```
- Pass `--no-submit` (`submit: false`) to stage a draft without executing.

### Step 3: 0-Quota Local Voice Command (`listen-send`)
```powershell
# Live microphone with local VAD -> local offline STT -> send-text (0 quota while listening!)
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" listen-send --language zh-CN --wait-sec 45

# Or transcribe an existing audio file locally -> send-text
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" listen-send --audio-file path\to\cmd.wav --no-submit
```
- Check `list-audio` to see available local STT engines (`faster_whisper` recommended for CN/EN accuracy: `pip install faster-whisper`; `windows_sapi` works with zero extra installs).

### Step 4: Native Realtime Voice (Explicit Opt-In Only)
Only if the user explicitly asks to open Skydive's built-in Realtime Voice+Screen session:
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" voice --action start --allow-realtime-quota
# ALWAYS stop promptly once finished:
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" voice --action stop
```
