import asyncio
import json
import mimetypes
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse

from app.config import settings
from app.db import db_session, row_to_project, row_to_segment, utc_now
from app.models import (
    ExportRequest,
    ProcessRequest,
    ProjectCreate,
    ProjectUpdate,
    SubtitleStyle,
    TranscriptSegmentUpdate,
)
from app.services.ffmpeg_pipeline import export_video, probe_media
from app.services.subtitles import (
    segments_to_ass,
    segments_to_srt,
    segments_to_txt,
    segments_to_vtt,
)
from app.services.worker import enqueue_project_job
from app.storage import get_storage

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _stream_file_range(file_path: Path, request: Request, media_type: str, download_name: Optional[str] = None):
    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")
    headers = {"Accept-Ranges": "bytes"}
    if download_name:
        headers["Content-Disposition"] = f'attachment; filename="{download_name}"'

    if not range_header:
        return FileResponse(file_path, media_type=media_type, headers=headers)

    try:
        unit, _, rng = range_header.partition("=")
        if unit.strip().lower() != "bytes":
            raise ValueError()
        start_s, _, end_s = rng.partition("-")
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else file_size - 1
        end = min(end, file_size - 1)
        if start < 0 or start > end:
            raise ValueError()
    except ValueError:
        raise HTTPException(status_code=416, detail="Invalid Range header")

    chunk_len = end - start + 1

    def iter_bytes():
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(1024 * 1024, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    headers["Content-Length"] = str(chunk_len)
    return StreamingResponse(iter_bytes(), status_code=206, media_type=media_type, headers=headers)


@router.get("")
def list_projects():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
    return {"projects": [row_to_project(r) for r in rows]}


@router.post("")
def create_project(req: ProjectCreate):
    storage_key = req.source_storage_key
    orig_name = req.original_filename
    if req.upload_id:
        with db_session() as conn:
            up = conn.execute("SELECT * FROM uploads WHERE id = ?", (req.upload_id,)).fetchone()
        if not up or up["status"] != "completed":
            raise HTTPException(status_code=400, detail="Completed upload_id not found.")
        storage_key = up["storage_key"]
        orig_name = up["filename"]

    duration = 0.0
    width = 0
    height = 0
    fps = 0.0
    if storage_key:
        storage = get_storage()
        local_src = storage.get_local_path_if_available(storage_key)
        if local_src and local_src.exists():
            try:
                meta = probe_media(local_src)
                duration = meta["duration"]
                width = meta["width"]
                height = meta["height"]
                fps = meta["fps"]
            except Exception:
                pass

    project_id = str(uuid.uuid4())
    now = utc_now()
    default_style = SubtitleStyle().model_dump()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, title, original_filename, source_storage_key, status, progress,
                current_stage, duration_seconds, width, height, fps,
                source_language, target_languages, stt_provider, translation_provider,
                tts_provider, lipsync_enabled, lipsync_provider, subtitle_style,
                speaker_mappings, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'draft', 0.0, 'ready', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?)
            """,
            (
                project_id,
                req.title,
                orig_name,
                storage_key,
                duration,
                width,
                height,
                fps,
                req.source_language,
                json.dumps(req.target_languages),
                req.stt_provider or settings.DEFAULT_STT_PROVIDER,
                req.translation_provider or settings.DEFAULT_TRANSLATION_PROVIDER,
                req.tts_provider or settings.DEFAULT_TTS_PROVIDER,
                1 if req.lipsync_enabled else 0,
                req.lipsync_provider or settings.DEFAULT_LIPSYNC_PROVIDER,
                json.dumps(default_style),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return row_to_project(row)


@router.get("/history/all")
def list_history():
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT j.*, p.title AS project_title, p.source_language, p.target_languages
            FROM job_history j
            JOIN projects p ON p.id = j.project_id
            ORDER BY j.created_at DESC
            LIMIT 200
            """
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["target_languages"] = json.loads(d.get("target_languages") or "[]")
        items.append(d)
    return {"history": items}


