#!/usr/bin/env python3
"""Unified CLI for controlling OpenAI Codex Skydive (text + voice + status + stop)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure sibling imports work regardless of CWD
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipe_client import (
    INSTALL_UIACCESS_SCRIPT_PATH,
    START_SCRIPT_PATH,
    BridgeNotRunningError,
    SkydiveBridgeClient,
)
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

    sp_text = sub.add_parser("send-text", help="Type and optionally submit a text command to Skydive")
    sp_text.add_argument("--text", required=True, help="Text instruction to send to Skydive")
    sp_text.add_argument("--no-submit", action="store_true", help="Fill draft without pressing Enter")
    sp_text.add_argument("--reopen-on-complete", action="store_true", help="Submit with Ctrl+Enter to reopen on completion")
    sp_text.add_argument("--keep-existing", action="store_true", help="Append instead of clearing existing draft")
    sp_text.add_argument("--wait-sec", type=float, default=0.0, help="Optionally wait up to N seconds for task completion")

    sp_voice = sub.add_parser("voice", help="Control Skydive native microphone button")
    sp_voice.add_argument("--action", choices=["start", "stop", "toggle", "expand"], default="toggle")

    sp_speak = sub.add_parser("speak", help="Synthesize TTS (or play audio file) into Skydive voice input")
    sp_speak.add_argument("--text", default=None, help="Text to synthesize via edge-tts")
    sp_speak.add_argument("--audio-file", default=None, help="Existing audio file (.wav/.mp3/etc.) to play")
    sp_speak.add_argument("--voice", default=None, help="Override TTS voice (default: Microsoft Huihui/Zira Desktop)")
    sp_speak.add_argument("--tts-engine", choices=["auto", "sapi", "edge_tts"], default="auto", help="TTS engine (auto/sapi offline or edge_tts with SAPI fallback)")
    sp_speak.add_argument("--rate", default="+0%", help="Speech rate adjustment (e.g. +10%%)")
    sp_speak.add_argument("--audio-mode", choices=["auto", "virtual_cable", "acoustic"], default="auto")
    sp_speak.add_argument("--output-device", default=None, help="Explicit sounddevice index or substring name")
    sp_speak.add_argument("--stop-mic-after", action="store_true", help="Toggle Skydive mic off after playback")
    sp_speak.add_argument("--wait-sec", type=float, default=0.0, help="Wait up to N seconds for Skydive to finish")

    sp_stop = sub.add_parser("stop", help="Stop active Skydive task")
    sp_stop.add_argument("--hide", action="store_true", help="Also hide the Skydive composer")

    sp_wait = sub.add_parser("wait", help="Poll Skydive until idle/completed or timeout")
    sp_wait.add_argument("--timeout-sec", type=float, default=120.0)
    sp_wait.add_argument("--poll-ms", type=int, default=500)

    sub.add_parser("list-audio", help="List audio devices and check virtual loopback cable readiness")
    sub.add_parser("bridge-stop", help="Gracefully stop the SkydiveBridge daemon")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    client = SkydiveBridgeClient()

    try:
        if args.cmd == "list-audio":
            return _emit(list_audio_devices())
        if args.cmd == "status":
            return _emit(client.status(include_tree=args.include_tree, capture_screenshot=args.screenshot), exit_on_error=False)
        if args.cmd == "open":
            return _emit(client.open())
        if args.cmd == "send-text":
            res = client.send_text(
                text=args.text,
                submit=not args.no_submit,
                reopen_on_complete=args.reopen_on_complete,
                clear_existing=not args.keep_existing,
            )
            if res.get("ok") and not args.no_submit and args.wait_sec > 0:
                res["waitResult"] = client.wait_idle(timeout_ms=int(args.wait_sec * 1000))
            return _emit(res)
        if args.cmd == "voice":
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
                stop_mic_after=args.stop_mic_after,
                wait_sec=args.wait_sec,
            )
            return _emit(res)
        if args.cmd == "stop":
            return _emit(client.stop(hide=args.hide))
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
