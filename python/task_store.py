"""Read-only SQLite task-store inspector and structured reply extractor for OpenAI Skydive.

Discovers the official local Skydive task database (`primary.sqlite3` under
`%USERPROFILE%\\.codex\\skydive\\tasks\\...` on Windows or
`~/Library/Application Support/com.openai.sky.dive/Tasks/...` on macOS) and opens it
strictly read-only (`?mode=ro` + `PRAGMA query_only = ON`).

Privacy & safety invariants:
  - NEVER writes to or modifies OpenAI's SQLite database.
  - NEVER reads, exports, or decrypts `ciphertext`, `history_blobs`, `rtc_reservation`,
    or any account credentials/tokens.
  - Only inspects plaintext `tasks` records (`id`, `submission_id`, `request`, `title`,
    `state`, `reason`, `source`, timestamps) and non-sensitive `history_items` counts
    (`kind`, `task_ids`).

Task-title reply protocol (inspired by MIT-licensed PallavAg/skydive-mac-cli &
Wangnov/skydive-cli):
  When `return_reply=True`, the caller appends a short random end-marker (e.g.
  `[SKY-A1B2C3]`) asking Skydive to write its concise answer into the task title.
  After execution finishes, this module matches the newly created task (`id > high_water_id`
  + exact request match + `state == "done"`), verifies the marker fail-closed, and returns
  the extracted `replyText`.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def generate_reply_marker() -> str:
    return f"SKY-{secrets.token_hex(3).upper()}"


def build_title_reply_prompt(task_text: str, marker: Optional[str] = None) -> Tuple[str, str]:
    """Appends a concise single-line title-reply marker instruction to a task prompt."""
    clean = " ".join((task_text or "").strip().splitlines()).strip()
    tok = marker or generate_reply_marker()
    if _has_cjk(clean):
        suffix = f" 完成后请将任务标题设为最终简明结果并以 [{tok}] 结尾。"
    else:
        suffix = f" When finished, set the task title to the exact concise result ending with [{tok}]."
    return f"{clean}{suffix}", tok


def extract_reply_from_title(title: str, marker: str) -> Tuple[bool, Optional[str]]:
    """Fail-closed extraction of structured reply text from a Skydive task title."""
    raw = (title or "").strip()
    if not raw or not marker:
        return False, None

    # Accept `[SKY-XXXXXX]` or bare `SKY-XXXXXX` at/near the end of title
    escaped = re.escape(marker)
    m = re.search(rf"(?:\[\s*{escaped}\s*\]|{escaped})\s*[.。!！]*$", raw)
    if not m:
        return False, None

    answer = raw[: m.start()].strip()
    # Strip trailing separators like ':', '-', '|', '：', '—'
    answer = re.sub(r"[\s:：|\-—·]+$", "", answer).strip()
    return True, answer


def _default_task_store_roots() -> List[Path]:
    roots: List[Path] = []
    override = os.environ.get("SKYDIVE_TASK_STORE_PATH")
    if override:
        roots.append(Path(override))
    home = Path.home()
    roots.append(home / ".codex" / "skydive" / "tasks")
    roots.append(home / "Library" / "Application Support" / "com.openai.sky.dive" / "Tasks")
    return roots


def _open_ro(db_path: Path, timeout_sec: float = 2.0) -> sqlite3.Connection:
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout_sec)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    conn.execute(f"PRAGMA busy_timeout = {int(timeout_sec * 1000)};")
    return conn


def _read_writer_pid(db_path: Path) -> Optional[int]:
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _open_ro(db_path, timeout_sec=1.0)
        row = conn.execute("SELECT writer_pid FROM history_session WHERE singleton = 1").fetchone()
        if row and row["writer_pid"] is not None:
            return int(row["writer_pid"])
    except Exception:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return None


def find_skydive_task_db(db_path: Optional[Path | str] = None, skydive_pid: Optional[int] = None) -> Optional[Path]:
    """Finds the active official Skydive `primary.sqlite3` database."""
    if db_path is not None:
        p = Path(db_path)
        if p.is_file():
            return p
        if p.is_dir():
            candidates = list(p.rglob("primary.sqlite3"))
            if candidates:
                candidates.sort(key=lambda x: x.stat().st_mtime, reverse=True)
                return candidates[0]
        return None

    candidates: List[Path] = []
    for root in _default_task_store_roots():
        if root.is_file():
            candidates.append(root)
        elif root.is_dir():
            try:
                candidates.extend(root.rglob("primary.sqlite3"))
            except OSError:
                continue

    if not candidates:
        return None

    # Deduplicate resolved paths
    unique: Dict[str, Path] = {}
    for c in candidates:
        try:
            unique[str(c.resolve()).lower()] = c.resolve()
        except OSError:
            continue

    ordered = sorted(unique.values(), key=lambda p: p.stat().st_mtime, reverse=True)
    if skydive_pid and len(ordered) > 1:
        for cand in ordered:
            if _read_writer_pid(cand) == int(skydive_pid):
                return cand
    return ordered[0]


def _parse_task_row(row_id: int, raw_blob: bytes, step_counts: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    obj = json.loads(bytes(raw_blob).decode("utf-8"))
    created = obj.get("created")
    changed = obj.get("changed")
    duration_sec: Optional[float] = None
    if isinstance(created, (int, float)) and isinstance(changed, (int, float)) and changed >= created:
        duration_sec = round(float(changed - created), 3)

    return {
        "taskId": int(obj.get("id") or row_id),
        "submissionId": obj.get("submission_id"),
        "state": obj.get("state"),
        "reason": obj.get("reason"),
        "source": obj.get("source"),
        "title": obj.get("title") or "",
        "request": obj.get("request") or "",
        "hidden": bool(obj.get("hidden", False)),
        "originItemId": obj.get("origin_item_id"),
        "created": created,
        "activated": obj.get("activated"),
        "changed": changed,
        "deactivated": obj.get("deactivated"),
        "durationSec": duration_sec,
        "stepCounts": step_counts or {},
    }


def _collect_step_counts(conn: sqlite3.Connection, target_task_ids: Optional[set[int]] = None) -> Dict[int, Dict[str, int]]:
    """Counts non-sensitive `history_items.kind` entries per task without touching ciphertext."""
    counts: Dict[int, Dict[str, int]] = {}
    try:
        rows = conn.execute("SELECT kind, record FROM history_items").fetchall()
    except sqlite3.Error:
        return counts

    for row in rows:
        kind = str(row["kind"] or "unknown")
        try:
            rec = json.loads(bytes(row["record"]).decode("utf-8"))
        except Exception:
            continue
        tids = rec.get("task_ids")
        if not isinstance(tids, list):
            continue
        for tid in tids:
            if not isinstance(tid, int):
                continue
            if target_task_ids is not None and tid not in target_task_ids:
                continue
            bucket = counts.setdefault(tid, {})
            bucket[kind] = bucket.get(kind, 0) + 1
    return counts


def snapshot_high_water(
    db_path: Optional[Path | str] = None,
    skydive_pid: Optional[int] = None,
) -> Dict[str, Any]:
    """Reads the current high-water task ID and store revision strictly read-only."""
    resolved = find_skydive_task_db(db_path=db_path, skydive_pid=skydive_pid)
    if resolved is None:
        return {"available": False, "dbPath": None, "maxTaskId": 0, "nextTaskId": 1, "revision": 0}

    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _open_ro(resolved)
        max_row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM tasks").fetchone()
        max_id = int(max_row["max_id"]) if max_row else 0
        state_row = conn.execute("SELECT revision, next_task_id FROM state WHERE singleton = 1").fetchone()
        revision = int(state_row["revision"]) if state_row and state_row["revision"] is not None else 0
        next_task_id = int(state_row["next_task_id"]) if state_row and state_row["next_task_id"] is not None else (max_id + 1)
        writer_pid = _read_writer_pid(resolved)
        return {
            "available": True,
            "dbPath": str(resolved),
            "maxTaskId": max_id,
            "nextTaskId": next_task_id,
            "revision": revision,
            "writerPid": writer_pid,
        }
    except Exception as exc:
        return {
            "available": False,
            "dbPath": str(resolved),
            "maxTaskId": 0,
            "nextTaskId": 1,
            "error": str(exc),
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def list_recent_tasks(
    limit: int = 10,
    db_path: Optional[Path | str] = None,
    skydive_pid: Optional[int] = None,
) -> Dict[str, Any]:
    """Lists recent official Skydive tasks from `primary.sqlite3` (0 quota, 0 UIA, 0 UAC)."""
    resolved = find_skydive_task_db(db_path=db_path, skydive_pid=skydive_pid)
    if resolved is None:
        return {
            "ok": False,
            "available": False,
            "dbPath": None,
            "tasks": [],
            "error": "No local Skydive primary.sqlite3 task database found.",
        }

    limit = max(1, min(int(limit), 100))
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _open_ro(resolved)
        rows = conn.execute("SELECT id, record FROM tasks ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        task_ids = {int(r["id"]) for r in rows}
        counts = _collect_step_counts(conn, target_task_ids=task_ids)
        tasks = [_parse_task_row(int(r["id"]), r["record"], counts.get(int(r["id"]))) for r in rows]
        return {
            "ok": True,
            "available": True,
            "dbPath": str(resolved),
            "count": len(tasks),
            "tasks": tasks,
        }
    except Exception as exc:
        return {
            "ok": False,
            "available": False,
            "dbPath": str(resolved),
            "tasks": [],
            "error": str(exc),
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _normalize_request(text: str) -> str:
    return " ".join((text or "").strip().split())


def find_matched_task(
    min_task_id: int,
    expected_request: str,
    reply_marker: Optional[str] = None,
    db_path: Optional[Path | str] = None,
    skydive_pid: Optional[int] = None,
) -> Dict[str, Any]:
    """Searches read-only for the newly created task record matching `expected_request`."""
    resolved = find_skydive_task_db(db_path=db_path, skydive_pid=skydive_pid)
    if resolved is None:
        return {"available": False, "matched": False, "dbPath": None}

    norm_expected = _normalize_request(expected_request)
    conn: Optional[sqlite3.Connection] = None
    try:
        conn = _open_ro(resolved)
        rows = conn.execute(
            "SELECT id, record FROM tasks WHERE id > ? ORDER BY id DESC",
            (int(min_task_id),),
        ).fetchall()
        if not rows:
            return {"available": True, "matched": False, "dbPath": str(resolved)}

        parsed = [_parse_task_row(int(r["id"]), r["record"]) for r in rows]
        chosen: Optional[Dict[str, Any]] = None
        exact_match = False

        # First pass: exact normalized request match (prefer typed source)
        for item in parsed:
            if _normalize_request(item.get("request", "")) == norm_expected:
                chosen = item
                exact_match = True
                break

        # Second pass: marker substring match inside request if reply_marker was used
        if chosen is None and reply_marker:
            for item in parsed:
                if reply_marker in (item.get("request") or ""):
                    chosen = item
                    exact_match = True
                    break

        # Third pass: newest new typed task (> high water) reported with requestMatched=False
        if chosen is None:
            for item in parsed:
                if item.get("source") == "typed":
                    chosen = item
                    break
        if chosen is None:
            chosen = parsed[0]

        tid = int(chosen["taskId"])
        counts = _collect_step_counts(conn, target_task_ids={tid})
        chosen["stepCounts"] = counts.get(tid, {})

        out: Dict[str, Any] = {
            "available": True,
            "matched": True,
            "dbPath": str(resolved),
            "requestMatched": exact_match,
            "task": chosen,
        }

        title = str(chosen.get("title") or "").strip()
        if reply_marker:
            is_done = str(chosen.get("state") or "").lower() == "done"
            marker_ok, extracted = extract_reply_from_title(title, reply_marker)
            out["replyRequested"] = True
            out["replyMarker"] = reply_marker
            out["replyMatched"] = bool(is_done and exact_match and marker_ok)
            out["replyText"] = extracted if out["replyMatched"] else (title or None)
            out["replySource"] = "skydive_task_title" if out["replyMatched"] else None
        else:
            out["replyRequested"] = False
            out["replyMatched"] = False
            out["replyText"] = title or None
            out["replySource"] = "skydive_task_title" if title else None

        return out
    except Exception as exc:
        return {"available": False, "matched": False, "dbPath": str(resolved), "error": str(exc)}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def wait_for_matched_task(
    min_task_id: int,
    expected_request: str,
    reply_marker: Optional[str] = None,
    settle_sec: float = 2.5,
    poll_sec: float = 0.25,
    db_path: Optional[Path | str] = None,
    skydive_pid: Optional[int] = None,
) -> Dict[str, Any]:
    """Polls `primary.sqlite3` briefly after UIA returns idle so WAL/commit flushes settle."""
    deadline = time.monotonic() + max(0.0, float(settle_sec))
    last: Dict[str, Any] = {"available": False, "matched": False, "dbPath": None}
    while True:
        last = find_matched_task(
            min_task_id=min_task_id,
            expected_request=expected_request,
            reply_marker=reply_marker,
            db_path=db_path,
            skydive_pid=skydive_pid,
        )
        if not last.get("available"):
            return last
        task = last.get("task") if isinstance(last.get("task"), dict) else None
        is_done = bool(task and str(task.get("state") or "").lower() == "done")
        if last.get("matched") and is_done:
            if not reply_marker or last.get("replyMatched"):
                return last
        if time.monotonic() >= deadline:
            return last
        time.sleep(max(0.05, float(poll_sec)))
