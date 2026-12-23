---
name: codex-skydive-control
description: >-
  Autonomously orchestrate OpenAI Codex Skydive ("Control computer" WinUI 3 overlay on Windows)
  with strict zero-quota-waste guardrails (`skydive_run_task` / `run-task`). Works from any
  Antigravity desktop session, `agy` CLI process, subagent, Codex, or Orca bot via MCP tools
  (`codex_skydive.*`) or the portable Skill CLI helper (`scripts/invoke-skydive.ps1`).
  Use whenever an agent needs to delegate native Windows GUI actions to Codex Skydive, monitor
  its progress, or stop it safely without wasting Codex weekly limit.
---

# Codex Skydive Autonomous Control Runbook (Zero-Waste Agent Mode)

## 0. Agent Quota-Conservation Rules (Mandatory!)

1. **0-Quota Local Tools First**: NEVER delegate work to Skydive that you can perform directly via local shell/file/git/browser tools (`run_command`, `read_file`, `edit_file`, `browser`, etc.). Reserve Skydive strictly for native Windows desktop GUI actions that require clicking/operating third-party desktop apps.
2. **Always Use Text Mode via `skydive_run_task` (`run-task`)**:
   - **NEVER open Skydive's native microphone (`Listening` / `Speak to Skydive, Share your screen`)** for agent automation — it streams live audio + continuous desktop screenshots to OpenAI Realtime and drains Codex Weekly Limit every single second!
   - Always prefer **`skydive_run_task`** (`invoke-skydive.ps1 run-task --text "..." --timeout-sec 60`), which automatically enforces:
     - Pre-flight leak check (auto-stops Skydive if accidentally left in `voice_listening`).
     - Usage-checkpoint auto-unblock (`paused_usage_prompt` when OpenAI pauses at a weekly-limit threshold with the blue `Continue` button): enabled by default (`auto_continue_usage_pause: true`) when remaining weekly quota `>= 5%` (`min_weekly_limit_pct`), strictly whitelisted to `Continue`/`Resume`/`继续` buttons only (never `Upgrade`/`Buy`), capped at 2 retries per task so automation never stalls or loops.
     - Busy protection (refuses duplicate overlapping submissions by default).
     - Connection-error fast-fail (`connection_error` on `Couldn't connect to Skydive [Retry]`): retries once automatically, then stops cleanly instead of waiting out the full timeout.
     - Read-only SQLite task receipt & optional structured reply readback (`return_reply: true` / `--return-reply`): matches the newly created official task in `primary.sqlite3` (strictly read-only, zero decryption) to return `taskId`, `taskState`, `taskTitle`, `stepCounts`, and verified `replyText` / `replyMatched`.
     - Native UIA `ValuePattern` text submission (never touches `Mic`).
     - Hard time budget (`timeout_sec`, default `60s`) with **`auto_stop_on_timeout: true`** so a stuck or looping Skydive run is immediately stopped instead of burning quota unattended.
3. **One-Shot Bounded Prompts**: Combine related GUI actions into **one concise, self-contained instruction with an explicit stop condition** (e.g., `"打开微信并把窗口置顶，完成后立即停止，不要发送任何消息"`). Avoid multi-turn back-and-forth chatter.
4. **Never Retry Blindly**: If `skydive_run_task` times out and auto-stops, inspect `timeline` and desktop state (`status --screenshot`) before deciding whether to re-dispatch.

## 1. How to Invoke (MCP First, Universal CLI Fallback)

1. **Preferred — MCP Server `codex_skydive`** (auto-loaded via global plugin `codex-skydive-controller`):
   - **`skydive_run_task`** (**Primary Agent Entrypoint**): `{ text, timeout_sec=60, auto_stop_on_timeout=true, stop_if_busy=false, auto_continue_usage_pause=true, min_weekly_limit_pct=5, return_reply=false, capture_after=false }`
   - `skydive_task_history` (`limit=10`): 0-quota, 0-UAC read-only inspection of recent official Skydive tasks from local `primary.sqlite3`
   - `skydive_status` (`include_tree`, `capture_screenshot`)
   - `skydive_stop` (`hide`)
   - `skydive_send_text` (low-level text send; supports `submit: false` for dry-run draft staging)
   - `skydive_open`
   - `skydive_listen_and_send` (human voice via 0-quota local VAD + offline STT → `send-text`)
   - `skydive_list_audio`
   - `skydive_voice_control` / `skydive_speak_command` (quota-guarded; blocked unless explicit `allow_realtime_quota: true`)

2. **Universal CLI Fallback** (works in `agy` headless mode, subagents without MCP, Codex, or Orca from ANY working directory):
   ```powershell
   & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" run-task --text "打开谷歌浏览器，激活窗口后立即停止" --timeout-sec 45
   ```

## 2. Standard Autonomous Execution Flow

### Step 1: Check Readiness (0 Quota)
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" status
```
- If `bridgeRunning: false`: ask the user to approve one UAC click via:
  ```powershell
  & "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" start-bridge
  ```
- If `state == "voice_listening"` unexpectedly: immediately call `skydive_stop` (`invoke-skydive.ps1 stop`)!

### Step 2: Execute Bounded Desktop Task (`skydive_run_task` / `run-task`)
```powershell
& "$env:USERPROFILE\.agents\skills\codex-skydive-control\scripts\invoke-skydive.ps1" run-task --text "<清晰、带明确停止条件的指令>" --timeout-sec 60 --capture-after
```
- Inspect returned JSON: `completed`, `timedOut`, `connectionError`, `pausedUsagePrompt`, `usagePauseContinued`, `weeklyLimitLeftPct`, `autoStopped`, `elapsedMs`, `taskId`, `taskState`, `taskTitle`, `replyMatched`, `replyText`, `timeline`, `finalState`, `usageNotice`.
- When you need Skydive to look up a value from a desktop app and return it to you, pass `return_reply: true` (`--return-reply`) and verify `replyMatched: true` before trusting `replyText`.
- If `pausedUsagePrompt: true` (e.g., `quotaFloorReached: true` or `auto_continue_usage_pause: false`), inform the user of `usageNotice` and wait for confirmation.
- Verify the real desktop side-effect independently (e.g. process/window/file check) before reporting success.

### Step 3: Emergency Stop
Call `skydive_stop` (`invoke-skydive.ps1 stop` or `stop --hide`) at any time to immediately halt Skydive.
