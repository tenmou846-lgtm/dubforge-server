# DubForge AI — Video Translation, Dubbing & Voice Cloning Platform

A full-stack, production-structured AI video translation, multi-speaker dubbing, subtitle editing, and voice cloning platform built with **Next.js (TypeScript + Tailwind CSS)**, **Python FastAPI**, **FFmpeg**, and **interchangeable AI providers**.

## Architecture

- **Frontend (`frontend/`)**: Next.js 14 App Router, TypeScript, Tailwind CSS. Dark-mode studio UI with responsive desktop/tablet/mobile layouts, resumable chunked multipart upload client, WebSocket progress listener, synchronized video + subtitle previewer, dual transcript editor, multi-speaker voice mapper, subtitle styler, and AI Voice Cloning Studio.
- **Backend (`backend/`)**: Python FastAPI + asyncio background job queue + WebSocket progress broadcaster + SQLite persistence + pluggable object storage (`LocalObjectStorage` or `S3MultipartStorage`).
- **Video Processing (`backend/app/services/ffmpeg_pipeline.py`)**:
  - Supports MP4, MOV, MKV, AVI, WebM, and any FFmpeg-decodable format.
  - Handles long videos (>1 hour) by splitting audio/video into configurable time segments (`SEGMENT_DURATION_SECONDS`, default 300s), processing segments with automatic retries, preserving resolution/FPS, and concatenating seamlessly.
  - Multi-speaker audio mixing, tempo/pitch alignment, optional ASS styled subtitle burn-in, and multi-resolution export (480p, 720p, 1080p, 4K, Original).
- **Interchangeable AI Providers (`backend/app/providers/`)**:
  - **STT + Diarization**: `openai_whisper`, `deepgram`, `local_whisper`
  - **Translation**: `openai`, `deepl`, `google_translate`
  - **TTS Dubbing**: `openai_tts`, `elevenlabs`, `azure`
  - **Voice Cloning (separate from ordinary TTS)**: `elevenlabs_clone`, `xtts_v2` (self-hosted), `fish_audio`
  - **Lip-Sync (optional)**: `none`, `synclabs`, `wav2lip_selfhosted`
  - *No simulated/fake results*: if a provider key is missing or an upstream API fails, the backend surfaces a clear, actionable error and retries transient failures.

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and configure your server-side API keys for your chosen providers:
   ```bash
   cp .env.example .env
   ```
2. Start the stack:
   ```bash
   docker compose up --build
   ```
3. Open `http://localhost:3000` (Frontend) and `http://localhost:8000/docs` (FastAPI OpenAPI).

## Local Development

### Backend
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Running Backend Tests
```bash
cd backend
python3 -m unittest discover -s tests -v
```
