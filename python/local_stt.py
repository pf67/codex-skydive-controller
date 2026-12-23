"""Zero-quota local microphone VAD recording & offline STT -> Skydive send-text pipeline.

Why this exists:
  Skydive's native microphone button ("Speak to Skydive, Share your screen") opens an
  OpenAI Realtime Voice + Live Screen Sharing session that continuously consumes Codex
  weekly quota even while idle in "Listening". Recording & transcribing locally spends
  ZERO Codex quota during listening and only invokes Skydive via `send_text` once a
  concrete text command is ready.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pipe_client import SkydiveBridgeClient, get_state_dir


def _ensure_16k_mono_wav(src_path: Path) -> Path:
    """Normalizes any audio file to 16kHz 16-bit mono PCM WAV for local STT."""
    if src_path.suffix.lower() == ".wav":
        try:
            with wave.open(str(src_path), "rb") as wf:
                if wf.getframerate() == 16000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2:
                    return src_path
        except Exception:
            pass

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        if src_path.suffix.lower() == ".wav":
            return src_path
        raise RuntimeError("ffmpeg is required on PATH to convert non-WAV audio files to 16kHz mono WAV.")

    stt_dir = get_state_dir() / "stt"
    stt_dir.mkdir(parents=True, exist_ok=True)
    out_wav = stt_dir / f"mono16_{src_path.stem}_{int(time.time() * 1000)}.wav"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-i", str(src_path), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
        check=True,
        capture_output=True,
        text=True,
    )
    return out_wav


def _find_cached_faster_whisper_model() -> Optional[str]:
    """Looks for already-cached faster-whisper model snapshots in HuggingFace cache."""
    hf_hub = Path.home() / ".cache" / "huggingface" / "hub"
    if not hf_hub.exists():
        return None
    preferred = [
        "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo",
        "models--Systran--faster-whisper-large-v3",
        "models--Systran--faster-whisper-medium",
        "models--Systran--faster-whisper-small",
        "models--Systran--faster-whisper-base",
    ]
    for dirname in preferred:
        snaps = hf_hub / dirname / "snapshots"
        if snaps.exists():
            for child in sorted(snaps.iterdir()):
                if child.is_dir() and (child / "model.bin").exists():
                    return str(child)
    return None


def detect_available_stt_engines() -> Dict[str, Any]:
    """Reports which zero-quota local STT engines are installed on this machine (zero-import, instant)."""
    available: List[str] = []
    for mod, key in [
        ("faster_whisper", "faster_whisper"),
        ("whisper", "whisper"),
        ("funasr", "funasr"),
    ]:
        try:
            if importlib.util.find_spec(mod) is not None:
                available.append(key)
        except Exception:
            pass
    # Windows built-in System.Speech.Recognition is available on Windows 10/11
    if os.name == "nt":
        available.append("windows_sapi")

    cached_fw = _find_cached_faster_whisper_model()
    recommended = (
        "faster_whisper"
        if "faster_whisper" in available
        else ("whisper" if "whisper" in available else ("funasr" if "funasr" in available else "windows_sapi"))
    )
    return {
        "available": available,
        "recommended": recommended,
        "cachedFasterWhisperSnapshot": cached_fw,
        "hint": (
            None
            if "faster_whisper" in available
            else "For fast studio-grade Chinese/English offline STT (0 quota), install: pip install faster-whisper"
        ),
    }


def record_mic_vad_to_wav(
    input_device: Optional[Any] = None,
    max_wait_sec: float = 10.0,
    max_record_sec: float = 20.0,
    silence_sec: float = 1.2,
    energy_threshold: float = 0.012,
    sample_rate: int = 16000,
) -> Dict[str, Any]:
    """Records 16kHz mono PCM speech from local microphone using RMS VAD (0 Codex quota)."""
    import numpy as np
    import sounddevice as sd

    dev_idx: Optional[int] = None
    if input_device is not None and str(input_device).strip() != "":
        q = str(input_device).strip()
        if q.isdigit():
            dev_idx = int(q)
        else:
            low = q.lower()
            matches = [
                (i, d)
                for i, d in enumerate(sd.query_devices())
                if d.get("max_input_channels", 0) > 0 and low in str(d.get("name", "")).lower()
            ]
            if not matches:
                raise ValueError(f"Input microphone matching '{input_device}' not found.")
            dev_idx = matches[0][0]

    chunk_sec = 0.1
    chunk_frames = int(sample_rate * chunk_sec)
    frames: List[Any] = []
    pre_buffer: List[Any] = []
    pre_max_chunks = 5  # keep 0.5s lead-in before speech starts

    speech_started = False
    speech_start_t = 0.0
    last_speech_t = 0.0
    t0 = time.monotonic()

    with sd.InputStream(samplerate=sample_rate, channels=1, dtype="float32", device=dev_idx, blocksize=chunk_frames) as stream:
        while True:
            now = time.monotonic()
            data, _overflow = stream.read(chunk_frames)
            chunk = data.copy()
            rms = float(np.sqrt(np.mean(chunk ** 2)))

            if not speech_started:
                pre_buffer.append(chunk)
                if len(pre_buffer) > pre_max_chunks:
                    pre_buffer.pop(0)
                if rms >= energy_threshold:
                    speech_started = True
                    speech_start_t = now
                    last_speech_t = now
                    frames.extend(pre_buffer)
                    pre_buffer.clear()
                elif (now - t0) >= max_wait_sec:
                    break
            else:
                frames.append(chunk)
                if rms >= energy_threshold:
                    last_speech_t = now
                if (now - last_speech_t) >= silence_sec:
                    break
                if (now - speech_start_t) >= max_record_sec:
                    break

    if not speech_started or not frames:
        return {
            "ok": False,
            "speechDetected": False,
            "error": f"No speech detected above energy threshold ({energy_threshold}) within {max_wait_sec}s.",
        }

    audio = np.concatenate(frames, axis=0).reshape(-1)
    pcm16 = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16)

    stt_dir = get_state_dir() / "stt"
    stt_dir.mkdir(parents=True, exist_ok=True)
    wav_path = stt_dir / f"mic_vad_{int(time.time() * 1000)}.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())

    duration_sec = round(len(pcm16) / float(sample_rate), 3)
    dev_info = sd.query_devices(dev_idx if dev_idx is not None else sd.default.device[0])
    return {
        "ok": True,
        "speechDetected": True,
        "wavPath": str(wav_path),
        "durationSec": duration_sec,
        "deviceName": str(dev_info.get("name", "")),
    }


def _transcribe_with_faster_whisper(wav_path: Path, language: str, model_name: Optional[str]) -> Dict[str, Any]:
    from faster_whisper import WhisperModel

    lang_short = (language or "zh").split("-")[0].lower()
    chosen_model = model_name or _find_cached_faster_whisper_model() or "base"
    device = "cpu"
    compute_type = "int8"
    try:
        import torch

        if torch.cuda.is_available():
            device = "cuda"
            compute_type = "float16"
    except Exception:
        pass

    model = WhisperModel(chosen_model, device=device, compute_type=compute_type)
    segments, info = model.transcribe(str(wav_path), language=lang_short if lang_short != "auto" else None, vad_filter=True)
    text = "".join(seg.text for seg in segments).strip()
    return {
        "ok": True,
        "engine": "faster_whisper",
        "model": chosen_model,
        "device": device,
        "language": getattr(info, "language", lang_short),
        "text": text,
    }


def _transcribe_with_openai_whisper(wav_path: Path, language: str, model_name: Optional[str]) -> Dict[str, Any]:
    import whisper

    lang_short = (language or "zh").split("-")[0].lower()
    chosen_model = model_name or "base"
    m = whisper.load_model(chosen_model)
    out = m.transcribe(str(wav_path), language=None if lang_short == "auto" else lang_short)
    return {
        "ok": True,
        "engine": "whisper",
        "model": chosen_model,
        "language": out.get("language", lang_short),
        "text": str(out.get("text") or "").strip(),
    }


def _transcribe_with_funasr(wav_path: Path, language: str, model_name: Optional[str]) -> Dict[str, Any]:
    # Redirect noisy FunASR import/inference prints to stderr so CLI stdout stays valid JSON
    with contextlib.redirect_stdout(sys.stderr):
        from funasr import AutoModel

        chosen_model = model_name or "iic/SenseVoiceSmall"
        device = "cpu"
        try:
            import torch

            if torch.cuda.is_available():
                device = "cuda:0"
        except Exception:
            pass
        model = AutoModel(model=chosen_model, device=device, disable_update=True)
        res = model.generate(input=str(wav_path), language="auto")
    raw_text = ""
    if isinstance(res, list) and res and isinstance(res[0], dict):
        raw_text = str(res[0].get("text") or "")
    # Strip SenseVoice emotion/event tags like <|zh|><|NEUTRAL|>
    import re

    clean_text = re.sub(r"<\|[^|]+\|>", "", raw_text).strip()
    return {
        "ok": True,
        "engine": "funasr",
        "model": chosen_model,
        "device": device,
        "text": clean_text,
    }


def _transcribe_with_windows_sapi(wav_path: Path, language: str) -> Dict[str, Any]:
    culture = language if "-" in (language or "") else ("zh-CN" if (language or "").lower().startswith("zh") else "en-US")
    mono_wav = _ensure_16k_mono_wav(wav_path)
    escaped_wav = str(mono_wav).replace("'", "''")
    escaped_cult = culture.replace("'", "''")
    ps = (
        "$ErrorActionPreference='Stop';"
        "Add-Type -AssemblyName System.Speech;"
        f"$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine([System.Globalization.CultureInfo]::GetCultureInfo('{escaped_cult}'));"
        "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar));"
        f"$rec.SetInputToWaveFile('{escaped_wav}');"
        "$res = $rec.Recognize();"
        "$rec.Dispose();"
        "$obj = @{ text = if ($res) { $res.Text } else { '' }; confidence = if ($res) { [Math]::Round($res.Confidence, 4) } else { 0.0 } };"
        "$obj | ConvertTo-Json -Compress"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    parsed = json.loads((proc.stdout or "{}").strip() or "{}")
    return {
        "ok": True,
        "engine": "windows_sapi",
        "culture": culture,
        "text": str(parsed.get("text") or "").strip(),
        "confidence": float(parsed.get("confidence") or 0.0),
        "warning": (
            "Windows built-in SAPI dictation has lower accuracy on mixed Chinese/English technical terms. "
            "For high accuracy with 0 Codex quota, install faster-whisper (`pip install faster-whisper`)."
        ),
    }


def transcribe_wav_local(
    wav_path: Path,
    language: str = "zh-CN",
    engine: str = "auto",
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Transcribes a local audio file completely offline (0 Codex quota)."""
    mono_wav = _ensure_16k_mono_wav(wav_path)
    eng = (engine or "auto").strip().lower()

    if eng == "auto":
        avail = detect_available_stt_engines()["available"]
        if "faster_whisper" in avail:
            eng = "faster_whisper"
        elif "whisper" in avail:
            eng = "whisper"
        else:
            # Prefer zero-download windows_sapi over funasr under auto unless user explicitly requests funasr
            eng = "windows_sapi"

    if eng == "faster_whisper":
        return _transcribe_with_faster_whisper(mono_wav, language, model)
    if eng == "whisper":
        return _transcribe_with_openai_whisper(mono_wav, language, model)
    if eng == "funasr":
        return _transcribe_with_funasr(mono_wav, language, model)
    if eng == "windows_sapi":
        return _transcribe_with_windows_sapi(mono_wav, language)
    raise ValueError(f"Unsupported stt engine '{engine}'. Expected auto, faster_whisper, whisper, funasr, or windows_sapi.")


