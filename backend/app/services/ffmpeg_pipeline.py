import json
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _run_ffmpeg(cmd: List[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg command failed: {' '.join(cmd[:6])} | {proc.stderr[-500:]}")


def probe_media(media_path: Path) -> Dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr[:400]}")
    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float(fmt.get("duration") or (v_stream or a_stream or {}).get("duration") or 0.0)
    width = int(v_stream.get("width", 0)) if v_stream else 0
    height = int(v_stream.get("height", 0)) if v_stream else 0
    fps = 0.0
    if v_stream and v_stream.get("r_frame_rate"):
        num, _, den = v_stream["r_frame_rate"].partition("/")
        try:
            fps = round(float(num) / float(den or 1), 3)
        except ZeroDivisionError:
            fps = 30.0
    return {
        "duration": duration,
        "width": width,
        "height": height,
        "fps": fps or 30.0,
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
        "size_bytes": int(fmt.get("size") or media_path.stat().st_size),
    }


def extract_audio_segments(
    video_path: Path, out_dir: Path, total_duration: float, segment_duration: int = 300
) -> List[Tuple[Path, float, float]]:
    """Split long video audio into manageable 16kHz mono WAV segments for STT."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if total_duration <= 0:
        total_duration = 1.0
    num_chunks = max(1, math.ceil(total_duration / segment_duration))
    chunks: List[Tuple[Path, float, float]] = []
    for i in range(num_chunks):
        start = float(i * segment_duration)
        end = min(total_duration, float((i + 1) * segment_duration))
        chunk_path = out_dir / f"stt_chunk_{i:04d}.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{max(0.1, end - start):.3f}",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(chunk_path),
        ]
        _run_ffmpeg(cmd)
        chunks.append((chunk_path, start, end))
    return chunks


def _atempo_chain(factor: float) -> List[str]:
    """Build valid FFmpeg atempo filter chain (each stage in [0.5, 2.0])."""
    f = max(0.25, min(4.0, factor))
    filters = []
    while f > 2.0:
        filters.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        filters.append("atempo=0.5")
        f /= 0.5
    if abs(f - 1.0) > 0.01:
        filters.append(f"atempo={f:.4f}")
    return filters


def apply_audio_fx(
    input_path: Path,
    output_path: Path,
    speed: float = 1.0,
    pitch_semitones: float = 0.0,
    volume: float = 1.0,
    target_slot_duration: Optional[float] = None,
) -> Path:
    """Apply speed, pitch shift, volume, and optional slot-fit tempo alignment."""
    info = probe_media(input_path)
    raw_dur = info["duration"] or 0.0
    fit_speed = speed
    if target_slot_duration and target_slot_duration > 0.25 and raw_dur > target_slot_duration * 1.08:
        # Gently speed up so translated speech fits cleanly inside original dialogue window
        ratio = raw_dur / target_slot_duration
        fit_speed = min(1.45, max(speed, ratio))

    filters: List[str] = []
    if abs(pitch_semitones) > 0.05:
        pitch_ratio = 2.0 ** (pitch_semitones / 12.0)
        sr = 44100
        filters.append(f"asetrate={int(sr * pitch_ratio)}")
        filters.append(f"aresample={sr}")
        filters.extend(_atempo_chain(1.0 / pitch_ratio))

    filters.extend(_atempo_chain(fit_speed))
    if abs(volume - 1.0) > 0.02:
        filters.append(f"volume={max(0.0, min(3.0, volume)):.3f}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-i", str(input_path)]
    if filters:
        cmd.extend(["-af", ",".join(filters)])
    cmd.extend(["-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(output_path)])
    _run_ffmpeg(cmd)
    return output_path


def build_dubbed_audio_track(
    total_duration: float,
    segment_items: List[Dict[str, Any]],
    output_wav: Path,
    original_video_path: Optional[Path] = None,
    duck_original_volume: float = 0.0,
) -> Path:
    """Place all dubbed segments on a timeline of total_duration and mix cleanly."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    total_duration = max(1.0, total_duration)

    if not segment_items:
        # Generate clean silence if no dialogue segments exist
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=stereo:d={total_duration:.3f}",
            "-c:a",
            "pcm_s16le",
            str(output_wav),
        ]
        _run_ffmpeg(cmd)
        return output_wav

    # Build in batches of 40 inputs so very long >1hr videos never exceed FFmpeg arg/filter limits
    batch_size = 40
    batch_wavs: List[Path] = []

    for b_idx in range(0, len(segment_items), batch_size):
        batch = segment_items[b_idx : b_idx + batch_size]
        batch_wav = output_wav.parent / f"mix_batch_{b_idx // batch_size:04d}.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=44100:cl=stereo:d={total_duration:.3f}",
        ]
        filter_parts = ["[0:a]anull[base]"]
        mix_labels = ["[base]"]
        for i, item in enumerate(batch, start=1):
            cmd.extend(["-i", str(item["audio_path"])])
            delay_ms = max(0, int(round(float(item["start_time"]) * 1000)))
            lbl = f"[s{i}]"
            filter_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)

        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[out]"
        )
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[out]", "-c:a", "pcm_s16le", str(batch_wav)])
        _run_ffmpeg(cmd)
        batch_wavs.append(batch_wav)

    if len(batch_wavs) == 1 and duck_original_volume <= 0.0:
        batch_wavs[0].replace(output_wav)
        return output_wav

    # Combine batch tracks (and optional ducked original audio)
    cmd = ["ffmpeg", "-y"]
    filter_parts = []
    mix_labels = []
    idx = 0
    for bw in batch_wavs:
        cmd.extend(["-i", str(bw)])
        mix_labels.append(f"[{idx}:a]")
        idx += 1

    if original_video_path and duck_original_volume > 0.0:
        info = probe_media(original_video_path)
        if info["has_audio"]:
            cmd.extend(["-i", str(original_video_path)])
            filter_parts.append(f"[{idx}:a]volume={duck_original_volume:.3f}[orig]")
            mix_labels.append("[orig]")

    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[final]"
    )
    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[final]", "-c:a", "pcm_s16le", str(output_wav)])
    _run_ffmpeg(cmd)
    return output_wav


