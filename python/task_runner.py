"""Zero-waste Agent-to-Skydive task runner with hard quota-burn guardrails.

Enforces all anti-waste invariants automatically for autonomous agent control:
  1. Never touches Skydive's native Realtime microphone ("Speak to Skydive, Share your screen").
  2. Pre-flight check: if Skydive was accidentally left in `voice_listening`, immediately stops
     it to halt weekly-limit drain before proceeding.
  3. Busy protection: if Skydive is already `running`, refuses duplicate submission by default
     (`busy=True`) unless `stop_if_busy=True` is explicitly requested.
  4. Hard execution budget (`timeout_sec`, default 60s) with `auto_stop_on_timeout=True` by
     default: if Skydive stalls or loops past the budget, immediately invokes `Stop Skydive`
     so zero unattended quota is wasted.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, Optional

from pipe_client import SkydiveBridgeClient


def _extract_usage_notice(status_obj: Optional[Dict[str, Any]]) -> Optional[str]:
    if not isinstance(status_obj, dict):
        return None
    candidates = [str(status_obj.get("workingTitle") or "")]
    controls = status_obj.get("controls")
    if isinstance(controls, dict):
        for ctrl in controls.values():
            if isinstance(ctrl, dict):
                candidates.append(str(ctrl.get("name") or ""))
    for text in candidates:
        if re.search(r"(weekly limit|usage|limit\s*·|resets\s)", text, re.I):
            return text.strip()
    return None


def run_agent_task(
    client: SkydiveBridgeClient,
    text: str,
    timeout_sec: float = 60.0,
    poll_ms: int = 500,
    auto_stop_on_timeout: bool = True,
    stop_if_busy: bool = False,
    reopen_on_complete: bool = False,
    capture_after: bool = False,
) -> Dict[str, Any]:
    """Executes a single bounded text task on Skydive with strict anti-waste guardrails."""
    clean_text = (text or "").strip()
    if not clean_text:
        return {"ok": False, "error": "Task 'text' must be a non-empty instruction."}
    if timeout_sec <= 0:
        timeout_sec = 60.0

    started_at = time.monotonic()

    # 1. Pre-flight status check
    pre = client.status(include_tree=False, capture_screenshot=False)
    if not pre.get("bridgeRunning", pre.get("ok", False)):
        return {
            "ok": False,
            "bridgeRunning": False,
            "error": pre.get("error") or "SkydiveBridge is not running.",
            "startScript": pre.get("startScript"),
        }

    pre_state = str(pre.get("state") or "unknown")
    leaked_voice_stopped = False
    stopped_prior_task = False

    # 2. Immediately halt any accidental quota-draining Realtime Listening session
    if pre_state == "voice_listening":
        client.stop(hide=False)
        leaked_voice_stopped = True
        time.sleep(0.35)
        pre = client.status(include_tree=False, capture_screenshot=False)
        pre_state = str(pre.get("state") or "unknown")

    # 3. Refuse overlapping duplicate submission unless caller explicitly opts into stopping prior run
    if pre_state == "running":
        if not stop_if_busy:
            return {
                "ok": False,
                "busy": True,
                "state": pre_state,
                "workingTitle": pre.get("workingTitle", ""),
                "error": (
                    "Skydive is already running a task. Refusing duplicate submission to prevent "
                    "overlapping quota burn. Wait with `wait`, stop with `stop`, or pass stop_if_busy=True."
                ),
            }
        client.stop(hide=False)
        stopped_prior_task = True
        time.sleep(0.35)

    # 4. Dispatch concise text command via native UIA ValuePattern (NEVER opens voice/mic!)
    send_res = client.send_text(
        text=clean_text,
        submit=True,
        reopen_on_complete=reopen_on_complete,
        clear_existing=True,
    )
    if not send_res.get("ok"):
        return {
            "ok": False,
            "phase": "send_text",
            "error": send_res.get("error") or "Failed sending text to Skydive.",
            "sendResult": send_res,
            "leakedVoiceStopped": leaked_voice_stopped,
            "stoppedPriorTask": stopped_prior_task,
        }

    # 5. Wait within strict execution budget; guaranteed auto-stop on timeout or interruption
    wait_res: Optional[Dict[str, Any]] = None
    auto_stopped = False
    stop_res: Optional[Dict[str, Any]] = None
    interrupted = False

    try:
        wait_res = client.wait_idle(timeout_ms=int(timeout_sec * 1000), poll_ms=int(poll_ms))
        if wait_res.get("timedOut") and auto_stop_on_timeout:
            stop_res = client.stop(hide=False)
            auto_stopped = True
    except BaseException:
        interrupted = True
        if auto_stop_on_timeout:
            try:
                client.stop(hide=False)
                auto_stopped = True
            except Exception:
                pass
        raise

    # 6. Final state & optional visual verification screenshot
    final_status = (
        client.status(include_tree=False, capture_screenshot=True)
        if capture_after
        else (stop_res or wait_res or send_res)
    )
    usage_notice = (
        _extract_usage_notice(final_status)
        or _extract_usage_notice(wait_res)
        or _extract_usage_notice(pre)
    )

    timed_out = bool(wait_res and wait_res.get("timedOut"))
    total_ms = int(round((time.monotonic() - started_at) * 1000))
    return {
        "ok": not timed_out,
        "completed": not timed_out and not interrupted,
        "timedOut": timed_out,
        "autoStopped": auto_stopped,
        "leakedVoiceStopped": leaked_voice_stopped,
        "stoppedPriorTask": stopped_prior_task,
        "quotaMode": "agent_text_bounded_zero_voice",
        "elapsedMs": total_ms,
        "inputMethod": send_res.get("inputMethod"),
        "submitMethod": send_res.get("submitMethod"),
        "finalState": final_status.get("state") if isinstance(final_status, dict) else "unknown",
        "workingTitle": final_status.get("workingTitle", "") if isinstance(final_status, dict) else "",
        "usageNotice": usage_notice,
        "screenshotPath": final_status.get("screenshotPath") if isinstance(final_status, dict) else None,
        "timeline": wait_res.get("timeline", []) if isinstance(wait_res, dict) else [],
    }
