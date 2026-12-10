import asyncio
import json
import shutil
import traceback
import uuid
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional

from app.config import settings
from app.db import db_session, row_to_project, row_to_segment, row_to_voice, utc_now
from app.providers.registry import (
    get_lipsync_provider,
    get_stt_provider,
    get_translation_provider,
    get_tts_provider,
    get_voice_clone_provider,
)
from app.services.ffmpeg_pipeline import (
    apply_audio_fx,
    build_dubbed_audio_track,
    extract_audio_segments,
    probe_media,
)
from app.services.ws_manager import ws_manager
from app.storage import get_storage

_job_semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_JOBS)
_active_tasks: Dict[str, asyncio.Task] = {}


async def _retry(fn: Callable[[], Coroutine[Any, Any, Any]], retries: int = settings.MAX_RETRIES) -> Any:
    last_err: Optional[Exception] = None
    for attempt in range(retries):
        try:
            return await fn()
        except Exception as exc:
            last_err = exc
            if attempt < retries - 1:
                await asyncio.sleep(1.5 * (2 ** attempt))
    raise last_err  # type: ignore[misc]


async def _update_project_state(
    project_id: str,
    status: str,
    progress: float,
    stage: str,
    error_message: Optional[str] = None,
    extra_fields: Optional[Dict[str, Any]] = None,
) -> None:
    now = utc_now()
    with db_session() as conn:
        fields = {
            "status": status,
            "progress": round(progress, 1),
            "current_stage": stage,
            "error_message": error_message,
            "updated_at": now,
        }
        if extra_fields:
            fields.update(extra_fields)
        set_clause = ", ".join(f"{k} = ?" for k in fields.keys())
        vals = list(fields.values()) + [project_id]
        conn.execute(f"UPDATE projects SET {set_clause} WHERE id = ?", vals)

    await ws_manager.broadcast(
        project_id,
        {
            "project_id": project_id,
            "status": status,
            "progress": round(progress, 1),
            "stage": stage,
            "error": error_message,
            "timestamp": now,
        },
    )


