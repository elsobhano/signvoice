import asyncio
import hashlib
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx

CACHE_DIR = Path(__file__).parent / "cache"
TRANSLATION_CACHE_FILE = CACHE_DIR / "translations.json"
SEED_CACHE_FILE = Path(__file__).parent / "demo_translations.json"

MODEL_RATES_PER_MIN = {
    "iris.5.glimpse": 0.05,
    "iris.5.glance": 0.125,
    "iris.5.view": 0.20,
    "iris.5.gaze": 0.30,
}


def _load_cache() -> Dict[str, Any]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    merged: Dict[str, Any] = {}
    if SEED_CACHE_FILE.exists():
        try:
            merged.update(json.loads(SEED_CACHE_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    if TRANSLATION_CACHE_FILE.exists():
        try:
            merged.update(json.loads(TRANSLATION_CACHE_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return merged


def _save_cache(data: Dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    TRANSLATION_CACHE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def convert_to_mp4(video_bytes: bytes, filename: str) -> Tuple[bytes, float]:
    """Convert uploaded webm/mov/etc. clip to standard H.264 MP4 and return (bytes, duration_sec)."""
    suffix = Path(filename or "clip.webm").suffix.lower() or ".webm"
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = Path(tmpdir) / f"input{suffix}"
        out_path = Path(tmpdir) / "output.mp4"
        in_path.write_bytes(video_bytes)

        # Probe duration if possible
        duration_sec = 5.0
        try:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(in_path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if probe.returncode == 0 and probe.stdout.strip():
                val = float(probe.stdout.strip())
                if val > 0:
                    duration_sec = val
        except Exception:
            pass

        if suffix == ".mp4":
            return video_bytes, duration_sec

        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(in_path),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-an",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if res.returncode != 0 or not out_path.exists():
            # Fall back to original bytes if ffmpeg fails
            return video_bytes, duration_sec
        return out_path.read_bytes(), duration_sec


def _extract_transcript_text(payload: Dict[str, Any]) -> str:
    """Robustly pull plain text from Sign-Speak translation response."""
    for key in ("text", "transcript", "translation", "output_text"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()

    # Check nested result/output object
    for container_key in ("result", "output", "data"):
        sub = payload.get(container_key)
        if isinstance(sub, dict):
            for key in ("text", "transcript", "translation"):
                val = sub.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            segs = sub.get("segments")
            if isinstance(segs, list):
                joined = " ".join(
                    str(s.get("text", "")).strip() for s in segs if isinstance(s, dict)
                ).strip()
                if joined:
                    return joined

    # Check top-level segments
    segs = payload.get("segments")
    if isinstance(segs, list):
        joined = " ".join(
            str(s.get("text", "")).strip() for s in segs if isinstance(s, dict)
        ).strip()
        if joined:
            return joined

    return ""


class SignSpeakClient:
    def __init__(self) -> None:
        self.api_key = os.getenv("SIGN_SPEAK_API_KEY", "").strip()
        self.base_url = os.getenv("SIGN_SPEAK_BASE_URL", "https://api.sign-speak.com").rstrip("/")

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def translate_video(
        self,
        video_bytes: bytes,
        filename: str = "clip.webm",
        model: str = "iris.5.glimpse",
    ) -> Dict[str, Any]:
        if model not in MODEL_RATES_PER_MIN:
            model = "iris.5.glimpse"

        # 1. Check disk cache by SHA-256 of raw video + model (saves credits!)
        video_hash = hashlib.sha256(video_bytes).hexdigest()
        cache_key = f"{video_hash}:{model}"
        cache = _load_cache()
        if cache_key in cache:
            hit = dict(cache[cache_key])
            hit["cached"] = True
            hit["estimated_cost_usd"] = 0.0
            return hit

        if not self.api_key:
            raise RuntimeError("SIGN_SPEAK_API_KEY is not configured in backend/.env")

        mp4_bytes, duration_sec = await asyncio.to_thread(convert_to_mp4, video_bytes, filename)
        headers = {"Authorization": f"Bearer {self.api_key}"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            # 2. Upload file: `purpose` MUST come before `file` in multipart form data
            files = [
                ("purpose", (None, "input")),
                ("file", ("sign_clip.mp4", mp4_bytes, "video/mp4")),
            ]
            upload_resp = await client.post(
                f"{self.base_url}/v1/files",
                headers=headers,
                files=files,
            )
            if upload_resp.status_code == 402:
                raise RuntimeError("Sign-Speak returned 402: insufficient_credits.")
            if upload_resp.status_code >= 400:
                raise RuntimeError(
                    f"Sign-Speak file upload failed ({upload_resp.status_code}): {upload_resp.text}"
                )
            file_obj = upload_resp.json()
            file_id = file_obj.get("id") or file_obj.get("file_id")
            if not file_id:
                raise RuntimeError(f"Unexpected /v1/files response: {file_obj}")

            # 3. Poll file until status == ready
            file_status = file_obj.get("status", "processing")
            for _ in range(30):
                if file_status == "ready":
                    break
                if file_status in ("rejected", "failed", "error"):
                    raise RuntimeError(f"Sign-Speak rejected uploaded video: {file_obj}")
                await asyncio.sleep(1.0)
                poll_f = await client.get(f"{self.base_url}/v1/files/{file_id}", headers=headers)
                if poll_f.status_code >= 400:
                    raise RuntimeError(f"File poll failed ({poll_f.status_code}): {poll_f.text}")
                file_obj = poll_f.json()
                file_status = file_obj.get("status", "processing")

            if file_status != "ready":
                raise RuntimeError(f"Timed out waiting for Sign-Speak file {file_id} to be ready.")

            # 4. Create translation job (requires Idempotency-Key)
            tx_headers = {
                **headers,
                "Content-Type": "application/json",
                "Idempotency-Key": str(uuid.uuid4()),
            }
            tx_body = {
                "model": model,
                "input": {"file_id": file_id},
                "response_format": "json",
            }
            tx_resp = await client.post(
                f"{self.base_url}/v1/sign/translations",
                headers=tx_headers,
                json=tx_body,
            )
            if tx_resp.status_code == 402:
                raise RuntimeError("Sign-Speak returned 402: insufficient_credits.")
            if tx_resp.status_code >= 400:
                raise RuntimeError(
                    f"Sign-Speak translation start failed ({tx_resp.status_code}): {tx_resp.text}"
                )

            tx_obj = tx_resp.json()
            tx_id = tx_obj.get("id")
            location = tx_resp.headers.get("Location")
            poll_url = (
                location
                if location and location.startswith("http")
                else f"{self.base_url}{location}"
                if location
                else f"{self.base_url}/v1/sign/translations/{tx_id}"
            )

            # 5. Poll translation job until completed
            tx_status = tx_obj.get("status", "queued")
            for _ in range(60):
                if tx_status == "completed":
                    break
                if tx_status in ("failed", "error", "cancelled"):
                    raise RuntimeError(f"Sign-Speak translation failed: {tx_obj}")
                await asyncio.sleep(1.5)
                poll_t = await client.get(poll_url, headers=headers)
                if poll_t.status_code >= 400:
                    raise RuntimeError(
                        f"Translation poll failed ({poll_t.status_code}): {poll_t.text}"
                    )
                tx_obj = poll_t.json()
                tx_status = tx_obj.get("status", "queued")

            if tx_status != "completed":
                raise RuntimeError(f"Timed out waiting for Sign-Speak translation {tx_id}.")

        transcript = _extract_transcript_text(tx_obj)
        rate = MODEL_RATES_PER_MIN.get(model, 0.05)
        estimated_cost = round((max(duration_sec, 1.0) / 60.0) * rate, 4)

        result = {
            "transcript": transcript or "(No speech detected in clip — try signing closer to the camera with good lighting.)",
            "model": model,
            "file_id": file_id,
            "translation_id": tx_id,
            "duration_sec": round(duration_sec, 2),
            "estimated_cost_usd": estimated_cost,
            "cached": False,
            "raw_segments": tx_obj.get("segments", []),
        }
        cache[cache_key] = result
        _save_cache(cache)
        return result
