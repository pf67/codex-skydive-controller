"""Unit & MCP protocol tests for Codex Skydive Controller (including 0-quota local STT & quota guardrails)."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

import local_stt  # noqa: E402
import task_runner  # noqa: E402
import task_store  # noqa: E402
import voice_audio  # noqa: E402


class TestVoiceAudioAndQuotaGuards(unittest.TestCase):
    def test_default_voice_selection(self) -> None:
        self.assertEqual(voice_audio.detect_default_tts_voice("帮我打开记事本"), "Microsoft Huihui Desktop")
        self.assertEqual(voice_audio.detect_default_tts_voice("Open Calculator please"), "Microsoft Zira Desktop")
        self.assertEqual(voice_audio.detect_default_tts_voice("帮我打开记事本", engine="edge_tts"), "zh-CN-XiaoxiaoNeural")
        self.assertEqual(voice_audio.detect_default_tts_voice("Open Calculator please", engine="edge_tts"), "en-US-JennyNeural")

    def test_classify_audio_detects_vbcable_and_rejects_todesk_as_loopback(self) -> None:
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]
        devs_no_cable = [
            {"name": "扬声器 (Realtek(R) Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000},
            {"name": "扬声器 (ToDesk Virtual Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100},
            {"name": "麦克风 (ToDesk Virtual Audio)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 44100},
        ]
        res1 = voice_audio.classify_audio_devices(devs_no_cable, hostapis)
        self.assertFalse(res1["virtualCableReady"])
        self.assertIsNone(res1["preferredVirtualOutput"])
        self.assertIn("扬声器 (ToDesk Virtual Audio)", res1["nonLoopbackVirtualDevices"])

        devs_with_cable = devs_no_cable + [
            {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000},
            {"name": "CABLE Output (VB-Audio Virtual Cable)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 48000},
        ]
        res2 = voice_audio.classify_audio_devices(devs_with_cable, hostapis)
        self.assertTrue(res2["virtualCableReady"])
        self.assertEqual(res2["preferredVirtualOutput"]["index"], 3)
        self.assertEqual(res2["preferredVirtualInput"]["index"], 4)

    def test_speak_blocked_by_quota_guard_by_default(self) -> None:
        fake_client = MagicMock()
        res = voice_audio.speak_to_skydive(client=fake_client, text="打开记事本")
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("quotaGuardBlocked"))
        fake_client.voice_control.assert_not_called()

    def test_speak_auto_refuses_speaker_blast_when_no_loopback(self) -> None:
        fake_client = MagicMock()
        inv = {
            "virtualCableReady": False,
            "preferredVirtualOutput": None,
            "outputs": [{"index": 18, "hostapi": "Windows WASAPI", "name": "扬声器 (Realtek(R) Audio)"}],
            "nonLoopbackVirtualDevices": ["扬声器 (ToDesk Virtual Audio)"],
        }
        res = voice_audio.speak_to_skydive(
            client=fake_client,
            text="你好",
            audio_mode="auto",
            allow_realtime_quota=True,
            audio_inventory=inv,
        )
        self.assertFalse(res["ok"])
        self.assertIn("Refusing to blast speakers", res["error"])
        fake_client.voice_control.assert_not_called()

    def test_speak_virtual_cable_auto_stops_mic_in_finally(self) -> None:
        events = []
        fake_client = MagicMock()
        fake_client.voice_control.side_effect = lambda action: (
            events.append(f"voice:{action}"),
            {"ok": True, "state": "voice_listening" if action == "start" else "idle"},
        )[1]
        fake_client.wait_idle.side_effect = lambda timeout_ms: (
            events.append(f"wait:{timeout_ms}"),
            {"ok": True, "state": "idle", "timedOut": False},
        )[1]

        inv = {
            "virtualCableReady": True,
            "preferredVirtualOutput": {"index": 30, "hostapi": "Windows WASAPI", "name": "CABLE Input (VB-Audio Virtual Cable)"},
            "outputs": [{"index": 30, "hostapi": "Windows WASAPI", "name": "CABLE Input (VB-Audio Virtual Cable)"}],
        }

        def fake_synth(text, voice, rate, engine="auto"):
            events.append(f"synth:{voice}")
            return Path("fake.wav"), 1.25, "sapi"

        def fake_play(wav_path, dev_idx):
            events.append(f"play:{dev_idx}")
            return {"played": True, "deviceIndex": dev_idx, "deviceName": "CABLE Input", "durationSec": 2.1}

        res = voice_audio.speak_to_skydive(
            client=fake_client,
            text="打开记事本",
            audio_mode="auto",
            allow_realtime_quota=True,
            wait_sec=10,
            audio_inventory=inv,
            synth_fn=fake_synth,
            play_fn=fake_play,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["resolvedAudioMode"], "virtual_cable")
        self.assertEqual(res["ttsEngine"], "sapi")
        # Default stop_mic_after=True must auto-close Skydive mic after playback
        self.assertEqual(events, ["synth:Microsoft Huihui Desktop", "voice:start", "play:30", "voice:stop", "wait:10000"])

    def test_listen_and_send_zero_quota_pipeline(self) -> None:
        fake_client = MagicMock()
        fake_client.send_text.return_value = {"ok": True, "state": "running", "submitted": True}
        fake_client.wait_idle.return_value = {"ok": True, "state": "idle", "timedOut": False}

        res = local_stt.listen_and_send_to_skydive(
            client=fake_client,
            language="zh-CN",
            submit=True,
            wait_sec=15,
            record_fn=lambda **kw: {"ok": True, "speechDetected": True, "wavPath": "fake_mic.wav", "durationSec": 1.8},
            transcribe_fn=lambda wav, **kw: {"ok": True, "engine": "faster_whisper", "text": "打开谷歌浏览器"},
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["quotaMode"], "zero_quota_local_stt_to_text")
        self.assertEqual(res["transcript"], "打开谷歌浏览器")
        # Must NEVER touch Skydive's quota-burning native voice_control!
        fake_client.voice_control.assert_not_called()
        fake_client.send_text.assert_called_once_with(
            text="打开谷歌浏览器",
            submit=True,
            reopen_on_complete=False,
            clear_existing=True,
        )
        fake_client.wait_idle.assert_called_once_with(timeout_ms=15000)


class TestAgentTaskRunner(unittest.TestCase):
    def test_run_task_auto_stops_on_timeout(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.return_value = {"ok": True, "state": "running", "timedOut": True, "timeline": [{"elapsedMs": 500, "state": "running", "workingTitle": "Working"}]}
        fake.stop.return_value = {"ok": True, "state": "idle", "stopped": True}

        res = task_runner.run_agent_task(fake, text="打开记事本", timeout_sec=12, read_task_store=False)
        self.assertFalse(res["ok"])
        self.assertTrue(res["timedOut"])
        self.assertTrue(res["autoStopped"])
        self.assertEqual(res["finalState"], "idle")
        fake.stop.assert_called_once_with(hide=False)
        fake.voice_control.assert_not_called()

    def test_run_task_refuses_when_already_running(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "running", "workingTitle": "Working"}

        res = task_runner.run_agent_task(fake, text="新任务", timeout_sec=30, stop_if_busy=False)
        self.assertFalse(res["ok"])
        self.assertTrue(res.get("busy"))
        fake.send_text.assert_not_called()

    def test_run_task_kills_leaked_voice_listening_before_running(self) -> None:
        fake = MagicMock()
        fake.status.side_effect = [
            {"ok": True, "bridgeRunning": True, "state": "voice_listening", "workingTitle": "Listening"},
            {"ok": True, "bridgeRunning": True, "state": "idle", "workingTitle": ""},
        ]
        fake.stop.return_value = {"ok": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.return_value = {"ok": True, "state": "idle", "timedOut": False, "timeline": [{"elapsedMs": 3000, "state": "idle", "workingTitle": ""}]}

        res = task_runner.run_agent_task(fake, text="打开计算器，完成后立即停止", timeout_sec=30, read_task_store=False)
        self.assertTrue(res["ok"])
        self.assertTrue(res["completed"])
        self.assertTrue(res["leakedVoiceStopped"])
        self.assertFalse(res["autoStopped"])
        fake.stop.assert_called_once_with(hide=False)
        fake.send_text.assert_called_once()

    def test_run_task_auto_continues_usage_pause_by_default(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.side_effect = [
            {
                "ok": True,
                "state": "paused_usage_prompt",
                "timedOut": False,
                "workingTitle": "Usage, Paused · 48% of weekly limit left, Resets Sat 10:29 PM",
                "controls": {"Action": {"name": "Continue"}},
                "timeline": [{"elapsedMs": 2200, "state": "paused_usage_prompt", "workingTitle": "Usage, Paused · 48% of weekly limit left"}],
            },
            {
                "ok": True,
                "state": "idle",
                "timedOut": False,
                "workingTitle": "",
                "timeline": [{"elapsedMs": 5200, "state": "idle", "workingTitle": ""}],
            },
        ]
        fake.continue_prompt.return_value = {"ok": True, "continued": True, "actionName": "Continue", "method": "uia_invoke", "state": "running"}

        res = task_runner.run_agent_task(fake, text="打开记事本", timeout_sec=30, read_task_store=False)
        self.assertTrue(res["ok"])
        self.assertTrue(res["completed"])
        self.assertTrue(res["usagePauseContinued"])
        self.assertEqual(res["usagePauseContinueCount"], 1)
        self.assertFalse(res["pausedUsagePrompt"])
        fake.continue_prompt.assert_called_once()

    def test_run_task_respects_no_auto_continue_opt_out(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.return_value = {
            "ok": True,
            "state": "paused_usage_prompt",
            "timedOut": False,
            "workingTitle": "Usage, Paused · 48% of weekly limit left, Resets Sat 10:29 PM",
            "controls": {"Action": {"name": "Continue"}},
        }

        res = task_runner.run_agent_task(fake, text="打开记事本", timeout_sec=30, auto_continue_usage_pause=False, read_task_store=False)
        self.assertFalse(res["ok"])
        self.assertTrue(res["pausedUsagePrompt"])
        self.assertFalse(res["timedOut"])
        self.assertFalse(res["autoStopped"])
        self.assertEqual(res["weeklyLimitLeftPct"], 48)
        fake.continue_prompt.assert_not_called()
        fake.stop.assert_not_called()

    def test_run_task_respects_weekly_limit_safety_floor(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.return_value = {
            "ok": True,
            "state": "paused_usage_prompt",
            "timedOut": False,
            "workingTitle": "Usage, Paused · 3% of weekly limit left, Resets Sat 10:29 PM",
            "controls": {"Action": {"name": "Continue"}},
        }

        res = task_runner.run_agent_task(fake, text="打开记事本", timeout_sec=30, min_weekly_limit_pct=5, read_task_store=False)
        self.assertFalse(res["ok"])
        self.assertTrue(res["pausedUsagePrompt"])
        self.assertTrue(res["quotaFloorReached"])
        self.assertEqual(res["weeklyLimitLeftPct"], 3)
        fake.continue_prompt.assert_not_called()

    def test_run_task_retries_once_and_recovers_on_connection_error(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.side_effect = [
            {
                "ok": True,
                "state": "connection_error",
                "timedOut": False,
                "workingTitle": "Couldn't connect to Skydive",
                "controls": {"Action": {"name": "Retry"}},
            },
            {
                "ok": True,
                "state": "idle",
                "timedOut": False,
                "workingTitle": "",
            },
        ]
        fake.retry_prompt.return_value = {"ok": True, "retried": True, "actionName": "Retry", "method": "uia_invoke", "state": "running"}

        res = task_runner.run_agent_task(fake, text="测试", timeout_sec=30, read_task_store=False)
        self.assertTrue(res["ok"])
        self.assertFalse(res["connectionError"])
        self.assertEqual(res["connectionRetryCount"], 1)
        fake.retry_prompt.assert_called_once()
        fake.stop.assert_not_called()

    def test_run_task_fails_fast_and_stops_on_persistent_connection_error(self) -> None:
        fake = MagicMock()
        fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle"}
        fake.send_text.return_value = {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}
        fake.wait_idle.return_value = {
            "ok": True,
            "state": "connection_error",
            "timedOut": False,
            "workingTitle": "Couldn't connect to Skydive",
            "controls": {"Action": {"name": "Retry"}},
        }
        fake.retry_prompt.return_value = {
            "ok": True,
            "retried": True,
            "actionName": "Retry",
            "method": "uia_invoke",
            "state": "connection_error",
            "workingTitle": "Couldn't connect to Skydive",
        }
        fake.stop.return_value = {"ok": True, "state": "idle", "stopped": True}

        res = task_runner.run_agent_task(fake, text="测试", timeout_sec=60, read_task_store=False)
        self.assertFalse(res["ok"])
        self.assertTrue(res["connectionError"])
        self.assertFalse(res["timedOut"])
        self.assertTrue(res["autoStopped"])
        self.assertIn("UWP loopback", res["error"])
        fake.retry_prompt.assert_called_once()
        fake.stop.assert_called_once_with(hide=False)


def _create_synthetic_skydive_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE state (
          singleton INTEGER PRIMARY KEY CHECK(singleton=1),
          revision INTEGER NOT NULL,
          next_task_id INTEGER NOT NULL
        );
        CREATE TABLE tasks (
          id INTEGER PRIMARY KEY CHECK(id>0),
          record BLOB NOT NULL,
          wire_bytes INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE history_items (
          id TEXT PRIMARY KEY NOT NULL,
          kind TEXT NOT NULL,
          created REAL NOT NULL,
          expires_at REAL NOT NULL,
          revision INTEGER NOT NULL,
          record BLOB NOT NULL
        );
        CREATE TABLE history_session (
          singleton INTEGER PRIMARY KEY CHECK(singleton=1),
          writer_pid INTEGER
        );
        INSERT INTO state (singleton, revision, next_task_id) VALUES (1, 10, 2);
        INSERT INTO history_session (singleton, writer_pid) VALUES (1, 4242);
        """
    )
    old_task = json.dumps(
        {
            "id": 1,
            "submission_id": "OLD-SUB-1",
            "request": "Old task",
            "title": "Old title",
            "state": "done",
            "source": "typed",
            "created": 1000.0,
            "changed": 1004.5,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    conn.execute("INSERT INTO tasks (id, record, wire_bytes) VALUES (1, ?, ?)", (old_task, len(old_task)))
    conn.commit()
    conn.close()


class TestTaskStoreAndReplyReadback(unittest.TestCase):
    def test_extract_reply_from_title_fail_closed(self) -> None:
        ok, val = task_store.extract_reply_from_title("448 [SKY-A1B2C3]", "SKY-A1B2C3")
        self.assertTrue(ok)
        self.assertEqual(val, "448")

        ok2, val2 = task_store.extract_reply_from_title("下载完成：共 8 个文件 [SKY-A1B2C3]。", "SKY-A1B2C3")
        self.assertTrue(ok2)
        self.assertEqual(val2, "下载完成：共 8 个文件")

        # Wrong / missing marker must fail closed
        ok3, val3 = task_store.extract_reply_from_title("448 [SKY-FFFFFF]", "SKY-A1B2C3")
        self.assertFalse(ok3)
        self.assertIsNone(val3)

    def test_run_task_return_reply_reads_verified_sqlite_title(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "primary.sqlite3"
            _create_synthetic_skydive_db(db)

            fake = MagicMock()
            fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle", "skydivePid": 4242}

            def fake_send_text(text: str, **kw: object) -> dict:
                # Extract marker appended by run_agent_task and write simulated completed task row
                marker_idx = text.rfind("SKY-")
                marker = text[marker_idx : marker_idx + 10]
                rec = json.dumps(
                    {
                        "id": 2,
                        "submission_id": "SUB-2",
                        "request": text,
                        "title": f"448 [{marker}]",
                        "state": "done",
                        "source": "typed",
                        "created": 2000.0,
                        "changed": 2006.2,
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                h1 = json.dumps({"id": "s1/i1", "kind": "reasoning", "task_ids": [2], "ciphertext": "OPAQUE"}).encode("utf-8")
                h2 = json.dumps({"id": "s1/i2", "kind": "command", "task_ids": [2], "ciphertext": "OPAQUE"}).encode("utf-8")
                conn = sqlite3.connect(str(db))
                conn.execute("INSERT INTO tasks (id, record, wire_bytes) VALUES (2, ?, ?)", (rec, len(rec)))
                conn.execute("INSERT INTO history_items VALUES ('s1/i1', 'reasoning', 2001.0, 9999.0, 1, ?)", (h1,))
                conn.execute("INSERT INTO history_items VALUES ('s1/i2', 'command', 2002.0, 9999.0, 1, ?)", (h2,))
                conn.commit()
                conn.close()
                return {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}

            fake.send_text.side_effect = fake_send_text
            fake.wait_idle.return_value = {"ok": True, "state": "idle", "timedOut": False, "timeline": []}

            res = task_runner.run_agent_task(
                fake,
                text="Calculate 311 + 137",
                timeout_sec=30,
                return_reply=True,
                task_store_path=str(db),
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["taskStoreAvailable"])
            self.assertEqual(res["taskId"], 2)
            self.assertEqual(res["submissionId"], "SUB-2")
            self.assertEqual(res["taskState"], "done")
            self.assertTrue(res["requestMatched"])
            self.assertTrue(res["replyRequested"])
            self.assertTrue(res["replyMatched"])
            self.assertEqual(res["replyText"], "448")
            self.assertEqual(res["replySource"], "skydive_task_title")
            self.assertEqual(res["stepCounts"], {"reasoning": 1, "command": 1})

    def test_run_task_return_reply_fails_closed_when_marker_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "primary.sqlite3"
            _create_synthetic_skydive_db(db)

            fake = MagicMock()
            fake.status.return_value = {"ok": True, "bridgeRunning": True, "state": "idle", "skydivePid": 4242}

            def fake_send_text(text: str, **kw: object) -> dict:
                rec = json.dumps(
                    {
                        "id": 2,
                        "submission_id": "SUB-3",
                        "request": text,
                        "title": "Some generic title without marker",
                        "state": "done",
                        "source": "typed",
                        "created": 3000.0,
                        "changed": 3003.0,
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                conn = sqlite3.connect(str(db))
                conn.execute("INSERT INTO tasks (id, record, wire_bytes) VALUES (2, ?, ?)", (rec, len(rec)))
                conn.commit()
                conn.close()
                return {"ok": True, "state": "running", "inputMethod": "uia_value_pattern", "submitMethod": "enter"}

            fake.send_text.side_effect = fake_send_text
            fake.wait_idle.return_value = {"ok": True, "state": "idle", "timedOut": False, "timeline": []}

            res = task_runner.run_agent_task(
                fake,
                text="Return value",
                timeout_sec=30,
                return_reply=True,
                task_store_path=str(db),
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["taskId"], 2)
            self.assertTrue(res["requestMatched"])
            self.assertFalse(res["replyMatched"])
            self.assertIsNone(res["replySource"])

    def test_cli_history_reads_synthetic_db(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "primary.sqlite3"
            _create_synthetic_skydive_db(db)
            out = subprocess.check_output(
                [sys.executable, str(ROOT / "python" / "skydive_cli.py"), "history", "--db-path", str(db), "--limit", "5"],
                text=True,
                encoding="utf-8",
            )
            data = json.loads(out)
            self.assertTrue(data["ok"])
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["tasks"][0]["taskId"], 1)
            self.assertEqual(data["tasks"][0]["title"], "Old title")


class TestCliAndMcp(unittest.TestCase):
    def test_cli_list_audio_includes_local_stt(self) -> None:
        out = subprocess.check_output(
            [sys.executable, str(ROOT / "python" / "skydive_cli.py"), "list-audio"],
            text=True,
            encoding="utf-8",
        )
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertIn("virtualCableReady", data)
        self.assertIn("localStt", data)
        self.assertIn("windows_sapi", data["localStt"]["available"])

    def test_cli_voice_start_blocked_without_opt_in(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "python" / "skydive_cli.py"), "voice", "--action", "start"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertTrue(data.get("quotaGuardBlocked"))

    def test_mcp_server_initialize_list_and_call(self) -> None:
        mcp_script = ROOT / "mcp" / "mcp-server.mjs"
        self.assertTrue(mcp_script.exists())
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "skydive_list_audio", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "skydive_status", "arguments": {"capture_screenshot": False}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "skydive_voice_control", "arguments": {"action": "start"}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "skydive_task_history", "arguments": {"limit": 3}}},
        ]
        proc = subprocess.Popen(
            ["node", str(mcp_script)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert proc.stdin is not None and proc.stdout is not None
        for req in requests:
            proc.stdin.write(json.dumps(req) + "\n")
        proc.stdin.flush()
        proc.stdin.close()
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, msg=f"MCP stderr: {err}")
        lines = [json.loads(l) for l in out.splitlines() if l.strip()]
        by_id = {m["id"]: m for m in lines}

        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "codex_skydive")
        tool_names = [t["name"] for t in by_id[2]["result"]["tools"]]
        self.assertEqual(
            tool_names,
            [
                "skydive_run_task",
                "skydive_status",
                "skydive_open",
                "skydive_send_text",
                "skydive_listen_and_send",
                "skydive_voice_control",
                "skydive_speak_command",
                "skydive_stop",
                "skydive_list_audio",
                "skydive_task_history",
            ],
        )
        audio_payload = json.loads(by_id[3]["result"]["content"][0]["text"])
        self.assertTrue(audio_payload["ok"])
        self.assertIn("localStt", audio_payload)
        status_payload = json.loads(by_id[4]["result"]["content"][0]["text"])
        self.assertIn("bridgeRunning", status_payload)
        guard_payload = json.loads(by_id[5]["result"]["content"][0]["text"])
        self.assertTrue(guard_payload.get("quotaGuardBlocked"))
        self.assertTrue(by_id[5]["result"]["isError"])
        hist_payload = json.loads(by_id[6]["result"]["content"][0]["text"])
        self.assertIn("available", hist_payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
