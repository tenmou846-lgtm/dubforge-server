import os
import subprocess
import tempfile
import unittest
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="dubforge_test_")
os.environ["STORAGE_BACKEND"] = "local"

from fastapi.testclient import TestClient

from app.main import app
from app.services.audio_analysis import analyze_voice_sample
from app.services.ffmpeg_pipeline import (
    apply_audio_fx,
    build_dubbed_audio_track,
    extract_audio_segments,
    probe_media,
)
from app.services.subtitles import segments_to_ass, segments_to_srt, segments_to_txt, segments_to_vtt


def _make_test_video(path: Path, duration: float = 2.5) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=navy:s=640x360:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    return path


def _make_test_audio(path: Path, duration: float = 2.0) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=330:duration={duration}",
        "-ar",
        "24000",
        "-ac",
        "1",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr)
    return path


class TestDubForgeBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_ctx = TestClient(app)
        cls.client = cls.client_ctx.__enter__()
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="dubforge_media_"))
        cls.sample_video = _make_test_video(cls.tmp_dir / "sample_zh.mp4", duration=3.0)
        cls.sample_audio = _make_test_audio(cls.tmp_dir / "voice_sample.wav", duration=2.0)

    @classmethod
    def tearDownClass(cls):
        cls.client_ctx.__exit__(None, None, None)

    def test_01_health_and_settings(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        p = self.client.get("/api/settings/providers")
        self.assertEqual(p.status_code, 200)
        data = p.json()
        self.assertIn("stt", data)
        self.assertIn("voice_cloning", data)
        # Ensure no secret key fields leak
        self.assertNotIn("OPENAI_API_KEY", str(data))

    def test_02_resumable_chunked_upload_and_project_lifecycle(self):
        raw = self.sample_video.read_bytes()
        chunk_size = 256 * 1024  # minimum allowed chunk size for test
        # Use a custom smaller payload or single chunk if smaller than 256KB
        init = self.client.post(
            "/api/uploads/init",
            json={"filename": "sample_zh.mp4", "total_size": len(raw), "chunk_size": chunk_size},
        )
        self.assertEqual(init.status_code, 200)
        up = init.json()
        upload_id = up["upload_id"]

        # Upload chunk 1
        put = self.client.put(f"/api/uploads/{upload_id}/chunk/1", content=raw)
        self.assertEqual(put.status_code, 200)

        # Check resumable status
        status = self.client.get(f"/api/uploads/{upload_id}/status").json()
        self.assertEqual(status["received_chunks"], [1])

        # Complete upload
        comp = self.client.post(f"/api/uploads/{upload_id}/complete")
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["size_bytes"], len(raw))

        # Create project from completed upload
        proj = self.client.post(
            "/api/projects",
            json={
                "title": "Chinese Product Demo",
                "upload_id": upload_id,
                "source_language": "zh",
                "target_languages": ["en", "ja"],
            },
        )
        self.assertEqual(proj.status_code, 200)
        p_data = proj.json()
        self.assertGreater(p_data["duration_seconds"], 2.0)
        self.assertEqual(p_data["width"], 640)
        self.assertEqual(p_data["height"], 360)

        # Stream media with HTTP Range header
        rng = self.client.get(
            f"/api/projects/{p_data['id']}/media", headers={"Range": "bytes=0-1023"}
        )
        self.assertEqual(rng.status_code, 206)
        self.assertEqual(len(rng.content), 1024)

        # Export subtitles (SRT/VTT/TXT)
        srt = self.client.get(f"/api/projects/{p_data['id']}/subtitles/en.srt")
        self.assertEqual(srt.status_code, 200)

        # Export video without subtitles at 480p
        exp = self.client.post(
            f"/api/projects/{p_data['id']}/export",
            json={
                "export_type": "dub_without_subtitles",
                "target_language": "en",
                "resolution": "480p",
                "format": "mp4",
            },
        )
        self.assertEqual(exp.status_code, 200)
        exp_id = exp.json()["id"]
        dl = self.client.get(f"/api/projects/exports/{exp_id}/download")
        self.assertEqual(dl.status_code, 200)
        self.assertGreater(len(dl.content), 1000)

    def test_03_ffmpeg_segmentation_and_audio_mixing(self):
        meta = probe_media(self.sample_video)
        self.assertGreater(meta["duration"], 2.0)
        chunks = extract_audio_segments(
            self.sample_video, self.tmp_dir / "chunks", meta["duration"], segment_duration=1
        )
        self.assertGreaterEqual(len(chunks), 3)
        for p, _, _ in chunks:
            self.assertTrue(p.exists())

        fx_out = apply_audio_fx(self.sample_audio, self.tmp_dir / "fx.wav", speed=1.1, pitch_semitones=2.0, volume=0.9)
        self.assertTrue(fx_out.exists())

        mixed = build_dubbed_audio_track(
            3.0, [{"start_time": 0.5, "audio_path": fx_out}], self.tmp_dir / "mixed.wav"
        )
        self.assertTrue(mixed.exists())

    def test_04_voice_quality_analysis_and_consent_enforcement(self):
        report = analyze_voice_sample(self.sample_audio)
        self.assertIn("quality_score", report)
        self.assertIn("estimated_snr_db", report)
        self.assertGreater(report["duration_seconds"], 1.5)

        with open(self.sample_audio, "rb") as f:
            r = self.client.post(
                "/api/voices/analyze",
                files={"file": ("voice_sample.wav", f, "audio/wav")},
            )
        self.assertEqual(r.status_code, 200)
        self.assertIn("verdict", r.json())

        # Cloning without consent must be rejected
        with open(self.sample_audio, "rb") as f:
            c = self.client.post(
                "/api/voices/clone",
                data={"name": "My Voice", "consent_attested": "false"},
                files={"file": ("voice_sample.wav", f, "audio/wav")},
            )
        self.assertEqual(c.status_code, 400)

        # Cloning without configured provider key must return clear 422 error (not fake!)
        with open(self.sample_audio, "rb") as f:
            c2 = self.client.post(
                "/api/voices/clone",
                data={"name": "My Voice", "consent_attested": "true", "provider": "elevenlabs_clone"},
                files={"file": ("voice_sample.wav", f, "audio/wav")},
            )
        self.assertEqual(c2.status_code, 422)
        self.assertIn("ELEVENLABS_API_KEY", c2.json()["detail"])

    def test_05_subtitle_formats(self):
        segs = [
            {
                "speaker_id": "SPEAKER_00",
                "start_time": 0.5,
                "end_time": 2.4,
                "original_text": "你好，欢迎来到我们的产品发布会。",
                "translations": {"en": "Hello, welcome to our product launch."},
            }
        ]
        self.assertIn("00:00:00,500 --> 00:00:02,400", segments_to_srt(segs, "en"))
        self.assertIn("WEBVTT", segments_to_vtt(segs, "en"))
        self.assertIn("[SPEAKER_00] Hello", segments_to_txt(segs, "en"))
        self.assertIn("Dialogue: 0,0:00:00.50,0:00:02.40", segments_to_ass(segs, "en", {}))


if __name__ == "__main__":
    unittest.main()