async def run_translation_pipeline(
    project_id: str, mode: str = "full", target_language: Optional[str] = None
) -> None:
    storage = get_storage()
    work_dir = settings.DATA_DIR / "work" / project_id
    work_dir.mkdir(parents=True, exist_ok=True)
    job_id = str(uuid.uuid4())

    with db_session() as conn:
        conn.execute(
            "INSERT INTO job_history (id, project_id, job_type, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (job_id, project_id, mode, "queued", utc_now()),
        )

    async with _job_semaphore:
        try:
            with db_session() as conn:
                row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
                if not row:
                    return
                project = row_to_project(row)

            if not project.get("source_storage_key"):
                raise RuntimeError("No source video attached to this project.")

            source_video = work_dir / (project.get("original_filename") or "source.mp4")
            if not source_video.exists():
                await _update_project_state(project_id, "processing", 5.0, "preparing_media")
                storage.materialize_to_local(project["source_storage_key"], source_video)

            meta = await asyncio.to_thread(probe_media, source_video)
            total_duration = meta["duration"]
            await _update_project_state(
                project_id,
                "processing",
                10.0,
                "probed_media",
                extra_fields={
                    "duration_seconds": total_duration,
                    "width": meta["width"],
                    "height": meta["height"],
                    "fps": meta["fps"],
                },
            )

            # 1. Speech-to-Text + Diarization (segmented for >1hr videos)
            if mode in ("full", "transcribe_only"):
                await _update_project_state(project_id, "processing", 15.0, "extracting_audio_segments")
                chunks = await asyncio.to_thread(
                    extract_audio_segments,
                    source_video,
                    work_dir / "stt_chunks",
                    total_duration,
                    settings.SEGMENT_DURATION_SECONDS,
                )
                stt = get_stt_provider(project["stt_provider"])
                all_segments = []
                detected_lang = project["source_language"]
                for idx, (chunk_path, offset_start, _) in enumerate(chunks):
                    pct = 20.0 + (idx / max(1, len(chunks))) * 25.0
                    await _update_project_state(
                        project_id,
                        "processing",
                        pct,
                        f"transcribing_segment_{idx + 1}_of_{len(chunks)}",
                    )
                    res = await _retry(lambda p=chunk_path: stt.transcribe(p, project["source_language"]))
                    if idx == 0 and res.detected_language:
                        detected_lang = res.detected_language
                    for seg in res.segments:
                        all_segments.append(
                            {
                                "id": str(uuid.uuid4()),
                                "speaker_id": seg.speaker_id,
                                "start_time": round(seg.start_time + offset_start, 3),
                                "end_time": round(seg.end_time + offset_start, 3),
                                "original_text": seg.text,
                            }
                        )

                speakers = sorted({s["speaker_id"] for s in all_segments}) or ["SPEAKER_00"]
                tts_voices = get_tts_provider(project["tts_provider"]).list_voices()
                existing_maps = {m["speaker_id"]: m for m in project.get("speaker_mappings", [])}
                new_maps = []
                for s_idx, spk in enumerate(speakers):
                    if spk in existing_maps:
                        new_maps.append(existing_maps[spk])
                    else:
                        default_voice = tts_voices[s_idx % len(tts_voices)]["voice_id"] if tts_voices else "alloy"
                        new_maps.append(
                            {
                                "speaker_id": spk,
                                "display_name": f"Speaker {s_idx + 1}",
                                "voice_id": default_voice,
                                "voice_source": "standard",
                                "provider": project["tts_provider"],
                                "speed": 1.0,
                                "pitch": 0.0,
                                "volume": 1.0,
                            }
                        )

                with db_session() as conn:
                    conn.execute("DELETE FROM transcript_segments WHERE project_id = ?", (project_id,))
                    for idx, s in enumerate(all_segments):
                        conn.execute(
                            """
                            INSERT INTO transcript_segments
                            (id, project_id, segment_index, speaker_id, start_time, end_time, original_text, translations)
                            VALUES (?, ?, ?, ?, ?, ?, ?, '{}')
                            """,
                            (
                                s["id"],
                                project_id,
                                idx,
                                s["speaker_id"],
                                s["start_time"],
                                s["end_time"],
                                s["original_text"],
                            ),
                        )
                    conn.execute(
                        "UPDATE projects SET detected_language = ?, speaker_mappings = ?, updated_at = ? WHERE id = ?",
                        (detected_lang, json.dumps(new_maps), utc_now(), project_id),
                    )

            # Reload segments & project
            with db_session() as conn:
                project = row_to_project(
                    conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
                )
                seg_rows = conn.execute(
                    "SELECT * FROM transcript_segments WHERE project_id = ? ORDER BY segment_index ASC",
                    (project_id,),
                ).fetchall()
                segments = [row_to_segment(r) for r in seg_rows]

            target_langs = [target_language] if target_language else (project["target_languages"] or ["en"])
            src_lang = project.get("detected_language") or project.get("source_language") or "auto"

            # 2. Translation
            if mode in ("full", "translate_only"):
                translator = get_translation_provider(project["translation_provider"])
                batch_size = 40
                for l_idx, t_lang in enumerate(target_langs):
                    await _update_project_state(
                        project_id,
                        "processing",
                        50.0 + (l_idx / max(1, len(target_langs))) * 15.0,
                        f"translating_{t_lang}",
                    )
                    for b_start in range(0, len(segments), batch_size):
                        batch = segments[b_start : b_start + batch_size]
                        translated_texts = await _retry(
                            lambda b=batch, tl=t_lang: translator.translate_segments(b, src_lang, tl)
                        )
                        with db_session() as conn:
                            for seg, txt in zip(batch, translated_texts):
                                seg["translations"][t_lang] = txt
                                conn.execute(
                                    "UPDATE transcript_segments SET translations = ? WHERE id = ?",
                                    (json.dumps(seg["translations"], ensure_ascii=False), seg["id"]),
                                )

            # 3. AI Voice Dubbing + Synchronization
            if mode in ("full", "dub_only"):
                tts = get_tts_provider(project["tts_provider"])
                speaker_map = {m["speaker_id"]: m for m in project.get("speaker_mappings", [])}
                dubbed_outputs = dict(project.get("dubbed_outputs", {}))

                for l_idx, t_lang in enumerate(target_langs):
                    lang_dir = work_dir / f"dub_{t_lang}"
                    lang_dir.mkdir(parents=True, exist_ok=True)
                    seg_audio_items: List[Dict[str, Any]] = []

                    for s_idx, seg in enumerate(segments):
                        pct = 68.0 + (s_idx / max(1, len(segments))) * 22.0
                        if s_idx % 5 == 0:
                            await _update_project_state(
                                project_id,
                                "processing",
                                pct,
                                f"synthesizing_{t_lang}_{s_idx + 1}_of_{len(segments)}",
                            )
                        text = (seg["translations"].get(t_lang) or "").strip()
                        if not text:
                            continue

                        spk_cfg = speaker_map.get(seg["speaker_id"], {})
                        voice_source = seg.get("voice_source") or spk_cfg.get("voice_source", "standard")
                        voice_id = seg.get("voice_id") or spk_cfg.get("voice_id", "alloy")
                        speed = float(seg.get("speed") or spk_cfg.get("speed", 1.0))
                        pitch = float(seg.get("pitch") or spk_cfg.get("pitch", 0.0))
                        volume = float(seg.get("volume") or spk_cfg.get("volume", 1.0))

                        raw_audio = lang_dir / f"seg_{s_idx:05d}_raw.mp3"
                        fx_audio = lang_dir / f"seg_{s_idx:05d}_fx.wav"

                        if voice_source == "cloned":
                            with db_session() as conn:
                                v_row = conn.execute(
                                    "SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)
                                ).fetchone()
                            if not v_row:
                                raise RuntimeError(f"Assigned cloned voice {voice_id} not found.")
                            cloned = row_to_voice(v_row)
                            clone_provider = get_voice_clone_provider(cloned["provider"])
                            await _retry(
                                lambda cp=clone_provider, cv=cloned, tx=text, tl=t_lang, ra=raw_audio, sp=speed: cp.synthesize_cloned(
                                    provider_voice_id=cv["provider_voice_id"],
                                    text=tx,
                                    language=tl,
                                    output_path=ra,
                                    speed=sp,
                                )
                            )
                        else:
                            await _retry(
                                lambda tx=text, vid=voice_id, tl=t_lang, ra=raw_audio, sp=speed, pt=pitch: tts.synthesize(
                                    text=tx,
                                    voice_id=vid,
                                    language=tl,
                                    output_path=ra,
                                    speed=sp,
                                    pitch=pt,
                                )
                            )

                        slot_dur = max(0.3, float(seg["end_time"]) - float(seg["start_time"]))
                        await asyncio.to_thread(
                            apply_audio_fx,
                            raw_audio,
                            fx_audio,
                            1.0,
                            pitch,
                            volume,
                            slot_dur,
                        )
                        seg_audio_items.append(
                            {"start_time": seg["start_time"], "audio_path": fx_audio}
                        )

                    await _update_project_state(project_id, "processing", 92.0, f"mixing_audio_{t_lang}")
                    mixed_wav = lang_dir / f"dubbed_{t_lang}.wav"
                    await asyncio.to_thread(
                        build_dubbed_audio_track, total_duration, seg_audio_items, mixed_wav
                    )
                    dub_key = f"projects/{project_id}/dubbed_{t_lang}.wav"
                    storage.put_file(mixed_wav, dub_key)

                    # Optional Lip-Sync
                    if project.get("lipsync_enabled"):
                        ls_provider = get_lipsync_provider(project.get("lipsync_provider"))
                        if ls_provider:
                            await _update_project_state(
                                project_id, "processing", 96.0, f"lipsync_{t_lang}"
                            )
                            ls_out = lang_dir / f"lipsync_{t_lang}.mp4"
                            await ls_provider.sync_lips(source_video, mixed_wav, ls_out)
                            ls_key = f"projects/{project_id}/lipsync_{t_lang}.mp4"
                            storage.put_file(ls_out, ls_key)
                            dubbed_outputs[f"{t_lang}_lipsync"] = ls_key

                    dubbed_outputs[t_lang] = dub_key

                with db_session() as conn:
                    conn.execute(
                        "UPDATE projects SET dubbed_outputs = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(dubbed_outputs), utc_now(), project_id),
                    )

            with db_session() as conn:
                conn.execute(
                    "UPDATE job_history SET status = 'completed', finished_at = ? WHERE id = ?",
                    (utc_now(), job_id),
                )
            await _update_project_state(project_id, "completed", 100.0, "completed")

        except Exception as exc:
            err_msg = str(exc) or traceback.format_exc(limit=3)
            with db_session() as conn:
                conn.execute(
                    "UPDATE job_history SET status = 'failed', error_message = ?, finished_at = ? WHERE id = ?",
                    (err_msg, utc_now(), job_id),
                )
            await _update_project_state(project_id, "failed", 0.0, "error", error_message=err_msg)


def enqueue_project_job(
    project_id: str, mode: str = "full", target_language: Optional[str] = None
) -> None:
    existing = _active_tasks.get(project_id)
    if existing and not existing.done():
        raise RuntimeError("A processing job is already running for this project.")
    task = asyncio.create_task(run_translation_pipeline(project_id, mode, target_language))
    _active_tasks[project_id] = task
