import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Generator, List, Optional

from app.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Generator[sqlite3.Connection, None, None]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS uploads (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                total_size INTEGER NOT NULL,
                chunk_size INTEGER NOT NULL,
                total_chunks INTEGER NOT NULL,
                received_chunks TEXT NOT NULL DEFAULT '[]',
                purpose TEXT NOT NULL DEFAULT 'video',
                content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
                storage_key TEXT,
                s3_upload_id TEXT,
                status TEXT NOT NULL DEFAULT 'in_progress',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                original_filename TEXT,
                source_storage_key TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                progress REAL NOT NULL DEFAULT 0.0,
                current_stage TEXT NOT NULL DEFAULT 'created',
                error_message TEXT,
                duration_seconds REAL DEFAULT 0.0,
                width INTEGER DEFAULT 0,
                height INTEGER DEFAULT 0,
                fps REAL DEFAULT 0.0,
                source_language TEXT NOT NULL DEFAULT 'auto',
                detected_language TEXT,
                target_languages TEXT NOT NULL DEFAULT '["en"]',
                stt_provider TEXT NOT NULL,
                translation_provider TEXT NOT NULL,
                tts_provider TEXT NOT NULL,
                lipsync_enabled INTEGER NOT NULL DEFAULT 0,
                lipsync_provider TEXT NOT NULL DEFAULT 'none',
                subtitle_style TEXT NOT NULL,
                speaker_mappings TEXT NOT NULL DEFAULT '[]',
                dubbed_outputs TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transcript_segments (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                segment_index INTEGER NOT NULL,
                speaker_id TEXT NOT NULL DEFAULT 'SPEAKER_00',
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                original_text TEXT NOT NULL DEFAULT '',
                translations TEXT NOT NULL DEFAULT '{}',
                voice_id TEXT,
                voice_source TEXT NOT NULL DEFAULT 'standard',
                speed REAL NOT NULL DEFAULT 1.0,
                pitch REAL NOT NULL DEFAULT 0.0,
                volume REAL NOT NULL DEFAULT 1.0,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_segments_project
                ON transcript_segments(project_id, segment_index);

            CREATE TABLE IF NOT EXISTS exports (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                export_type TEXT NOT NULL,
                target_language TEXT NOT NULL,
                resolution TEXT NOT NULL,
                format TEXT NOT NULL,
                storage_key TEXT,
                file_size INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS voice_folders (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cloned_voices (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL DEFAULT 'default_user',
                folder_id TEXT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                language_tags TEXT NOT NULL DEFAULT '[]',
                provider TEXT NOT NULL,
                provider_voice_id TEXT NOT NULL,
                sample_storage_key TEXT NOT NULL,
                sample_duration REAL DEFAULT 0.0,
                quality_score REAL DEFAULT 0.0,
                quality_report TEXT NOT NULL DEFAULT '{}',
                consent_attested INTEGER NOT NULL DEFAULT 0,
                consent_timestamp TEXT,
                backup_metadata TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (folder_id) REFERENCES voice_folders(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS job_history (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                job_type TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '{}',
                error_message TEXT,
                created_at TEXT NOT NULL,
                finished_at TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );
            """
        )


def row_to_project(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["target_languages"] = json.loads(d["target_languages"] or "[]")
    d["subtitle_style"] = json.loads(d["subtitle_style"] or "{}")
    d["speaker_mappings"] = json.loads(d["speaker_mappings"] or "[]")
    d["dubbed_outputs"] = json.loads(d["dubbed_outputs"] or "{}")
    d["lipsync_enabled"] = bool(d["lipsync_enabled"])
    return d


def row_to_segment(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["translations"] = json.loads(d["translations"] or "{}")
    return d


def row_to_voice(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["language_tags"] = json.loads(d["language_tags"] or "[]")
    d["quality_report"] = json.loads(d["quality_report"] or "{}")
    d["backup_metadata"] = json.loads(d["backup_metadata"] or "{}")
    d["consent_attested"] = bool(d["consent_attested"])
    return d
