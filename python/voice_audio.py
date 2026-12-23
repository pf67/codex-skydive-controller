"""Audio routing & TTS voice synthesis driver for Codex Skydive voice input."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipe_client import SkydiveBridgeClient, get_state_dir

# Known true local-loopback virtual audio cable playback endpoints (output -> paired virtual mic)
LOOPBACK_OUTPUT_PATTERNS = (
    r"cable input.*vb-audio",
    r"vb-audio.*cable input",
    r"voicemeeter input",
    r"voicemeeter aux input",
    r"line 1.*virtual audio cable",
)

LOOPBACK_INPUT_PATTERNS = (
    r"cable output.*vb-audio",
    r"vb-audio.*cable output",
    r"voicemeeter out",
    r"line 1.*virtual audio cable",
)

# Virtual audio endpoints that do NOT provide local speaker->mic loopback
NON_LOOPBACK_VIRTUAL_PATTERNS = (
    r"todesk virtual audio",
    r"oculus virtual audio",
    r"virtual desktop audio",
    r"nvidia virtual audio",
)


def detect_default_tts_voice(text: str, engine: str = "sapi") -> str:
    """Auto-selects TTS voice based on script (Chinese vs English) and engine."""
    is_zh = bool(re.search(r"[\u4e00-\u9fff]", text or ""))
    if engine == "edge_tts":
        return "zh-CN-XiaoxiaoNeural" if is_zh else "en-US-JennyNeural"
    return "Microsoft Huihui Desktop" if is_zh else "Microsoft Zira Desktop"


def _rate_to_sapi_int(rate: str) -> int:
    """Converts '+10%' / '-20%' / '0' into SAPI integer rate (-10..10)."""
    s = (rate or "").strip().replace("%", "")
    try:
        val = float(s)
    except ValueError:
        return 0
    # Roughly map +/-50% -> +/-5 SAPI units
    return max(-10, min(10, int(round(val / 10.0))))


def synthesize_sapi_to_wav(text: str, voice: Optional[str] = None, rate: str = "+0%") -> Tuple[Path, float]:
    """Offline Windows System.Speech SAPI synthesis -> 48kHz stereo PCM WAV."""
    chosen_voice = voice or detect_default_tts_voice(text, engine="sapi")
    tts_dir = get_state_dir() / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"sapi|{chosen_voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:16]
    raw_wav = tts_dir / f"skydive_sapi_raw_{digest}.wav"
    out_wav = tts_dir / f"skydive_sapi_{digest}.wav"
    text_file = tts_dir / f"skydive_sapi_{digest}.txt"
    text_file.write_text(text, encoding="utf-8")

    sapi_rate = _rate_to_sapi_int(rate)
    ps_script = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName System.Speech;"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"try {{ $s.SelectVoice('{chosen_voice.replace(chr(39), chr(39)*2)}') }} catch {{ }};"
        f"$s.Rate = {sapi_rate};"
        f"$s.SetOutputToWaveFile('{str(raw_wav).replace(chr(39), chr(39)*2)}');"
        f"$txt = Get-Content -LiteralPath '{str(text_file).replace(chr(39), chr(39)*2)}' -Raw -Encoding UTF8;"
        "$s.Speak($txt);"
        "$s.Dispose();"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        text_file.unlink(missing_ok=True)
    except Exception:
        pass

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(raw_wav), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
            capture_output=True,
            text=True,
        )
        try:
            raw_wav.unlink(missing_ok=True)
        except Exception:
            pass
        return out_wav, _wav_duration_sec(out_wav)
    return raw_wav, _wav_duration_sec(raw_wav)


def synthesize_tts_to_wav(
    text: str,
    voice: Optional[str] = None,
    rate: str = "+0%",
    engine: str = "auto",
) -> Tuple[Path, float, str]:
    """Synthesizes text into 48kHz stereo PCM WAV.

    engine='auto' or 'sapi': uses instant offline Windows SAPI (zero network failures).
    engine='edge_tts': tries edge-tts first and falls back to offline Windows SAPI on error.
    Returns (wav_path, duration_sec, used_engine).
    """
    eng = (engine or "auto").strip().lower()
    if eng == "edge_tts":
        edge_tts = shutil.which("edge-tts")
        ffmpeg = shutil.which("ffmpeg")
        if edge_tts and ffmpeg:
            chosen_voice = voice or detect_default_tts_voice(text, engine="edge_tts")
            tts_dir = get_state_dir() / "tts"
            tts_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(f"edge|{chosen_voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:16]
            mp3_path = tts_dir / f"skydive_{digest}.mp3"
            wav_path = tts_dir / f"skydive_{digest}.wav"
            try:
                subprocess.run(
                    [edge_tts, "--voice", chosen_voice, f"--rate={rate}", "--text", text, "--write-media", str(mp3_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                subprocess.run(
                    [ffmpeg, "-y", "-i", str(mp3_path), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                return wav_path, _wav_duration_sec(wav_path), "edge_tts"
            except Exception:
                # Fall back seamlessly to offline Windows SAPI
                sapi_voice = None if (voice and "Neural" in voice) else voice
                w, d = synthesize_sapi_to_wav(text, voice=sapi_voice, rate=rate)
                return w, d, "sapi_fallback"

    sapi_voice = None if (voice and "Neural" in voice) else voice
    w, d = synthesize_sapi_to_wav(text, voice=sapi_voice, rate=rate)
    return w, d, "sapi"


def classify_audio_devices(devices: List[Dict[str, Any]], hostapis: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Classifies host audio devices and detects true loopback virtual cables."""
    outputs = []
    inputs = []
    virtual_outputs = []
    virtual_inputs = []
    non_loopback_virtuals = []

    for idx, d in enumerate(devices):
        ha_name = hostapis[d["hostapi"]]["name"] if d.get("hostapi", -1) < len(hostapis) else "unknown"
        if ha_name not in ("Windows WASAPI", "MME"):
            continue
        name = str(d.get("name") or "")
        low = name.lower()
        entry = {
            "index": idx,
            "hostapi": ha_name,
            "name": name,
            "maxInputChannels": int(d.get("max_input_channels") or 0),
            "maxOutputChannels": int(d.get("max_output_channels") or 0),
            "defaultSampleRate": int(d.get("default_samplerate") or 48000),
        }
        if entry["maxOutputChannels"] > 0:
            outputs.append(entry)
            if any(re.search(p, low) for p in LOOPBACK_OUTPUT_PATTERNS):
                virtual_outputs.append(entry)
        if entry["maxInputChannels"] > 0:
            inputs.append(entry)
            if any(re.search(p, low) for p in LOOPBACK_INPUT_PATTERNS):
                virtual_inputs.append(entry)
        if any(re.search(p, low) for p in NON_LOOPBACK_VIRTUAL_PATTERNS):
            non_loopback_virtuals.append(name)

    # Prefer WASAPI virtual cable over MME when both exist
    virtual_outputs.sort(key=lambda x: (0 if x["hostapi"] == "Windows WASAPI" else 1, x["index"]))
    virtual_inputs.sort(key=lambda x: (0 if x["hostapi"] == "Windows WASAPI" else 1, x["index"]))

    virtual_ready = len(virtual_outputs) > 0 and len(virtual_inputs) > 0
    return {
        "ok": True,
        "virtualCableReady": virtual_ready,
        "preferredVirtualOutput": virtual_outputs[0] if virtual_outputs else None,
        "preferredVirtualInput": virtual_inputs[0] if virtual_inputs else None,
        "virtualOutputs": virtual_outputs,
        "virtualInputs": virtual_inputs,
        "nonLoopbackVirtualDevices": sorted(set(non_loopback_virtuals)),
        "outputs": outputs,
        "inputs": inputs,
        "edgeTtsAvailable": shutil.which("edge-tts") is not None,
        "ffmpegAvailable": shutil.which("ffmpeg") is not None,
        "installHint": None
        if virtual_ready
        else (
            "No local loopback virtual audio cable (e.g. VB-Cable) detected. "
            "For silent TTS -> Skydive microphone injection, install VB-Cable (winget install VB-Audio.VirtualCable) "
            "and set 'CABLE Output' as Skydive's microphone, OR pass --audio-mode acoustic to play over speakers."
        ),
    }