@router.get("/{project_id}")
def get_project(project_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found.")
        segs = conn.execute(
            "SELECT * FROM transcript_segments WHERE project_id = ? ORDER BY segment_index ASC",
            (project_id,),
        ).fetchall()
        exps = conn.execute(
            "SELECT * FROM exports WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    proj = row_to_project(row)
    proj["segments"] = [row_to_segment(s) for s in segs]
    proj["exports"] = [dict(e) for e in exps]
    return proj


@router.patch("/{project_id}")
def update_project(project_id: str, req: ProjectUpdate):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found.")
        updates = {}
        if req.title is not None:
            updates["title"] = req.title
        if req.source_language is not None:
            updates["source_language"] = req.source_language
        if req.target_languages is not None:
            updates["target_languages"] = json.dumps(req.target_languages)
        if req.stt_provider is not None:
            updates["stt_provider"] = req.stt_provider
        if req.translation_provider is not None:
            updates["translation_provider"] = req.translation_provider
        if req.tts_provider is not None:
            updates["tts_provider"] = req.tts_provider
        if req.lipsync_enabled is not None:
            updates["lipsync_enabled"] = 1 if req.lipsync_enabled else 0
        if req.lipsync_provider is not None:
            updates["lipsync_provider"] = req.lipsync_provider
        if req.subtitle_style is not None:
            updates["subtitle_style"] = json.dumps(req.subtitle_style.model_dump())
        if req.speaker_mappings is not None:
            updates["speaker_mappings"] = json.dumps([m.model_dump() for m in req.speaker_mappings])
        if updates:
            updates["updated_at"] = utc_now()
            clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE projects SET {clause} WHERE id = ?", list(updates.values()) + [project_id])
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return row_to_project(row)


@router.delete("/{project_id}")
def delete_project(project_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found.")
        proj = row_to_project(row)
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    storage = get_storage()
    if proj.get("source_storage_key"):
        storage.delete_object(proj["source_storage_key"])
    for key in (proj.get("dubbed_outputs") or {}).values():
        storage.delete_object(key)
    return {"deleted": True, "project_id": project_id}


@router.post("/{project_id}/process")
async def process_project(project_id: str, req: ProcessRequest):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        enqueue_project_job(project_id, mode=req.mode, target_language=req.target_language)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"queued": True, "project_id": project_id, "mode": req.mode}


@router.get("/{project_id}/media")
def stream_source_media(project_id: str, request: Request):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row or not row["source_storage_key"]:
        raise HTTPException(status_code=404, detail="Source media not found.")
    storage = get_storage()
    local_path = storage.get_local_path_if_available(row["source_storage_key"])
    if not local_path:
        dest = settings.DATA_DIR / "cache" / f"{project_id}_{row['original_filename'] or 'video.mp4'}"
        if not dest.exists():
            storage.materialize_to_local(row["source_storage_key"], dest)
        local_path = dest
    mime, _ = mimetypes.guess_type(str(local_path))
    return _stream_file_range(local_path, request, mime or "video/mp4")


@router.get("/{project_id}/dubbed-audio/{lang}")
def stream_dubbed_audio(project_id: str, lang: str, request: Request):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Project not found.")
    proj = row_to_project(row)
    key = (proj.get("dubbed_outputs") or {}).get(lang)
    if not key:
        raise HTTPException(status_code=404, detail=f"No dubbed audio available for '{lang}'.")
    storage = get_storage()
    local_path = storage.get_local_path_if_available(key)
    if not local_path:
        dest = settings.DATA_DIR / "cache" / f"{project_id}_dub_{lang}.wav"
        if not dest.exists():
            storage.materialize_to_local(key, dest)
        local_path = dest
    return _stream_file_range(local_path, request, "audio/wav")


@router.patch("/{project_id}/segments/{segment_id}")
def update_segment(project_id: str, segment_id: str, req: TranscriptSegmentUpdate):
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM transcript_segments WHERE id = ? AND project_id = ?",
            (segment_id, project_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Segment not found.")
        updates = {}
        if req.speaker_id is not None:
            updates["speaker_id"] = req.speaker_id
        if req.start_time is not None:
            updates["start_time"] = req.start_time
        if req.end_time is not None:
            updates["end_time"] = req.end_time
        if req.original_text is not None:
            updates["original_text"] = req.original_text
        if req.translations is not None:
            existing = json.loads(row["translations"] or "{}")
            existing.update(req.translations)
            updates["translations"] = json.dumps(existing, ensure_ascii=False)
        if req.voice_id is not None:
            updates["voice_id"] = req.voice_id
        if req.voice_source is not None:
            updates["voice_source"] = req.voice_source
        if req.speed is not None:
            updates["speed"] = req.speed
        if req.pitch is not None:
            updates["pitch"] = req.pitch
        if req.volume is not None:
            updates["volume"] = req.volume
        if updates:
            clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(
                f"UPDATE transcript_segments SET {clause} WHERE id = ?",
                list(updates.values()) + [segment_id],
            )
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (utc_now(), project_id))
        updated = conn.execute("SELECT * FROM transcript_segments WHERE id = ?", (segment_id,)).fetchone()
    return row_to_segment(updated)


@router.get("/{project_id}/subtitles/{lang}.{ext}")
def download_subtitles(project_id: str, lang: str, ext: str):
    ext = ext.lower()
    if ext not in ("srt", "vtt", "txt"):
        raise HTTPException(status_code=400, detail="Unsupported subtitle format. Use srt, vtt, or txt.")
    with db_session() as conn:
        segs = conn.execute(
            "SELECT * FROM transcript_segments WHERE project_id = ? ORDER BY segment_index ASC",
            (project_id,),
        ).fetchall()
    parsed = [row_to_segment(s) for s in segs]
    if ext == "srt":
        body = segments_to_srt(parsed, lang)
        mime = "application/x-subrip"
    elif ext == "vtt":
        body = segments_to_vtt(parsed, lang)
        mime = "text/vtt"
    else:
        body = segments_to_txt(parsed, lang)
        mime = "text/plain"
    return PlainTextResponse(
        content=body,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{project_id}_{lang}.{ext}"'},
    )


@router.post("/{project_id}/export")
async def create_export(project_id: str, req: ExportRequest):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found.")
        segs = conn.execute(
            "SELECT * FROM transcript_segments WHERE project_id = ? ORDER BY segment_index ASC",
            (project_id,),
        ).fetchall()
    proj = row_to_project(row)
    parsed_segs = [row_to_segment(s) for s in segs]
    export_id = str(uuid.uuid4())
    storage = get_storage()
    work_dir = settings.DATA_DIR / "exports" / project_id
    work_dir.mkdir(parents=True, exist_ok=True)

    if req.export_type == "subtitles_only":
        ext = req.format if req.format in ("srt", "vtt", "txt") else "srt"
        out_path = work_dir / f"{export_id}.{ext}"
        content = (
            segments_to_srt(parsed_segs, req.target_language)
            if ext == "srt"
            else (
                segments_to_vtt(parsed_segs, req.target_language)
                if ext == "vtt"
                else segments_to_txt(parsed_segs, req.target_language)
            )
        )
        out_path.write_text(content, encoding="utf-8")
        key = f"exports/{project_id}/{export_id}.{ext}"
        size = storage.put_file(out_path, key)
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO exports (id, project_id, export_type, target_language, resolution, format, storage_key, file_size, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
                """,
                (export_id, project_id, req.export_type, req.target_language, req.resolution, ext, key, size, utc_now()),
            )
        return {"id": export_id, "status": "completed", "format": ext, "file_size": size}

    if not proj.get("source_storage_key"):
        raise HTTPException(status_code=400, detail="Project has no source video.")

    src_video = work_dir / (proj.get("original_filename") or "source.mp4")
    if not src_video.exists():
        storage.materialize_to_local(proj["source_storage_key"], src_video)

    dub_key = (proj.get("dubbed_outputs") or {}).get(req.target_language)
    dub_audio: Optional[Path] = None
    if dub_key:
        dub_audio = work_dir / f"dub_{req.target_language}.wav"
        if not dub_audio.exists():
            storage.materialize_to_local(dub_key, dub_audio)
    elif req.export_type in ("audio_only", "original_with_dub"):
        raise HTTPException(
            status_code=400,
            detail=f"Dubbed audio for '{req.target_language}' has not been generated yet. Run Dubbing first.",
        )

    ass_path: Optional[Path] = None
    if req.export_type == "dub_with_subtitles":
        ass_path = work_dir / f"{export_id}.ass"
        ass_content = segments_to_ass(
            parsed_segs,
            req.target_language,
            proj.get("subtitle_style", {}),
            proj.get("width") or 1920,
            proj.get("height") or 1080,
        )
        ass_path.write_text(ass_content, encoding="utf-8")

    # If original_with_dub, mix original audio ducked + dubbed audio
    if req.export_type == "original_with_dub" and dub_audio:
        from app.services.ffmpeg_pipeline import build_dubbed_audio_track

        mixed_orig = work_dir / f"{export_id}_orig_dub.wav"
        await asyncio.to_thread(
            build_dubbed_audio_track,
            proj.get("duration_seconds") or 10.0,
            [{"start_time": 0.0, "audio_path": dub_audio}],
            mixed_orig,
            src_video,
            0.2,
        )
        dub_audio = mixed_orig

    out_ext = req.format
    if req.export_type == "audio_only" and out_ext not in ("mp3", "wav"):
        out_ext = "mp3"
    elif req.export_type != "audio_only" and out_ext not in ("mp4", "mov", "mkv", "webm"):
        out_ext = "mp4"

    out_path = work_dir / f"{export_id}.{out_ext}"
    try:
        await asyncio.to_thread(
            export_video,
            src_video,
            dub_audio,
            ass_path,
            out_path,
            req.export_type,
            req.resolution,
            out_ext,
            proj.get("fps") or 30.0,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export rendering failed: {exc}")

    key = f"exports/{project_id}/{export_id}.{out_ext}"
    size = storage.put_file(out_path, key)
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO exports (id, project_id, export_type, target_language, resolution, format, storage_key, file_size, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
            """,
            (export_id, project_id, req.export_type, req.target_language, req.resolution, out_ext, key, size, utc_now()),
        )
    return {"id": export_id, "status": "completed", "format": out_ext, "file_size": size}


@router.get("/exports/{export_id}/download")
def download_export(export_id: str, request: Request):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM exports WHERE id = ?", (export_id,)).fetchone()
    if not row or not row["storage_key"]:
        raise HTTPException(status_code=404, detail="Export not found.")
    storage = get_storage()
    local_path = storage.get_local_path_if_available(row["storage_key"])
    if not local_path:
        dest = settings.DATA_DIR / "cache" / f"export_{export_id}.{row['format']}"
        if not dest.exists():
            storage.materialize_to_local(row["storage_key"], dest)
        local_path = dest
    mime, _ = mimetypes.guess_type(str(local_path))
    return _stream_file_range(
        local_path,
        request,
        mime or "application/octet-stream",
        download_name=f"dubforge_{row['target_language']}_{row['resolution']}.{row['format']}",
    )
