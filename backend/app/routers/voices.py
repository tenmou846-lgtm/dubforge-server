import json
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from app.config import settings
from app.db import db_session, row_to_voice, utc_now
from app.models import (
    StandardVoicePreviewRequest,
    VoiceFolderCreate,
    VoiceGenerateRequest,
    VoiceUpdateRequest,
)
from app.providers.base import ProviderConfigurationError, ProviderExecutionError
from app.providers.registry import (
    get_tts_provider,
    get_voice_clone_provider,
)
from app.services.audio_analysis import analyze_voice_sample
from app.services.ffmpeg_pipeline import apply_audio_fx
from app.storage import get_storage

router = APIRouter(prefix="/api/voices", tags=["voices"])


@router.get("/standard")
def list_standard_voices(provider: Optional[str] = None):
    tts = get_tts_provider(provider)
    return {"provider": tts.name, "voices": tts.list_voices()}


@router.post("/standard/preview")
async def preview_standard_voice(req: StandardVoicePreviewRequest):
    tts = get_tts_provider(req.provider)
    out_dir = settings.DATA_DIR / "previews"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f"{uuid.uuid4()}_raw.mp3"
    fx_path = out_dir / f"{uuid.uuid4()}.wav"
    try:
        await tts.synthesize(
            text=req.text,
            voice_id=req.voice_id,
            language=req.language,
            output_path=raw_path,
            speed=req.speed,
            pitch=req.pitch,
        )
        apply_audio_fx(raw_path, fx_path, 1.0, req.pitch, req.volume)
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return FileResponse(fx_path, media_type="audio/wav", filename="preview.wav")


@router.get("/folders")
def list_folders():
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM voice_folders ORDER BY name ASC").fetchall()
    return {"folders": [dict(r) for r in rows]}


@router.post("/folders")
def create_folder(req: VoiceFolderCreate):
    fid = str(uuid.uuid4())
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            "INSERT INTO voice_folders (id, name, created_at) VALUES (?, ?, ?)",
            (fid, req.name.strip(), now),
        )
    return {"id": fid, "name": req.name.strip(), "created_at": now}


@router.delete("/folders/{folder_id}")
def delete_folder(folder_id: str):
    with db_session() as conn:
        conn.execute("DELETE FROM voice_folders WHERE id = ?", (folder_id,))
    return {"deleted": True}


