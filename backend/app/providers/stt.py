import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import List

import httpx

from app.config import settings
from app.providers.base import (
    DiarizedSegment,
    ProviderConfigurationError,
    ProviderExecutionError,
    STTProvider,
    STTResult,
)


class OpenAIWhisperProvider(STTProvider):
    name = "openai_whisper"

    async def transcribe(self, audio_path: Path, source_language: str = "auto") -> STTResult:
        if not settings.OPENAI_API_KEY:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is not configured on the server for OpenAI Whisper STT."
            )
        url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
        data = {
            "model": "whisper-1",
            "response_format": "verbose_json",
            "timestamp_granularities[]": "segment",
        }
        if source_language and source_language != "auto":
            data["language"] = source_language

        async with httpx.AsyncClient(timeout=300.0) as client:
            with open(audio_path, "rb") as f:
                files = {"file": (audio_path.name, f, "audio/wav")}
                resp = await client.post(url, headers=headers, data=data, files=files)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"OpenAI Whisper STT failed ({resp.status_code}): {resp.text[:400]}"
            )
        payload = resp.json()
        detected = payload.get("language") or (source_language if source_language != "auto" else "en")
        segments: List[DiarizedSegment] = []
        for idx, seg in enumerate(payload.get("segments", [])):
            text = (seg.get("text") or "").strip()
            if not text:
                continue
            segments.append(
                DiarizedSegment(
                    speaker_id="SPEAKER_00",
                    start_time=float(seg.get("start", 0.0)),
                    end_time=float(seg.get("end", 0.0)),
                    text=text,
                )
            )
        if not segments and payload.get("text"):
            segments.append(
                DiarizedSegment(
                    speaker_id="SPEAKER_00",
                    start_time=0.0,
                    end_time=float(payload.get("duration", 5.0)),
                    text=payload["text"].strip(),
                )
            )
        return STTResult(detected_language=detected, segments=segments)


class DeepgramProvider(STTProvider):
    name = "deepgram"

    async def transcribe(self, audio_path: Path, source_language: str = "auto") -> STTResult:
        if not settings.DEEPGRAM_API_KEY:
            raise ProviderConfigurationError(
                "DEEPGRAM_API_KEY is not configured on the server for Deepgram STT."
            )
        params = {
            "model": "nova-2",
            "smart_format": "true",
            "diarize": "true",
            "utterances": "true",
        }
        if source_language and source_language != "auto":
            params["language"] = source_language
        else:
            params["detect_language"] = "true"

        headers = {
            "Authorization": f"Token {settings.DEEPGRAM_API_KEY}",
            "Content-Type": "audio/wav",
        }
        audio_bytes = audio_path.read_bytes()
        async with httpx.AsyncClient(timeout=300.0) as client:
            resp = await client.post(
                "https://api.deepgram.com/v1/listen",
                params=params,
                headers=headers,
                content=audio_bytes,
            )
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Deepgram STT failed ({resp.status_code}): {resp.text[:400]}"
            )
        payload = resp.json()
        results = payload.get("results", {})
        channels = results.get("channels", [])
        detected = "en"
        if channels:
            detected = channels[0].get("detected_language") or detected
        utterances = results.get("utterances", [])
        segments: List[DiarizedSegment] = []
        for utt in utterances:
            text = (utt.get("transcript") or "").strip()
            if not text:
                continue
            spk_num = utt.get("speaker", 0)
            segments.append(
                DiarizedSegment(
                    speaker_id=f"SPEAKER_{int(spk_num):02d}",
                    start_time=float(utt.get("start", 0.0)),
                    end_time=float(utt.get("end", 0.0)),
                    text=text,
                )
            )
        return STTResult(detected_language=detected, segments=segments)


class LocalWhisperProvider(STTProvider):
    name = "local_whisper"

    async def transcribe(self, audio_path: Path, source_language: str = "auto") -> STTResult:
        whisper_bin = shutil.which("whisper")
        if not whisper_bin:
            raise ProviderConfigurationError(
                "Local 'whisper' CLI is not installed on the server. Install openai-whisper or switch STT provider."
            )
        out_dir = audio_path.parent
        cmd = [
            whisper_bin,
            str(audio_path),
            "--output_format",
            "json",
            "--output_dir",
            str(out_dir),
        ]
        if source_language and source_language != "auto":
            cmd.extend(["--language", source_language])

        def _run() -> subprocess.CompletedProcess:
            return subprocess.run(cmd, capture_output=True, text=True, check=False)

        proc = await asyncio.to_thread(_run)
        if proc.returncode != 0:
            raise ProviderExecutionError(f"Local whisper failed: {proc.stderr[:400]}")

        json_path = out_dir / f"{audio_path.stem}.json"
        if not json_path.exists():
            raise ProviderExecutionError("Local whisper did not produce JSON output.")
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        detected = payload.get("language") or "en"
        segments = [
            DiarizedSegment(
                speaker_id="SPEAKER_00",
                start_time=float(s["start"]),
                end_time=float(s["end"]),
                text=s["text"].strip(),
            )
            for s in payload.get("segments", [])
            if s.get("text", "").strip()
        ]
        return STTResult(detected_language=detected, segments=segments)
