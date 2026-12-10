import json
import math
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.config import settings
from app.db import db_session, utc_now
from app.models import UploadInitRequest
from app.storage import get_storage

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.post("/init")
def init_upload(req: UploadInitRequest):
    if req.total_size <= 0:
        raise HTTPException(status_code=400, detail="total_size must be positive.")

    chunk_size = req.chunk_size or settings.CHUNK_SIZE_BYTES
    chunk_size = max(256 * 1024, min(64 * 1024 * 1024, chunk_size))
    total_chunks = max(1, math.ceil(req.total_size / chunk_size))

    upload_id = str(uuid.uuid4())
    safe_name = Path(req.filename).name.replace(" ", "_")
    storage_key = f"uploads/{req.purpose}/{upload_id}/{safe_name}"

    storage = get_storage()
    provider_upload_id = storage.init_multipart(
        upload_id, storage_key, req.content_type or "application/octet-stream"
    )
    now = utc_now()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO uploads
            (id, filename, total_size, chunk_size, total_chunks, received_chunks, purpose, content_type, storage_key, s3_upload_id, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, '[]', ?, ?, ?, ?, 'in_progress', ?, ?)
            """,
            (
                upload_id,
                safe_name,
                req.total_size,
                chunk_size,
                total_chunks,
                req.purpose,
                req.content_type or "application/octet-stream",
                storage_key,
                provider_upload_id,
                now,
                now,
            ),
        )
    return {
        "upload_id": upload_id,
        "chunk_size": chunk_size,
        "total_chunks": total_chunks,
        "storage_key": storage_key,
    }


@router.get("/{upload_id}/status")
def get_upload_status(upload_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    return {
        "upload_id": row["id"],
        "filename": row["filename"],
        "total_size": row["total_size"],
        "chunk_size": row["chunk_size"],
        "total_chunks": row["total_chunks"],
        "received_chunks": json.loads(row["received_chunks"] or "[]"),
        "status": row["status"],
        "storage_key": row["storage_key"],
    }


@router.put("/{upload_id}/chunk/{part_number}")
async def upload_chunk(upload_id: str, part_number: int, request: Request):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    if row["status"] == "completed":
        raise HTTPException(status_code=409, detail="Upload already completed.")
    if part_number < 1 or part_number > row["total_chunks"]:
        raise HTTPException(status_code=400, detail="Invalid part_number.")

    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail="Empty chunk payload.")

    storage = get_storage()
    etag = storage.upload_part(
        upload_id=upload_id,
        key=row["storage_key"],
        part_number=part_number,
        data=data,
        provider_upload_id=row["s3_upload_id"],
    )
    received = set(json.loads(row["received_chunks"] or "[]"))
    received.add(part_number)
    with db_session() as conn:
        conn.execute(
            "UPDATE uploads SET received_chunks = ?, updated_at = ? WHERE id = ?",
            (json.dumps(sorted(received)), utc_now(), upload_id),
        )
    return {"part_number": part_number, "etag": etag, "received_count": len(received)}


@router.post("/{upload_id}/complete")
def complete_upload(upload_id: str):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload session not found.")
    if row["status"] == "completed":
        return {
            "upload_id": upload_id,
            "storage_key": row["storage_key"],
            "filename": row["filename"],
            "size_bytes": row["total_size"],
            "status": "completed",
        }

    received = sorted(json.loads(row["received_chunks"] or "[]"))
    if len(received) < row["total_chunks"]:
        missing = sorted(set(range(1, row["total_chunks"] + 1)) - set(received))
        raise HTTPException(
            status_code=400,
            detail=f"Upload incomplete; missing chunks: {missing[:10]}",
        )

    storage = get_storage()
    final_size = storage.complete_multipart(
        upload_id=upload_id,
        key=row["storage_key"],
        total_parts=row["total_chunks"],
        provider_upload_id=row["s3_upload_id"],
    )
    with db_session() as conn:
        conn.execute(
            "UPDATE uploads SET status = 'completed', total_size = ?, updated_at = ? WHERE id = ?",
            (final_size, utc_now(), upload_id),
        )
    return {
        "upload_id": upload_id,
        "storage_key": row["storage_key"],
        "filename": row["filename"],
        "size_bytes": final_size,
        "status": "completed",
    }