def listen_and_send_to_skydive(
    client: SkydiveBridgeClient,
    audio_file: Optional[str] = None,
    input_device: Optional[str] = None,
    language: str = "zh-CN",
    stt_engine: str = "auto",
    stt_model: Optional[str] = None,
    max_wait_sec: float = 10.0,
    max_record_sec: float = 20.0,
    silence_sec: float = 1.2,
    energy_threshold: float = 0.012,
    submit: bool = True,
    reopen_on_complete: bool = False,
    wait_sec: float = 0.0,
    record_fn=record_mic_vad_to_wav,
    transcribe_fn=transcribe_wav_local,
) -> Dict[str, Any]:
    """Zero-quota voice command workflow: local mic/file -> local STT -> Skydive send_text."""
    record_meta: Optional[Dict[str, Any]] = None
    if audio_file:
        src = Path(audio_file)
        if not src.exists():
            return {"ok": False, "error": f"Audio file not found: {audio_file}"}
        wav_path = src
    else:
        record_meta = record_fn(
            input_device=input_device,
            max_wait_sec=max_wait_sec,
            max_record_sec=max_record_sec,
            silence_sec=silence_sec,
            energy_threshold=energy_threshold,
        )
        if not record_meta.get("ok"):
            return record_meta
        wav_path = Path(record_meta["wavPath"])

    stt_res = transcribe_fn(wav_path, language=language, engine=stt_engine, model=stt_model)
    transcript = str(stt_res.get("text") or "").strip()
    if not transcript:
        return {
            "ok": False,
            "quotaSaved": True,
            "error": "Local STT produced an empty transcript; nothing was sent to Skydive.",
            "recording": record_meta,
            "transcription": stt_res,
        }

    send_res = client.send_text(
        text=transcript,
        submit=submit,
        reopen_on_complete=reopen_on_complete,
        clear_existing=True,
    )
    wait_res = None
    if send_res.get("ok") and submit and wait_sec and wait_sec > 0:
        wait_res = client.wait_idle(timeout_ms=int(wait_sec * 1000))

    return {
        "ok": bool(send_res.get("ok")),
        "quotaMode": "zero_quota_local_stt_to_text",
        "transcript": transcript,
        "recording": record_meta,
        "transcription": stt_res,
        "sendResult": send_res,
        "waitResult": wait_res,
    }