def list_audio_devices() -> Dict[str, Any]:
    import sounddevice as sd

    devices = list(sd.query_devices())
    hostapis = list(sd.query_hostapis())
    info = classify_audio_devices(devices, hostapis)
    info["defaultDevicePair"] = list(sd.default.device)
    return info


def _resolve_device_index(devices: List[Dict[str, Any]], query: Optional[str]) -> Optional[int]:
    if query is None or str(query).strip() == "":
        return None
    q = str(query).strip()
    if q.isdigit():
        return int(q)
    low = q.lower()
    # Prefer WASAPI matches first
    candidates = [d for d in devices if low in d["name"].lower()]
    if not candidates:
        raise ValueError(f"Output audio device matching '{query}' not found.")
    candidates.sort(key=lambda x: (0 if x["hostapi"] == "Windows WASAPI" else 1, x["index"]))
    return int(candidates[0]["index"])


def prepare_audio_file_to_wav(audio_file: str) -> Tuple[Path, float]:
    src = Path(audio_file)
    if not src.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_file}")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg CLI not found on PATH.")
    tts_dir = get_state_dir() / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)
    out_wav = tts_dir / f"input_{src.stem}_{int(time.time())}.wav"
    subprocess.run(
        [ffmpeg, "-y", "-i", str(src), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
        check=True,
        capture_output=True,
        text=True,
    )
    return out_wav, _wav_duration_sec(out_wav)


def _wav_duration_sec(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 48000
        return round(frames / float(rate), 3)


def play_wav_to_device(
    wav_path: Path,
    device_index: Optional[int] = None,
    pre_silence_ms: int = 300,
    post_silence_ms: int = 550,
) -> Dict[str, Any]:
    """Plays a 16-bit PCM WAV file with clean lead-in and trailing silence."""
    import numpy as np
    import sounddevice as sd

    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        pcm = pcm.reshape(-1, ch)
    else:
        pcm = pcm.reshape(-1, 1)

    pre = np.zeros((int(sr * pre_silence_ms / 1000.0), pcm.shape[1]), dtype=np.float32)
    post = np.zeros((int(sr * post_silence_ms / 1000.0), pcm.shape[1]), dtype=np.float32)
    full = np.vstack([pre, pcm, post])

    sd.play(full, samplerate=sr, device=device_index)
    sd.wait()

    dev_info = sd.query_devices(device_index if device_index is not None else sd.default.device[1])
    return {
        "played": True,
        "deviceIndex": device_index if device_index is not None else int(sd.default.device[1]),
        "deviceName": str(dev_info.get("name") or ""),
        "sampleRate": sr,
        "durationSec": round(len(full) / float(sr), 3),
    }


def speak_to_skydive(
    client: SkydiveBridgeClient,
    text: Optional[str] = None,
    audio_file: Optional[str] = None,
    voice: Optional[str] = None,
    rate: str = "+0%",
    tts_engine: str = "auto",
    audio_mode: str = "auto",
    output_device: Optional[str] = None,
    stop_mic_after: bool = True,
    allow_realtime_quota: bool = False,
    wait_sec: float = 0.0,
    audio_inventory: Optional[Dict[str, Any]] = None,
    synth_fn=synthesize_tts_to_wav,
    prep_file_fn=prepare_audio_file_to_wav,
    play_fn=play_wav_to_device,
) -> Dict[str, Any]:
    """End-to-end TTS/audio -> Skydive native microphone input pipeline.

    Quota guardrail: Skydive's native mic ("Speak to Skydive, Share your screen") opens
    an OpenAI Realtime Voice + Live Screen Sharing session that burns Codex weekly quota.
    Therefore `allow_realtime_quota=True` is required, `stop_mic_after` defaults to True,
    and mic shutdown is enforced in a `finally` block so Skydive is never left Listening.
    """
    if not text and not audio_file:
        return {"ok": False, "error": "Either 'text' or 'audio_file' must be provided."}

    if not allow_realtime_quota:
        return {
            "ok": False,
            "quotaGuardBlocked": True,
            "error": (
                "Blocked by quota guardrail: Skydive's native microphone opens an OpenAI Realtime "
                "Voice + Live Screen Sharing session that continuously burns Codex Weekly Limit. "
                "Use `send-text` (or 0-quota local STT `listen-send`) instead, or pass "
                "--allow-realtime-quota / allow_realtime_quota=true if you explicitly want Realtime Voice."
            ),
            "recommendedAlternatives": [
                "If you already have text: use `send-text` / `skydive_send_text` (fast, exact, no Listening burn).",
                "If speaking via mic or audio file: use `listen-send` / `skydive_listen_and_send` (0-quota local STT -> send-text).",
            ],
        }

    inv = audio_inventory if audio_inventory is not None else list_audio_devices()
    mode = (audio_mode or "auto").strip().lower()
    if mode not in ("auto", "virtual_cable", "acoustic"):
        return {"ok": False, "error": f"Unsupported audio_mode '{audio_mode}'. Use auto, virtual_cable, or acoustic."}

    selected_index: Optional[int] = None
    resolved_mode = mode

    if mode == "auto":
        if output_device:
            selected_index = _resolve_device_index(inv["outputs"], output_device)
            resolved_mode = "virtual_cable" if inv.get("virtualCableReady") else "explicit_device"
        elif inv.get("virtualCableReady") and inv.get("preferredVirtualOutput"):
            selected_index = int(inv["preferredVirtualOutput"]["index"])
            resolved_mode = "virtual_cable"
        else:
            return {
                "ok": False,
                "error": (
                    "No silent local-loopback virtual audio cable (such as VB-Cable) is installed. "
                    "Refusing to blast speakers silently under audio_mode='auto'."
                ),
                "remediation": [
                    "Option 1 (Silent Virtual Mic): Install VB-Cable (`winget install VB-Audio.VirtualCable`), set Windows/Skydive mic to 'CABLE Output', then rerun.",
                    "Option 2 (Explicit Speaker Playback): Pass audio_mode='acoustic' to explicitly play TTS out speakers into your physical mic.",
                    "Option 3 (Human Mic): Call voice_control(action='start') and speak into your physical microphone.",
                    "Option 4 (Direct Text): Call send_text(...) for zero-audio deterministic input.",
                ],
                "audioInventory": {
                    "virtualCableReady": inv.get("virtualCableReady"),
                    "nonLoopbackVirtualDevices": inv.get("nonLoopbackVirtualDevices", []),
                },
            }
    elif mode == "virtual_cable":
        if output_device:
            selected_index = _resolve_device_index(inv["outputs"], output_device)
        elif inv.get("preferredVirtualOutput"):
            selected_index = int(inv["preferredVirtualOutput"]["index"])
        else:
            return {
                "ok": False,
                "error": "audio_mode='virtual_cable' requested, but no VB-Cable/VoiceMeeter loopback device was found.",
                "installHint": inv.get("installHint"),
            }
    else:  # acoustic
        selected_index = _resolve_device_index(inv["outputs"], output_device) if output_device else None

    # 1. Prepare audio BEFORE activating Skydive mic
    eff_eng = "edge_tts" if tts_engine == "edge_tts" else "sapi"
    chosen_voice = voice or (detect_default_tts_voice(text, engine=eff_eng) if text else None)
    used_engine = "audio_file"
    if audio_file:
        wav_path, raw_dur = prep_file_fn(audio_file)
    else:
        synth_res = synth_fn(text or "", chosen_voice, rate, tts_engine)
        if len(synth_res) == 3:
            wav_path, raw_dur, used_engine = synth_res
        else:
            wav_path, raw_dur = synth_res
            used_engine = eff_eng

    # 2. Start Skydive voice input via Bridge, always stopping mic in finally if stop_mic_after=True
    voice_start = client.voice_control("start")
    if not voice_start.get("ok"):
        return {
            "ok": False,
            "error": f"Failed activating Skydive microphone: {voice_start.get('error')}",
            "voiceStart": voice_start,
        }

    playback = None
    voice_stop = None
    try:
        # Allow Skydive StartingVoice -> listening transition
        time.sleep(0.45)
        # 3. Play synthesized audio
        playback = play_fn(wav_path, selected_index)
    finally:
        # 4. Always close Skydive's Realtime Listening session by default to prevent weekly-quota drain
        if stop_mic_after:
            time.sleep(0.25)
            try:
                voice_stop = client.voice_control("stop")
            except Exception as stop_exc:
                voice_stop = {"ok": False, "error": str(stop_exc)}

    wait_res = None
    if wait_sec and wait_sec > 0:
        wait_res = client.wait_idle(timeout_ms=int(wait_sec * 1000))

    return {
        "ok": True,
        "resolvedAudioMode": resolved_mode,
        "ttsEngine": used_engine,
        "voice": chosen_voice,
        "wavPath": str(wav_path),
        "rawAudioDurationSec": raw_dur,
        "playback": playback,
        "voiceStart": voice_start,
        "voiceStop": voice_stop,
        "waitResult": wait_res,
    }
