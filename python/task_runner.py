"""Zero-waste Agent-to-Skydive task runner with hard quota-burn guardrails.

Enforces all anti-waste and anti-stall invariants automatically for autonomous agent control:
  1. Never touches Skydive's native Realtime microphone ("Speak to Skydive, Share your screen").
  2. Pre-flight check: if Skydive was accidentally left in `voice_listening`, immediately stops
     it to halt weekly-limit drain before proceeding.
  3. Automatic blue-'Continue' unblock for OpenAI's weekly-limit checkpoint banner
     (`Usage, Paused · XX% of weekly limit left` + `Continue` button):
     - Enabled by default (`auto_continue_usage_pause=True`) so automation never stalls on
       the 50% milestone checkpoint.
     - Strictly guarded: Bridge only clicks whitelisted Continue/Resume buttons (never
       Upgrade/Buy), enforces a remaining-quota safety floor (`min_weekly_limit_pct=5`), and
       caps automatic continues per run (`max_usage_continues=2`) to prevent infinite loops.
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
from task_store import build_title_reply_prompt, snapshot_high_water, wait_for_matched_task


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


def _extract_weekly_limit_pct(usage_notice: Optional[str]) -> Optional[int]:
    if not usage_notice:
        return None
    m = re.search(r"(\d{1,3})\s*%\s*(?:of\s+weekly\s+limit\s+left|left)", usage_notice, re.I)
    if not m:
        return None
    val = int(m.group(1))
    return val if 0 <= val <= 100 else None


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
        and str(controls["Action"].get("name") or "").strip().lower() in ("continue", "resume", "继续")
    )
    if has_continue_btn and not has_stop_btn:
        return True
    wt = str(status_obj.get("workingTitle") or "")
    if not has_stop_btn and re.search(r"usage,\s*paused|paused\s*·.*limit", wt, re.I):
        return True
    return False


def _is_connection_error_status(status_obj: Optional[Dict[str, Any]]) -> bool:
    """Detects Skydive's 'Couldn't connect to Skydive [Retry]' network disconnect toast."""
    if not isinstance(status_obj, dict):
        return False
    state = str(status_obj.get("state") or "").lower()
    if state == "connection_error":
        return True
    controls = status_obj.get("controls")
    if (
        isinstance(controls, dict)
        and isinstance(controls.get("Action"), dict)
        and str(controls["Action"].get("name") or "").strip().lower() in ("retry", "try again", "重试")
    ):
        return True
    wt = str(status_obj.get("workingTitle") or "")
    if re.search(r"couldn'?t\s+connect|could\s+not\s+connect|connection\s+lost|unable\s+to\s+connect|无法连接", wt, re.I):
        return True
    return False


def run_agent_task(
    client: SkydiveBridgeClient,
    text: str,
    timeout_sec: float = 60.0,
    poll_ms: int = 500,
    auto_stop_on_timeout: bool = True,
    stop_if_busy: bool = False,
    auto_continue_usage_pause: bool = True,
    min_weekly_limit_pct: int = 5,
    max_usage_continues: int = 2,
    max_connection_retries: int = 1,
    return_reply: bool = False,
    read_task_store: bool = True,
    task_store_path: Optional[str] = None,
    reopen_on_complete: bool = False,
    capture_after: bool = False,
) -> Dict[str, Any]:
    """Executes a single bounded text task on Skydive with strict anti-waste & anti-stall guardrails."""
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
    usage_pause_continue_count = 0
    connection_retry_count = 0
    quota_floor_reached = False
    last_continue_res: Optional[Dict[str, Any]] = None
    last_retry_res: Optional[Dict[str, Any]] = None

    # 2. Immediately halt any accidental quota-draining Realtime Listening session
    if pre_state == "voice_listening":
        client.stop(hide=False)
        leaked_voice_stopped = True
        time.sleep(0.35)
        pre = client.status(include_tree=False, capture_screenshot=False)
        pre_state = str(pre.get("state") or "unknown")

    # 3. Refuse overlapping duplicate submission if an active task is truly running
    #    (Note: a stale `paused_usage_prompt` still exposes `Rest` / Control computer, so we do NOT
    #     click Continue on an unrelated stale prompt before submitting our new task; instead we
    #     submit our new task directly and handle any mid-task Continue checkpoint on OUR task.)
    if pre_state == "running" and not _is_usage_pause_status(pre):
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

    # 4. Snapshot read-only SQLite task-store high-water mark & optionally tag prompt for title reply
    skydive_pid = pre.get("skydivePid") if isinstance(pre, dict) else None
    high_water = (
        snapshot_high_water(db_path=task_store_path, skydive_pid=skydive_pid)
        if read_task_store
        else {"available": False, "maxTaskId": 0}
    )
    if return_reply:
        dispatch_text, reply_marker = build_title_reply_prompt(clean_text)
    else:
        dispatch_text, reply_marker = clean_text, None

    # 5. Dispatch concise text command via native UIA ValuePattern (NEVER opens voice/mic!)
    send_res = client.send_text(
        text=dispatch_text,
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

    # 5. Wait within strict execution budget; auto-unblock blue 'Continue' usage checkpoints & auto-stop on timeout
    wait_res: Optional[Dict[str, Any]] = None
    auto_stopped = False
    stop_res: Optional[Dict[str, Any]] = None
    paused_usage = False
    connection_error = False
    interrupted = False
    merged_timeline = []

    try:
        while True:
            remaining_sec = timeout_sec - (time.monotonic() - started_at)
            if remaining_sec <= 0.5:
                wait_res = wait_res or {"ok": True, "state": "running", "timedOut": True, "timeline": []}
                wait_res["timedOut"] = True
                break

            wait_res = client.wait_idle(timeout_ms=int(remaining_sec * 1000), poll_ms=int(poll_ms))
            if isinstance(wait_res, dict) and isinstance(wait_res.get("timeline"), list):
                merged_timeline.extend(wait_res["timeline"])

            if _is_connection_error_status(wait_res):
                if connection_retry_count < max(0, int(max_connection_retries)):
                    last_retry_res = client.retry_prompt()
                    if last_retry_res.get("retried"):
                        connection_retry_count += 1
                        if _is_connection_error_status(last_retry_res):
                            connection_error = True
                            break
                        continue
                connection_error = True
                break

            if not _is_usage_pause_status(wait_res):
                break

            notice_now = _extract_usage_notice(wait_res)
            pct_now = _extract_weekly_limit_pct(notice_now)

            if not auto_continue_usage_pause:
                paused_usage = True
                break
            if pct_now is not None and pct_now < int(min_weekly_limit_pct):
                paused_usage = True
                quota_floor_reached = True
                break
            if usage_pause_continue_count >= max(0, int(max_usage_continues)):
                paused_usage = True
                break

            last_continue_res = client.continue_prompt()
            if not last_continue_res.get("continued"):
                paused_usage = True
                break

            usage_pause_continue_count += 1
            # Loop back to wait for resumed task completion within remaining budget

        if connection_error and auto_stop_on_timeout:
            stop_res = client.stop(hide=False)
            auto_stopped = True
        elif not paused_usage and isinstance(wait_res, dict) and wait_res.get("timedOut") and auto_stop_on_timeout:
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

    # 6. Final state, optional visual verification screenshot & read-only SQLite task receipt
    final_status = (
        client.status(include_tree=False, capture_screenshot=True)
        if capture_after
        else (stop_res or wait_res or send_res)
    )
    if _is_usage_pause_status(final_status):
        paused_usage = True

    store_receipt: Dict[str, Any] = {"available": False, "matched": False}
    if read_task_store and high_water.get("available"):
        settle = 2.5 if (not paused_usage and not connection_error) else 0.4
        store_receipt = wait_for_matched_task(
            min_task_id=int(high_water.get("maxTaskId", 0)),
            expected_request=dispatch_text,
            reply_marker=reply_marker,
            settle_sec=settle,
            db_path=task_store_path,
            skydive_pid=skydive_pid,
        )
    matched_task = store_receipt.get("task") if isinstance(store_receipt.get("task"), dict) else None

    usage_notice = (
        _extract_usage_notice(final_status)
        or _extract_usage_notice(wait_res)
        or _extract_usage_notice(pre)
    )
    weekly_limit_pct = _extract_weekly_limit_pct(usage_notice)

    timed_out = bool(not paused_usage and not connection_error and isinstance(wait_res, dict) and wait_res.get("timedOut"))
    total_ms = int(round((time.monotonic() - started_at) * 1000))
    resolved_state = (
        "connection_error"
        if connection_error and not auto_stopped
        else (
            "paused_usage_prompt"
            if paused_usage
            else (final_status.get("state") if isinstance(final_status, dict) else "unknown")
        )
    )

    result: Dict[str, Any] = {
        "ok": (not timed_out) and (not paused_usage) and (not connection_error),
        "completed": (not timed_out) and (not paused_usage) and (not connection_error) and (not interrupted),
        "timedOut": timed_out,
        "connectionError": connection_error,
        "connectionRetryCount": connection_retry_count,
        "pausedUsagePrompt": paused_usage,
        "usagePauseContinued": usage_pause_continue_count > 0,
        "usagePauseContinueCount": usage_pause_continue_count,
        "quotaFloorReached": quota_floor_reached,
        "weeklyLimitLeftPct": weekly_limit_pct,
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
        "taskStoreAvailable": bool(high_water.get("available")),
        "taskId": matched_task.get("taskId") if matched_task else None,
        "submissionId": matched_task.get("submissionId") if matched_task else None,
        "taskState": matched_task.get("state") if matched_task else None,
        "taskTitle": matched_task.get("title") if matched_task else None,
        "taskReason": matched_task.get("reason") if matched_task else None,
        "requestMatched": bool(store_receipt.get("requestMatched", False)) if matched_task else False,
        "stepCounts": matched_task.get("stepCounts") if matched_task else None,
        "replyRequested": bool(return_reply),
        "replyMarker": reply_marker,
        "replyMatched": bool(store_receipt.get("replyMatched", False)),
        "replyText": store_receipt.get("replyText"),
        "replySource": store_receipt.get("replySource"),
        "timeline": merged_timeline,
    }
    if last_continue_res is not None:
        result["continueResult"] = {
            "continued": last_continue_res.get("continued"),
            "actionName": last_continue_res.get("actionName"),
            "method": last_continue_res.get("method"),
            "stateAfter": last_continue_res.get("state"),
        }
    if last_retry_res is not None:
        result["retryResult"] = {
            "retried": last_retry_res.get("retried"),
            "actionName": last_retry_res.get("actionName"),
            "method": last_retry_res.get("method"),
            "stateAfter": last_retry_res.get("state"),
        }
    if connection_error:
        result["error"] = (
            "Skydive reported 'Couldn't connect to Skydive' (network/proxy disconnect). "
            "On Windows, Skydive.exe is an MSIX/UWP app: ensure TUN mode is enabled or add UWP loopback "
            "exemption for OpenAI.Codex (e.g. CheckNetIsolation LoopbackExempt -a -n=OpenAI.Codex_2p2nqsd0c76g0)."
        )
    elif paused_usage:
        if quota_floor_reached:
            result["error"] = (
                f"Skydive paused on weekly-limit checkpoint ({weekly_limit_pct}% left < safety floor "
                f"{min_weekly_limit_pct}%). Refusing automatic Continue."
            )
        elif last_continue_res is not None and not last_continue_res.get("continued"):
            result["error"] = (
                "Skydive paused on a usage prompt, and automatic continue_prompt did not advance it "
                f"(method={last_continue_res.get('method')}, error={last_continue_res.get('error')}). "
                "If running an older SkydiveBridge.exe, restart it via scripts\\start-bridge-uac.ps1."
            )
        else:
            result["error"] = (
                "Skydive paused on its weekly-limit usage checkpoint ('Continue' button). "
                "Click Continue once or allow auto_continue_usage_pause=True."
            )
    return result
