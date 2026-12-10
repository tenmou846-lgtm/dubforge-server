from typing import Any, Dict, List


def _fmt_srt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt_time(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _hex_to_ass_color(hex_color: str, alpha: float = 1.0) -> str:
    c = hex_color.lstrip("#")
    if len(c) != 6:
        c = "FFFFFF"
    r, g, b = c[0:2], c[2:4], c[4:6]
    a_val = max(0, min(255, int(round((1.0 - alpha) * 255))))
    return f"&H{a_val:02X}{b.upper()}{g.upper()}{r.upper()}"


def _segment_text(seg: Dict[str, Any], target_language: str) -> str:
    translations = seg.get("translations") or {}
    if target_language == "original":
        return seg.get("original_text", "").strip()
    return (translations.get(target_language) or seg.get("original_text") or "").strip()


def segments_to_srt(segments: List[Dict[str, Any]], target_language: str) -> str:
    lines = []
    idx = 1
    for seg in segments:
        text = _segment_text(seg, target_language)
        if not text:
            continue
        start = _fmt_srt_time(float(seg["start_time"]))
        end = _fmt_srt_time(float(seg["end_time"]))
        lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
        idx += 1
    return "\n".join(lines)


def segments_to_vtt(segments: List[Dict[str, Any]], target_language: str) -> str:
    lines = ["WEBVTT\n"]
    for seg in segments:
        text = _segment_text(seg, target_language)
        if not text:
            continue
        start = _fmt_vtt_time(float(seg["start_time"]))
        end = _fmt_vtt_time(float(seg["end_time"]))
        lines.append(f"{start} --> {end}\n{text}\n")
    return "\n".join(lines)


def segments_to_txt(segments: List[Dict[str, Any]], target_language: str) -> str:
    lines = []
    for seg in segments:
        text = _segment_text(seg, target_language)
        if not text:
            continue
        spk = seg.get("speaker_id", "SPEAKER_00")
        lines.append(f"[{spk}] {text}")
    return "\n".join(lines)


def segments_to_ass(
    segments: List[Dict[str, Any]],
    target_language: str,
    style: Dict[str, Any],
    play_res_x: int = 1920,
    play_res_y: int = 1080,
) -> str:
    font_name = style.get("font_family", "Noto Sans")
    font_size = int(style.get("font_size", 24)) * max(1, round(play_res_y / 480))
    primary = _hex_to_ass_color(style.get("primary_color", "#FFFFFF"), 1.0)
    outline = _hex_to_ass_color(style.get("outline_color", "#000000"), 1.0)
    bg_alpha = float(style.get("background_opacity", 0.45))
    back = _hex_to_ass_color("#000000", bg_alpha)
    outline_w = int(style.get("outline_width", 2))
    pos = style.get("position", "bottom")
    alignment = 2 if pos == "bottom" else (8 if pos == "top" else 5)
    margin_v = 36 if pos != "middle" else 10

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_res_x}
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary},&H000000FF,{outline},{back},0,0,0,0,100,100,0,0,3,{outline_w},0,{alignment},40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for seg in segments:
        text = _segment_text(seg, target_language).replace("\n", "\\N")
        if not text:
            continue
        start = _fmt_ass_time(float(seg["start_time"]))
        end = _fmt_ass_time(float(seg["end_time"]))
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
    return header + "\n".join(events) + "\n"
