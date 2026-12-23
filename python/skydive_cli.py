#!/usr/bin/env python3
"""Unified CLI for controlling OpenAI Codex Skydive (text + 0-quota local voice + guarded native mic)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure sibling imports work regardless of CWD
sys.path.insert(0, str(Path(__file__).resolve().parent))

from local_stt import detect_available_stt_engines, listen_and_send_to_skydive
from pipe_client import (
    INSTALL_UIACCESS_SCRIPT_PATH,
    START_SCRIPT_PATH,
    BridgeNotRunningError,
    SkydiveBridgeClient,
)
from task_runner import run_agent_task
from task_store import list_recent_tasks, snapshot_high_water
from voice_audio import list_audio_devices, speak_to_skydive


def _emit(obj: dict, exit_on_error: bool = True) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(obj, ensure_ascii=False, indent=2))
    if exit_on_error and not obj.get("ok", False):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Control OpenAI Codex Skydive via whitelisted local UIA Bridge.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_status = sub.add_parser("status", help="Inspect Bridge + Skydive state & controls")
    sp_status.add_argument("--include-tree", action="store_true", help="Include full WinUI UIA node list")
    sp_status.add_argument("--screenshot", action="store_true", help="Capture Skydive top pill PNG screenshot")

    sub.add_parser("open", help="Launch or expand/focus Skydive composer")

    sp_run = sub.add_parser(
        "run-task",
        help="PRIMARY Agent entrypoint: bounded text task with pre-flight busy/voice-leak guard + guaranteed auto-stop on timeout",
    )
    sp_run.add_argument("--text", required=True, help="Concise, self-contained task instruction with clear stop condition")
    sp_run.add_argument("--timeout-sec", type=float, default=60.0, help="Hard runtime budget in seconds (default: 60)")
    sp_run.add_argument("--poll-ms", type=int, default=500, help="Status poll interval in ms (default: 500)")
    sp_run.add_argument("--no-auto-stop", action="store_true", help="Do NOT auto-click Stop Skydive if timeout is reached (not recommended)")
    sp_run.add_argument("--stop-if-busy", action="store_true", help="Stop an existing running task before submitting the new one")
    sp_run.add_argument(
        "--no-auto-continue-usage-pause",
        action="store_true",
        help="Do NOT auto-click Skydive's blue 'Continue' button if paused on a weekly-limit usage checkpoint (default: auto-click when remaining quota >= floor)",
    )
    sp_run.add_argument(
        "--min-weekly-limit-pct",
        type=int,
        default=5,
        help="Minimum remaining weekly limit %% required to auto-click 'Continue' (default: 5)",
    )
    sp_run.add_argument(
        "--return-reply",
        action="store_true",
        help="Tag prompt with a random end-marker so Skydive writes the concise result into task title, then extract verified replyText read-only from primary.sqlite3",
    )
    sp_run.add_argument(
        "--no-task-store",
        action="store_true",
        help="Skip read-only lookup against local Skydive primary.sqlite3 task store",
    )
    sp_run.add_argument("--reopen-on-complete", action="store_true", help="Submit with Ctrl+Enter to reopen on completion")
    sp_run.add_argument("--capture-after", action="store_true", help="Capture final top-pill verification screenshot after completion")

    sp_text = sub.add_parser("send-text", help="Low-level text send (for autonomous agents, prefer run-task)")
    sp_text.add_argument("--text", required=True, help="Text instruction to send to Skydive")
    sp_text.add_argument("--no-submit", action="store_true", help="Fill draft without pressing Enter")
    sp_text.add_argument("--reopen-on-complete", action="store_true", help="Submit with Ctrl+Enter to reopen on completion")
    sp_text.add_argument("--keep-existing", action="store_true", help="Append instead of clearing existing draft")
    sp_text.add_argument("--wait-sec", type=float, default=0.0, help="Optionally wait up to N seconds for task completion")
    sp_text.add_argument("--auto-stop-on-timeout", action="store_true", help="Automatically click Stop Skydive if --wait-sec times out")

    sp_listen = sub.add_parser(
        "listen-send",
        help="0-quota voice input: record local mic (VAD) or audio file -> local offline STT -> send-text to Skydive",
    )
    sp_listen.add_argument("--audio-file", default=None, help="Transcribe an existing audio file instead of live mic recording")
    sp_listen.add_argument("--input-device", default=None, help="Microphone device index or substring name")
    sp_listen.add_argument("--language", default="zh-CN", help="Recognition language/culture (default: zh-CN)")
    sp_listen.add_argument(
        "--stt-engine",
        choices=["auto", "faster_whisper", "whisper", "funasr", "windows_sapi"],
        default="auto",
        help="Local offline STT engine (default: auto)",
    )
    sp_listen.add_argument("--stt-model", default=None, help="Optional STT model name/path override")
    sp_listen.add_argument("--max-wait-sec", type=float, default=10.0, help="Max seconds to wait for speech to begin")
    sp_listen.add_argument("--max-record-sec", type=float, default=20.0, help="Max recording duration once speaking")
    sp_listen.add_argument("--silence-sec", type=float, default=1.2, help="Trailing silence seconds to stop recording")
    sp_listen.add_argument("--energy-threshold", type=float, default=0.012, help="VAD RMS energy threshold")
    sp_listen.add_argument("--no-submit", action="store_true", help="Stage recognized text as draft without pressing Enter")
    sp_listen.add_argument("--reopen-on-complete", action="store_true", help="Submit with Ctrl+Enter")
    sp_listen.add_argument("--wait-sec", type=float, default=0.0, help="Wait up to N seconds for Skydive task completion")

    sp_voice = sub.add_parser(
        "voice",
        help="Control Skydive native Realtime Voice+Screen mic (WARNING: Listening burns Codex weekly quota; prefer listen-send)",
    )
    sp_voice.add_argument("--action", choices=["start", "stop", "toggle", "expand"], default="stop")
    sp_voice.add_argument(
        "--allow-realtime-quota",
        action="store_true",
        help="Explicit opt-in required for 'start'/'toggle' because Skydive native Listening burns Codex weekly limit continuously.",
    )

    sp_speak = sub.add_parser(
        "speak",
        help="Synthesize TTS (or play audio file) into Skydive native mic (requires --allow-realtime-quota; auto-stops mic after playback)",
    )
    sp_speak.add_argument("--text", default=None, help="Text to synthesize via offline SAPI / edge-tts")
    sp_speak.add_argument("--audio-file", default=None, help="Existing audio file (.wav/.mp3/etc.) to play")
    sp_speak.add_argument("--voice", default=None, help="Override TTS voice (default: Microsoft Huihui/Zira Desktop)")
    sp_speak.add_argument("--tts-engine", choices=["auto", "sapi", "edge_tts"], default="auto")
    sp_speak.add_argument("--rate", default="+0%", help="Speech rate adjustment (e.g. +10%%)")
    sp_speak.add_argument("--audio-mode", choices=["auto", "virtual_cable", "acoustic"], default="auto")
    sp_speak.add_argument("--output-device", default=None, help="Explicit sounddevice index or substring name")
    sp_speak.add_argument(
        "--keep-mic-open",
        action="store_true",
        help="Keep Skydive mic open after playback (NOT recommended: burns Codex weekly limit while idle).",
    )
    sp_speak.add_argument(
        "--allow-realtime-quota",
        action="store_true",
        help="Explicit opt-in required to open Skydive's Realtime Voice+Screen session.",
    )
    sp_speak.add_argument("--wait-sec", type=float, default=0.0, help="Wait up to N seconds for Skydive to finish")

    sp_stop = sub.add_parser("stop", help="Stop active Skydive task / Listening session immediately")
    sp_stop.add_argument("--hide", action="store_true", help="Also hide the Skydive composer")

    sub.add_parser("continue-prompt", help="Click Skydive's 'Continue' button when paused on a weekly-limit usage checkpoint")

    sp_wait = sub.add_parser("wait", help="Poll Skydive until idle/completed or timeout")
    sp_wait.add_argument("--timeout-sec", type=float, default=120.0)
    sp_wait.add_argument("--poll-ms", type=int, default=500)

    sub.add_parser("list-audio", help="List audio devices, virtual cable status, and local 0-quota STT engines")
    sp_hist = sub.add_parser(
        "history",
        help="0-quota read-only lookup of recent official Skydive tasks from local primary.sqlite3 (no UIA/UAC needed)",
    )
    sp_hist.add_argument("--limit", type=int, default=10, help="Maximum recent tasks to return (default: 10)")
    sp_hist.add_argument("--db-path", default=None, help="Optional explicit path to Skydive primary.sqlite3")
    sub.add_parser("bridge-stop", help="Gracefully stop the SkydiveBridge daemon")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    client = SkydiveBridgeClient()

    try:
        if args.cmd == "list-audio":
            info = list_audio_devices()
            info["localStt"] = detect_available_stt_engines()
            return _emit(info)
        if args.cmd == "history":
            return _emit(list_recent_tasks(limit=args.limit, db_path=args.db_path), exit_on_error=False)
        if args.cmd == "status":
            st = client.status(include_tree=args.include_tree, capture_screenshot=args.screenshot)
            st["taskStore"] = snapshot_high_water(skydive_pid=st.get("skydivePid") if isinstance(st, dict) else None)
            return _emit(st, exit_on_error=False)
        if args.cmd == "open":
            return _emit(client.open())
        if args.cmd == "run-task":
            return _emit(
                run_agent_task(
                    client=client,
                    text=args.text,
                    timeout_sec=args.timeout_sec,
                    poll_ms=args.poll_ms,
                    auto_stop_on_timeout=not args.no_auto_stop,
                    stop_if_busy=args.stop_if_busy,
                    auto_continue_usage_pause=not args.no_auto_continue_usage_pause,
                    min_weekly_limit_pct=args.min_weekly_limit_pct,
                    return_reply=args.return_reply,
                    read_task_store=not args.no_task_store,
                    reopen_on_complete=args.reopen_on_complete,
                    capture_after=args.capture_after,
                )
            )
        if args.cmd == "send-text":
            res = client.send_text(
                text=args.text,
                submit=not args.no_submit,
                reopen_on_complete=args.reopen_on_complete,
                clear_existing=not args.keep_existing,
            )
            if res.get("ok") and not args.no_submit and args.wait_sec > 0:
                wr = client.wait_idle(timeout_ms=int(args.wait_sec * 1000))
                res["waitResult"] = wr
                if wr.get("timedOut") and args.auto_stop_on_timeout:
                    res["autoStopResult"] = client.stop(hide=False)
                    res["autoStopped"] = True
            return _emit(res)
        if args.cmd == "listen-send":
            res = listen_and_send_to_skydive(
                client=client,
                audio_file=args.audio_file,
                input_device=args.input_device,
                language=args.language,
                stt_engine=args.stt_engine,
                stt_model=args.stt_model,
                max_wait_sec=args.max_wait_sec,
                max_record_sec=args.max_record_sec,
                silence_sec=args.silence_sec,
                energy_threshold=args.energy_threshold,
                submit=not args.no_submit,
                reopen_on_complete=args.reopen_on_complete,
                wait_sec=args.wait_sec,
            )
            return _emit(res)
        if args.cmd == "voice":
            if args.action in ("start", "toggle", "expand") and not args.allow_realtime_quota:
                return _emit(
                    {
                        "ok": False,
                        "quotaGuardBlocked": True,
                        "error": (
                            f"Blocked 'voice --action {args.action}' by quota guardrail: Skydive's native microphone "
                            "('Speak to Skydive, Share your screen') streams live audio + desktop frames and continuously "
                            "consumes Codex Weekly Limit even while sitting in 'Listening'."
                        ),
                        "recommendedAlternatives": [
                            "Use `listen-send` (`skydive_listen_and_send`) for 0-quota local microphone VAD + offline STT -> `send-text`.",
                            "If you explicitly want OpenAI Realtime Voice, pass `--allow-realtime-quota` and call `voice --action stop` immediately when done.",
                        ],
                    }
                )
            return _emit(client.voice_control(action=args.action))
        if args.cmd == "speak":
            res = speak_to_skydive(
                client=client,
                text=args.text,
                audio_file=args.audio_file,
                voice=args.voice,
                rate=args.rate,
                tts_engine=args.tts_engine,
                audio_mode=args.audio_mode,
                output_device=args.output_device,
                stop_mic_after=not args.keep_mic_open,
                allow_realtime_quota=args.allow_realtime_quota,
                wait_sec=args.wait_sec,
            )
            return _emit(res)
        if args.cmd == "stop":
            return _emit(client.stop(hide=args.hide))
        if args.cmd == "continue-prompt":
            return _emit(client.continue_prompt())
        if args.cmd == "wait":
            return _emit(client.wait_idle(timeout_ms=int(args.timeout_sec * 1000), poll_ms=args.poll_ms))
        if args.cmd == "bridge-stop":
            return _emit(client.shutdown())
        return _emit({"ok": False, "error": f"Unknown command: {args.cmd}"})
    except BridgeNotRunningError as exc:
        return _emit(
            {
                "ok": False,
                "bridgeRunning": False,
                "error": str(exc),
                "startScript": START_SCRIPT_PATH,
                "installUiAccessScript": INSTALL_UIACCESS_SCRIPT_PATH,
            }
        )
    except Exception as exc:
        return _emit({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    raise SystemExit(main())
