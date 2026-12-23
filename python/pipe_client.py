"""Windows Named Pipe RPC client for AIRI SkydiveBridge."""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, Optional

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
ERROR_PIPE_BUSY = 231


BRIDGE_ROOT = Path(__file__).resolve().parent.parent
START_SCRIPT_PATH = str(BRIDGE_ROOT / "scripts" / "start-bridge-uac.ps1")
INSTALL_UIACCESS_SCRIPT_PATH = str(BRIDGE_ROOT / "scripts" / "install-uiaccess.ps1")


class BridgeNotRunningError(RuntimeError):
    """Raised when the elevated/UIAccess SkydiveBridge daemon is not running."""


def get_state_dir() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "AIRI" / "skydive-bridge"


def get_session_file() -> Path:
    return get_state_dir() / "session.json"


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return False
    try:
        code = wintypes.DWORD(0)
        if kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return code.value == STILL_ACTIVE
        return False
    finally:
        kernel32.CloseHandle(h)


def load_session() -> Optional[Dict[str, Any]]:
    sf = get_session_file()
    if not sf.exists():
        return None
    try:
        data = json.loads(sf.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    pid = int(data.get("pid") or 0)
    if not _is_pid_running(pid):
        return None
    return data


def _find_skydive_pid_readonly() -> int:
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-Process -Name Skydive -ErrorAction SilentlyContinue | Select-Object -First 1).Id",
            ],
            stderr=subprocess.DEVNULL,
            timeout=4,
        ).decode("utf-8", errors="ignore").strip()
        return int(out) if out.isdigit() else 0
    except Exception:
        return 0


def capture_skydive_pill_readonly() -> Optional[str]:
    """Captures the top-center Skydive pill region without requiring elevation."""
    try:
        from PIL import ImageGrab

        cap_dir = get_state_dir() / "captures"
        cap_dir.mkdir(parents=True, exist_ok=True)
        out_path = cap_dir / "skydive_readonly_latest.png"
        # Grab top-center band covering typical 1920/2560/3840 desktop top pill positions
        full = ImageGrab.grab()
        w, h = full.size
        cx = w // 2
        left = max(0, cx - 260)
        right = min(w, cx + 260)
        bottom = min(h, 160)
        crop = full.crop((left, 0, right, bottom))
        crop.save(out_path)
        return str(out_path)
    except Exception:
        return None


class SkydiveBridgeClient:
    """Client for the strictly whitelisted SkydiveBridge Named Pipe daemon."""

    def __init__(self, timeout_ms: int = 8000) -> None:
        self.timeout_ms = timeout_ms

    def _call_raw(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        session = load_session()
        if not session:
            raise BridgeNotRunningError(
                f"SkydiveBridge daemon is not running. Start it with user UAC approval via: {START_SCRIPT_PATH}"
            )

        pipe_path = str(session["pipePath"])
        req_obj = dict(payload)
        req_obj["token"] = session["token"]
        raw_req = (json.dumps(req_obj, ensure_ascii=False) + "\n").encode("utf-8")

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.LPVOID,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.HANDLE,
        ]
        kernel32.WaitNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
        kernel32.WaitNamedPipeW.restype = wintypes.BOOL

        handle = INVALID_HANDLE_VALUE
        for _ in range(3):
            handle = kernel32.CreateFileW(
                pipe_path,
                GENERIC_READ | GENERIC_WRITE,
                0,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle != INVALID_HANDLE_VALUE:
                break
            err = ctypes.get_last_error() or kernel32.GetLastError()
            if err == ERROR_PIPE_BUSY:
                kernel32.WaitNamedPipeW(pipe_path, self.timeout_ms)
                continue
            raise BridgeNotRunningError(
                f"Failed connecting to SkydiveBridge pipe {pipe_path} (Win32 error {err}). "
                r"Ensure Bridge is started via scripts\start-bridge-uac.ps1."
            )

        if handle == INVALID_HANDLE_VALUE:
            raise BridgeNotRunningError(f"Timed out connecting to SkydiveBridge pipe {pipe_path}.")

        try:
            written = wintypes.DWORD(0)
            ok = kernel32.WriteFile(
                handle,
                raw_req,
                len(raw_req),
                ctypes.byref(written),
                None,
            )
            if not ok:
                raise RuntimeError(f"WriteFile to SkydiveBridge failed (err={kernel32.GetLastError()})")

            chunks = []
            buf = ctypes.create_string_buffer(65536)
            read_bytes = wintypes.DWORD(0)
            while True:
                ok = kernel32.ReadFile(handle, buf, len(buf), ctypes.byref(read_bytes), None)
                if read_bytes.value > 0:
                    data = buf.raw[: read_bytes.value]
                    chunks.append(data)
                    if b"\n" in data:
                        break
                if not ok:
                    break
            raw_resp = b"".join(chunks).decode("utf-8", errors="replace").strip()
            if not raw_resp:
                raise RuntimeError("Empty response from SkydiveBridge.")
            return json.loads(raw_resp.splitlines()[0])
        finally:
            kernel32.CloseHandle(handle)

    def ping(self) -> Dict[str, Any]:
        return self._call_raw({"command": "ping"})

    def status(self, include_tree: bool = False, capture_screenshot: bool = False) -> Dict[str, Any]:
        try:
            res = self._call_raw(
                {
                    "command": "status",
                    "includeTree": bool(include_tree),
                    "captureScreenshot": bool(capture_screenshot),
                }
            )
            res["bridgeRunning"] = True
            return res
        except BridgeNotRunningError as exc:
            fallback: Dict[str, Any] = {
                "ok": False,
                "bridgeRunning": False,
                "skydivePid": _find_skydive_pid_readonly(),
                "error": str(exc),
                "startScript": START_SCRIPT_PATH,
                "installUiAccessScript": INSTALL_UIACCESS_SCRIPT_PATH,
            }
            if capture_screenshot:
                shot = capture_skydive_pill_readonly()
                if shot:
                    fallback["screenshotPath"] = shot
            return fallback

    def open(self) -> Dict[str, Any]:
        return self._call_raw({"command": "open"})

    def send_text(
        self,
        text: str,
        submit: bool = True,
        reopen_on_complete: bool = False,
        clear_existing: bool = True,
    ) -> Dict[str, Any]:
        return self._call_raw(
            {
                "command": "send_text",
                "text": text,
                "submit": bool(submit),
                "reopenOnComplete": bool(reopen_on_complete),
                "clearExisting": bool(clear_existing),
            }
        )

    def voice_control(self, action: str = "toggle") -> Dict[str, Any]:
        return self._call_raw({"command": "voice_control", "action": action})

    def stop(self, hide: bool = False) -> Dict[str, Any]:
        return self._call_raw({"command": "stop", "hide": bool(hide)})

    def continue_prompt(self) -> Dict[str, Any]:
        return self._call_raw({"command": "continue_prompt"})

    def retry_prompt(self) -> Dict[str, Any]:
        return self._call_raw({"command": "retry_prompt"})

    def wait_idle(self, timeout_ms: int = 120000, poll_ms: int = 500) -> Dict[str, Any]:
        return self._call_raw({"command": "wait_idle", "timeoutMs": int(timeout_ms), "pollMs": int(poll_ms)})

    def shutdown(self) -> Dict[str, Any]:
        return self._call_raw({"command": "shutdown"})