@router.post("/analyze")
async def analyze_sample(file: UploadFile = File(...)):
    tmp_dir = settings.DATA_DIR / "tmp_analysis"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / f"{uuid.uuid4()}_{Path(file.filename or 'sample.wav').name}"
    try:
        tmp_path.write_bytes(await file.read())
        report = analyze_voice_sample(tmp_path)
        return report
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Audio analysis failed: {exc}")
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@router.post("/clone")
async def clone_voice(
    name: str = Form(...),
    description: str = Form(""),
    language_tags: str = Form("[]"),
    folder_id: Optional[str] = Form(None),
    provider: Optional[str] = Form(None),
    consent_attested: bool = Form(False),
    file: UploadFile = File(...),
):
    if not consent_attested:
        raise HTTPException(
            status_code=400,
            detail="Permission & anti-impersonation attestation is required before cloning a voice.",
        )

    voice_id = str(uuid.uuid4())
    safe_name = Path(file.filename or "sample.wav").name.replace(" ", "_")
    local_dir = settings.DATA_DIR / "voice_samples" / voice_id
    local_dir.mkdir(parents=True, exist_ok=True)
    sample_path = local_dir / safe_name
    sample_path.write_bytes(await file.read())

    try:
        quality_report = analyze_voice_sample(sample_path)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid voice audio sample: {exc}")

    clone_provider = get_voice_clone_provider(provider)
    try:
        provider_voice_id = await clone_provider.create_voice_model(
            name=name.strip(),
            description=description.strip(),
            sample_paths=[sample_path],
        )
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    storage = get_storage()
    sample_key = f"voices/{voice_id}/{safe_name}"
    storage.put_file(sample_path, sample_key)

    try:
        tags: List[str] = json.loads(language_tags) if language_tags else []
    except Exception:
        tags = [t.strip() for t in language_tags.split(",") if t.strip()]

    now = utc_now()
    backup_meta = {
        "name": name.strip(),
        "description": description.strip(),
        "provider": clone_provider.name,
        "provider_voice_id": provider_voice_id,
        "language_tags": tags,
        "sample_storage_key": sample_key,
        "created_at": now,
    }

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO cloned_voices (
                id, owner_id, folder_id, name, description, language_tags,
                provider, provider_voice_id, sample_storage_key, sample_duration,
                quality_score, quality_report, consent_attested, consent_timestamp,
                backup_metadata, created_at, updated_at
            ) VALUES (?, 'default_user', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
            """,
            (
                voice_id,
                folder_id or None,
                name.strip(),
                description.strip(),
                json.dumps(tags),
                clone_provider.name,
                provider_voice_id,
                sample_key,
                quality_report["duration_seconds"],
                quality_report["quality_score"],
                json.dumps(quality_report),
                now,
                json.dumps(backup_meta),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
    return row_to_voice(row)


@router.get("/cloned")
def list_cloned_voices(folder_id: Optional[str] = None):
    with db_session() as conn:
        if folder_id:
            rows = conn.execute(
                "SELECT * FROM cloned_voices WHERE folder_id = ? ORDER BY created_at DESC",
                (folder_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM cloned_voices ORDER BY created_at DESC").fetchall()
    return {"voices": [row_to_voice(r) for r in rows]}


@router.patch("/cloned/{voice_id}")
def update_cloned_voice(voice_id: str, req: VoiceUpdateRequest):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cloned voice not found.")
        updates = {}
        if req.name is not None:
            updates["name"] = req.name.strip()
        if req.description is not None:
            updates["description"] = req.description.strip()
        if req.language_tags is not None:
            updates["language_tags"] = json.dumps(req.language_tags)
        if req.folder_id is not None:
            updates["folder_id"] = req.folder_id or None
        if updates:
            updates["updated_at"] = utc_now()
            clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE cloned_voices SET {clause} WHERE id = ?", list(updates.values()) + [voice_id])
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
    return row_to_voice(row)


@router.delete("/cloned/{voice_id}")
async def delete_cloned_voice(voice_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Cloned voice not found.")
        voice = row_to_voice(row)
        conn.execute("DELETE FROM cloned_voices WHERE id = ?", (voice_id,))

    try:
        provider = get_voice_clone_provider(voice["provider"])
        await provider.delete_voice_model(voice["provider_voice_id"])
    except Exception:
        pass
    get_storage().delete_object(voice["sample_storage_key"])
    return {"deleted": True, "voice_id": voice_id}


@router.get("/cloned/{voice_id}/sample")
def get_cloned_voice_sample(voice_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Cloned voice not found.")
    storage = get_storage()
    p = storage.get_local_path_if_available(row["sample_storage_key"])
    if not p:
        p = settings.DATA_DIR / "cache" / f"voice_{voice_id}_sample.wav"
        storage.materialize_to_local(row["sample_storage_key"], p)
    return FileResponse(p)


@router.get("/cloned/{voice_id}/backup")
def backup_cloned_voice(voice_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Cloned voice not found.")
    voice = row_to_voice(row)
    return JSONResponse(
        content=voice,
        headers={"Content-Disposition": f'attachment; filename="voice_backup_{voice_id}.json"'},
    )


@router.post("/cloned/{voice_id}/generate")
async def generate_with_cloned_voice(voice_id: str, req: VoiceGenerateRequest):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM cloned_voices WHERE id = ?", (voice_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Cloned voice not found.")
    voice = row_to_voice(row)

    clone_provider = get_voice_clone_provider(req.provider or voice["provider"])
    out_dir = settings.DATA_DIR / "voice_gen"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_out = out_dir / f"{uuid.uuid4()}_raw.mp3"
    final_out = out_dir / f"{uuid.uuid4()}.{req.output_format}"

    try:
        await clone_provider.synthesize_cloned(
            provider_voice_id=voice["provider_voice_id"],
            text=req.text,
            language=req.language,
            output_path=raw_out,
            stability=req.stability,
            expressiveness=req.expressiveness,
            emotion=req.emotion,
            speed=req.speed,
        )
        apply_audio_fx(raw_out, final_out, 1.0, req.pitch, req.volume)
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ProviderExecutionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    mime = "audio/mpeg" if req.output_format == "mp3" else ("audio/wav" if req.output_format == "wav" else "audio/aac")
    return FileResponse(final_out, media_type=mime, filename=f"{voice['name']}.{req.output_format}")