def export_video(
    source_video: Path,
    dubbed_audio: Optional[Path],
    ass_subtitle_path: Optional[Path],
    output_path: Path,
    export_type: str,
    resolution: str,
    fmt: str,
    fps: float = 30.0,
) -> Path:
    """Render final exported video or audio file preserving frame rate and quality."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if export_type == "audio_only":
        if not dubbed_audio or not dubbed_audio.exists():
            raise RuntimeError("Dubbed audio track is not available for audio export.")
        codec = "libmp3lame" if fmt == "mp3" else "pcm_s16le"
        cmd = ["ffmpeg", "-y", "-i", str(dubbed_audio), "-c:a", codec]
        if fmt == "mp3":
            cmd.extend(["-b:a", "192k"])
        cmd.append(str(output_path))
        _run_ffmpeg(cmd)
        return output_path

    res_heights = {"480p": 480, "720p": 720, "1080p": 1080, "4k": 2160}
    vf_filters: List[str] = []
    if resolution in res_heights:
        vf_filters.append(f"scale=-2:{res_heights[resolution]}")
    if export_type == "dub_with_subtitles" and ass_subtitle_path and ass_subtitle_path.exists():
        # Escape path for FFmpeg subtitles/ass filter
        escaped = str(ass_subtitle_path).replace("\\", "/").replace(":", "\\:")
        vf_filters.append(f"ass='{escaped}'")

    cmd = ["ffmpeg", "-y", "-i", str(source_video)]
    if dubbed_audio and dubbed_audio.exists():
        cmd.extend(["-i", str(dubbed_audio), "-map", "0:v:0", "-map", "1:a:0"])
    else:
        cmd.extend(["-map", "0:v:0", "-map", "0:a?"])

    if vf_filters:
        cmd.extend(["-vf", ",".join(vf_filters)])

    if fmt == "webm":
        cmd.extend(["-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-c:a", "libopus", "-b:a", "192k"])
    else:
        cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"])

    if fps and fps > 0:
        cmd.extend(["-r", f"{fps:.3f}"])

    cmd.extend(["-shortest", str(output_path)])
    _run_ffmpeg(cmd)
    return output_path
