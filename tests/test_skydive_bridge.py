"""Unit & MCP protocol tests for AIRI Codex Skydive Controller."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

import voice_audio  # noqa: E402


class TestVoiceAudio(unittest.TestCase):
    def test_default_voice_selection(self) -> None:
        self.assertEqual(voice_audio.detect_default_tts_voice("帮我打开记事本"), "Microsoft Huihui Desktop")
        self.assertEqual(voice_audio.detect_default_tts_voice("Open Calculator please"), "Microsoft Zira Desktop")
        self.assertEqual(voice_audio.detect_default_tts_voice("帮我打开记事本", engine="edge_tts"), "zh-CN-XiaoxiaoNeural")
        self.assertEqual(voice_audio.detect_default_tts_voice("Open Calculator please", engine="edge_tts"), "en-US-JennyNeural")

    def test_classify_audio_detects_vbcable_and_rejects_todesk_as_loopback(self) -> None:
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]
        # Case 1: Only ToDesk Virtual Audio (non-loopback)
        devs_no_cable = [
            {"name": "扬声器 (Realtek(R) Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000},
            {"name": "扬声器 (ToDesk Virtual Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100},
            {"name": "麦克风 (ToDesk Virtual Audio)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 44100},
        ]
        res1 = voice_audio.classify_audio_devices(devs_no_cable, hostapis)
        self.assertFalse(res1["virtualCableReady"])
        self.assertIsNone(res1["preferredVirtualOutput"])
        self.assertIn("扬声器 (ToDesk Virtual Audio)", res1["nonLoopbackVirtualDevices"])

        # Case 2: VB-Cable installed
        devs_with_cable = devs_no_cable + [
            {"name": "CABLE Input (VB-Audio Virtual Cable)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000},
            {"name": "CABLE Output (VB-Audio Virtual Cable)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 48000},
        ]
        res2 = voice_audio.classify_audio_devices(devs_with_cable, hostapis)
        self.assertTrue(res2["virtualCableReady"])
        self.assertEqual(res2["preferredVirtualOutput"]["index"], 3)
        self.assertEqual(res2["preferredVirtualInput"]["index"], 4)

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
            audio_inventory=inv,
        )
        self.assertFalse(res["ok"])
        self.assertIn("Refusing to blast speakers", res["error"])
        fake_client.voice_control.assert_not_called()

    def test_speak_virtual_cable_pipeline_order(self) -> None:
        events = []
        fake_client = MagicMock()
        fake_client.voice_control.side_effect = lambda action: (events.append(f"voice:{action}"), {"ok": True, "state": "voice_listening" if action == "start" else "idle"})[1]
        fake_client.wait_idle.side_effect = lambda timeout_ms: (events.append(f"wait:{timeout_ms}"), {"ok": True, "state": "idle", "timedOut": False})[1]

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
            stop_mic_after=True,
            wait_sec=10,
            audio_inventory=inv,
            synth_fn=fake_synth,
            play_fn=fake_play,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["resolvedAudioMode"], "virtual_cable")
        self.assertEqual(res["ttsEngine"], "sapi")
        self.assertEqual(events, ["synth:Microsoft Huihui Desktop", "voice:start", "play:30", "voice:stop", "wait:10000"])


class TestCliAndMcp(unittest.TestCase):
    def test_cli_list_audio_json(self) -> None:
        out = subprocess.check_output(
            [sys.executable, str(ROOT / "python" / "skydive_cli.py"), "list-audio"],
            text=True,
            encoding="utf-8",
        )
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertIn("virtualCableReady", data)
        self.assertTrue(data["edgeTtsAvailable"])
        self.assertTrue(data["ffmpegAvailable"])

    def test_mcp_server_initialize_list_and_call(self) -> None:
        mcp_script = ROOT / "mcp" / "mcp-server.mjs"
        self.assertTrue(mcp_script.exists())
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "skydive_list_audio", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "skydive_status", "arguments": {"capture_screenshot": False}}},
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
                "skydive_status",
                "skydive_open",
                "skydive_send_text",
                "skydive_voice_control",
                "skydive_speak_command",
                "skydive_stop",
                "skydive_list_audio",
            ],
        )
        audio_payload = json.loads(by_id[3]["result"]["content"][0]["text"])
        self.assertTrue(audio_payload["ok"])
        status_payload = json.loads(by_id[4]["result"]["content"][0]["text"])
        self.assertIn("bridgeRunning", status_payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)
