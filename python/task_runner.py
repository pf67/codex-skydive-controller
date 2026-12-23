"""Zero-waste Agent-to-Skydive task runner with hard quota-burn guardrails.

Enforces all anti-waste invariants automatically for autonomous agent control:
  1. Never touches Skydive's native Realtime microphone ("Speak to Skydive, Share your screen").
  2. Pre-flight check: if Skydive was accidentally left in `voice_listening`, immediately stops
     it to halt weekly-limit drain before proceeding.
  3. Usage-checkpoint awareness: if Skydive pauses on OpenAI's weekly-limit checkpoint banner
     (`Usage, Paused · XX% of weekly limit left` + `Continue`), detects `paused_usage_prompt`
     immediately instead of polling to timeout, and only clicks `Continue` when the caller
     explicitly opts in via `auto_continue_usage_pause=True`.
  4. Busy protection: if Skydive is already `running`, refuses duplicate submission by default
     (`busy=True`) unless `stop_if_busy=True` is explicitly requested.
  5. Hard execution budget (`timeout_sec`, default 60s) with `auto_stop_on_timeout=True` by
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
        if re.search(r"(weekly limit|usage,\s*paused|limit\s*·|resets\s)", text, re.I):
            return text.strip()
    return None


def _is_usage_pause_status(status_obj: Optional[Dict[str, Any]]) -> bool:
    """Detects Skydive's weekly-limit 'Paused ... [Continue]' prompt (works on new & older Bridges)."""
    if not isinstance(status_obj, dict):
        return False
    state = str(status_obj.get("state") or "").lower()
    if state == "paused_usage_prompt":
        return True
    controls = status_obj.get("controls")
    has_stop_btn = isinstance(controls, dict) and "Stop" in controls
    has_continue_btn = (
        isinstance(controls, dict)
        and isinstance(controls.get("Action"), dict)
        and "continue" in str(controls["Action"].get("name") or "").lower()
    )
    if has_continue_btn and not has_stop_btn:
        return True
    wt = str(status_obj.get("workingTitle") or "")
    if not has_stop_btn and re.search(r"usage,\s*paused|paused\s*·.*limit", wt, re.I):
        return True
    return False


def run_agent_task(
    client: SkydiveBridgeClient,
    text: str,
    timeout_sec: float = 60.0,
    poll_ms: int = 500,
    auto_stop_on_timeout: bool = True,
    stop_if_busy: bool = False,
    auto_continue_usage_pause: bool = False,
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
    usage_pause_continued = False

    # 2. Immediately halt any accidental quota-draining Realtime Listening session
    if pre_state == "voice_listening":
        client.stop(hide=False)
        leaked_voice_stopped = True
        time.sleep(0.35)
        pre = client.status(include_tree=False, capture_screenshot=False)
        pre_state = str(pre.get("state") or "unknown")

    # 3. Check for OpenAI's weekly-limit 'Paused ... [Continue]' prompt before dispatching
    if _is_usage_pause_status(pre):
        usage_notice = _extract_usage_notice(pre)
        if not auto_continue_usage_pause:
            return {
                "ok": False,
                "completed": False,
                "pausedUsagePrompt": True,
                "state": "paused_usage_prompt",
                "usageNotice": usage_notice,
                "workingTitle": pre.get("workingTitle", ""),
                "error": (
                    "Skydive is paused on a weekly-limit usage checkpoint ('Continue' button). "
                    "Click Continue once or retry with auto_continue_usage_pause=True."
                ),
            }
        cont_res = client.continue_prompt()
        usage_pause_continued = bool(cont_res.get("continued"))
        time.sleep(0.45)
        pre = client.status(include_tree=False, capture_screenshot=False)
        pre_state = str(pre.get("state") or "unknown")
        if _is_usage_pause_status(pre):
            return {
                "ok": False,
                "completed": False,
                "pausedUsagePrompt": True,
                "state": "paused_usage_prompt",
                "usageNotice": _extract_usage_notice(pre) or usage_notice,
                "continueResult": cont_res,
                "error": "Attempted continue_prompt, but Skydive is still showing the usage pause banner.",
            }

    # 4. Refuse overlapping duplicate submission unless caller explicitly opts into stopping prior run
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

    # 5. Dispatch concise text command via native UIA ValuePattern (NEVER opens voice/mic!)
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

    # 6. Wait within strict execution budget; handle usage-pause checkpoint & guaranteed auto-stop on timeout
    wait_res: Optional[Dict[str, Any]] = None
    auto_stopped = False
    stop_res: Optional[Dict[str, Any]] = None
    paused_usage = False
    interrupted = False

    try:
        wait_res = client.wait_idle(timeout_ms=int(timeout_sec * 1000), poll_ms=int(poll_ms))
        if _is_usage_pause_status(wait_res):
            if auto_continue_usage_pause:
                cont_res = client.continue_prompt()
                if cont_res.get("continued"):
                    usage_pause_continued = True
                    remaining_sec = max(5.0, timeout_sec - (time.monotonic() - started_at))
                    wait_res = client.wait_idle(timeout_ms=int(remaining_sec * 1000), poll_ms=int(poll_ms))
            if _is_usage_pause_status(wait_res):
                paused_usage = True

        if not paused_usage and wait_res.get("timedOut") and auto_stop_on_timeout:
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

    # 7. Final state & optional visual verification screenshot
    final_status = (
        client.status(include_tree=False, capture_screenshot=True)
        if capture_after
        else (stop_res or wait_res or send_res)
    )
    if _is_usage_pause_status(final_status):
        paused_usage = True

    usage_notice = (
        _extract_usage_notice(final_status)
        or _extract_usage_notice(wait_res)
        or _extract_usage_notice(pre)
    )

    timed_out = bool(not paused_usage and wait_res and wait_res.get("timedOut"))
    total_ms = int(round((time.monotonic() - started_at) * 1000))
    resolved_state = (
        "paused_usage_prompt"
        if paused_usage
        else (final_status.get("state") if isinstance(final_status, dict) else "unknown")
    )

    result: Dict[str, Any] = {
        "ok": (not timed_out) and (not paused_usage),
        "completed": (not timed_out) and (not paused_usage) and (not interrupted),
        "timedOut": timed_out,
        "pausedUsagePrompt": paused_usage,
        "usagePauseContinued": usage_pause_continued,
        "autoStopped": auto_stopped,
        "leakedVoiceStopped": leaked_voice_stopped,
        "stoppedPriorTask": stopped_prior_task,
        "quotaMode": "agent_text_bounded_zero_voice",
        "elapsedMs": total_ms,
        "inputMethod": send_res.get("inputMethod"),
        "submitMethod": send_res.get("submitMethod"),
        "finalState": resolved_state,
        "workingTitle": final_status.get("workingTitle", "") if isinstance(final_status, dict) else "",
        "usageNotice": usage_notice,
        "screenshotPath": final_status.get("screenshotPath") if isinstance(final_status, dict) else None,
        "timeline": wait_res.get("timeline", []) if isinstance(wait_res, dict) else [],
    }
    if paused_usage:
        result["error"] = (
            "Skydive paused on its weekly-limit usage checkpoint ('Continue' button). "
            "Click Continue once or re-run with auto_continue_usage_pause=True."
        )
    return result
