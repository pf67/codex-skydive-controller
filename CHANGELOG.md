# Changelog

All notable changes to `codex-skydive-controller` are documented here.

## [1.3.0] - 2026-12-24
### Added
- **Read-Only SQLite Task Store (`python/task_store.py`)**: Automatically discovers OpenAI's local `primary.sqlite3` (`%USERPROFILE%\.codex\skydive\tasks\...\primary.sqlite3`) and opens it strictly read-only (`?mode=ro` + `PRAGMA query_only = ON`) without writing, decrypting `ciphertext`, or touching credentials.
- **Authoritative Task Receipts on Every `run-task`**: Snapshots high-water `maxTaskId` before submission and attaches `taskId`, `submissionId`, `taskState`, `taskTitle`, `taskReason`, `requestMatched`, and `stepCounts` (`reasoning`, `command`, `command_result`) after completion.
- **Structured Title-Reply Readback (`--return-reply` / MCP `return_reply: true`)**: Appends a unique random end-marker `[SKY-XXXXXX]` and extracts fail-closed `replyText` + `replyMatched` from the completed task title in `primary.sqlite3` (acknowledging the task-title reply pattern from MIT-licensed `PallavAg/skydive-mac-cli` & `Wangnov/skydive-cli`).
- **0-Quota, 0-UAC History Command**: Added CLI `history --limit N` and 10th MCP tool `skydive_task_history`; `status` now reports `taskStore` availability.
- **Safer Bridge Rebuilds**: Added `-StopRunning` switch and clear lock diagnostics to `scripts/build-bridge.ps1`.
- **One-Prompt Install Guide**: Added `INSTALL.md` and expanded comparison & client config docs in `README.md` and `README.zh-CN.md`.
- Expanded unit & MCP protocol test suite to **21/21 passing tests**.

## [1.2.3] - 2026-12-24
### Added
- **Network Disconnect Detection (`connection_error`)**: Recognizes Skydive's `Couldn't connect to Skydive [Retry]` toast even while the top `Stop` square remains visible, retries once via whitelisted `retry_prompt`, and otherwise auto-stops fast with Windows TUN / UWP loopback diagnostics instead of waiting out the full timeout.

## [1.2.2] - 2026-12-24
### Added
- **Default Auto-Unblock for Weekly-Limit Pause (`paused_usage_prompt`)**: Detects OpenAI's `Usage, Paused · XX% of weekly limit left` + blue `Continue` button checkpoint, clicks strictly whitelisted `Continue`/`Resume`/`继续` buttons automatically by default (never `Upgrade`/`Buy`), enforces a configurable remaining-quota safety floor (`--min-weekly-limit-pct 5`) and retry cap (`max_usage_continues=2`), and avoids transient-`idle` races after resume.

## [1.2.0] - 2026-12-23
### Added
- **Primary Agent Runner (`run-task` / `skydive_run_task`)**: Pre-flight leaked-`voice_listening` cleanup, busy protection against duplicate submissions, pure UIA `ValuePattern` text submission, and default `auto_stop_on_timeout=True` hard runtime budget.

## [1.1.0] - 2026-12-23
### Added
- **0-Quota Local Voice Pipeline (`listen-send` / `skydive_listen_and_send`)**: Local mic RMS VAD + offline STT (`faster-whisper`, `whisper`, `funasr`, Windows SAPI) → `send-text`.
- **Realtime Mic Quota Guardrails**: Default opt-in gate (`--allow-realtime-quota`) on `voice start/toggle/expand` and `speak`; offline Windows SAPI TTS default with `try/finally` auto-mic-close.

## [1.0.0] - 2026-12-23
### Added
- Initial release of zero-SDK C# `SkydiveBridge.exe` (`CUIAutomation8` + hardened Named Pipe), Python CLI, Node.js stdio MCP server, and universal Agent Skill.
