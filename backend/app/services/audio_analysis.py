import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict

import numpy as np


def analyze_voice_sample(audio_path: Path) -> Dict[str, Any]:
    """Run real FFmpeg + PCM signal analysis on a voice recording before cloning."""
    probe_cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(audio_path),
    ]
    probe = subprocess.run(probe_cmd, capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        raise RuntimeError(f"ffprobe failed on voice sample: {probe.stderr[:300]}")
    meta = json.loads(probe.stdout)
    audio_streams = [s for s in meta.get("streams", []) if s.get("codec_type") == "audio"]
    if not audio_streams:
        raise RuntimeError("No audio stream found in uploaded voice file.")

    stream = audio_streams[0]
    sample_rate = int(stream.get("sample_rate") or 16000)
    channels = int(stream.get("channels") or 1)
    duration = float(meta.get("format", {}).get("duration") or stream.get("duration") or 0.0)

    with tempfile.NamedTemporaryFile(suffix=".raw", delete=True) as tmp:
        conv_cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            tmp.name,
        ]
        conv = subprocess.run(conv_cmd, capture_output=True, text=True, check=False)
        if conv.returncode != 0:
            raise RuntimeError(f"FFmpeg audio decode failed: {conv.stderr[:300]}")
        pcm = np.fromfile(tmp.name, dtype=np.int16).astype(np.float32) / 32768.0

    if pcm.size == 0:
        raise RuntimeError("Decoded audio contains zero samples.")

    rms = float(np.sqrt(np.mean(pcm ** 2)) + 1e-12)
    peak = float(np.max(np.abs(pcm)) + 1e-12)
    rms_dbfs = round(20.0 * float(np.log10(rms)), 2)
    peak_dbfs = round(20.0 * float(np.log10(peak)), 2)
    clipping_ratio = round(float(np.mean(np.abs(pcm) >= 0.99)), 5)

    # Frame-level energy (20ms frames at 16kHz = 320 samples) for SNR estimate
    frame_len = 320
    num_frames = pcm.size // frame_len
    if num_frames >= 5:
        frames = pcm[: num_frames * frame_len].reshape(num_frames, frame_len)
        frame_rms = np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-9
        noise_floor = float(np.percentile(frame_rms, 10))
        speech_level = float(np.percentile(frame_rms, 85))
        snr_db = round(20.0 * float(np.log10(max(speech_level, 1e-9) / max(noise_floor, 1e-9))), 2)
    else:
        snr_db = 20.0

    warnings = []
    score = 100.0
    if duration < 10.0:
        warnings.append("Sample is under 10 seconds; 30+ seconds yields higher voice similarity.")
        score -= 20.0
    if sample_rate < 16000:
        warnings.append(f"Low sample rate ({sample_rate} Hz); 24kHz+ recommended.")
        score -= 15.0
    if snr_db < 15.0:
        warnings.append(f"Elevated background noise detected (est. SNR {snr_db} dB).")
        score -= 20.0
    if clipping_ratio > 0.005:
        warnings.append("Audio clipping detected; reduce input gain.")
        score -= 15.0
    if rms_dbfs < -35.0:
        warnings.append("Recording volume is very quiet.")
        score -= 10.0

    score = max(0.0, min(100.0, round(score, 1)))
    verdict = "Excellent" if score >= 85 else ("Good" if score >= 65 else "Fair — Clean audio recommended")

    return {
        "duration_seconds": round(duration, 2),
        "sample_rate": sample_rate,
        "channels": channels,
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
        "clipping_ratio": clipping_ratio,
        "estimated_snr_db": snr_db,
        "quality_score": score,
        "verdict": verdict,
        "warnings": warnings,
    }
