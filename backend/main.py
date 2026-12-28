import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

load_dotenv(Path(__file__).parent / ".env")

from emotion_tts import (  # noqa: E402
    AUDIO_CACHE_DIR,
    EMOTION_PROSODY,
    VOICE_PERSONAS,
    analyze_emotion,
    get_active_tts_engine_name,
    synthesize_speech_file,
)
from sign_speak import MODEL_RATES_PER_MIN, SignSpeakClient  # noqa: E402

app = FastAPI(title="SignVoice API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

sign_speak = SignSpeakClient()
MAX_LIVE_CALLS = int(os.getenv("MAX_LIVE_CALLS_PER_SESSION", "25"))
DEFAULT_MODEL = os.getenv("DEFAULT_IRIS_MODEL", "iris.5.glimpse")
session_stats = {"live_calls_used": 0, "estimated_spend_usd": 0.0}

DEMO_SCENARIOS: List[Dict[str, Any]] = [
    {
        "id": "demo-calm-vs-urgent-1",
        "title": "Meeting Update — Calm & Confident",
        "context": "Team Standup (Zoom)",
        "transcript": "I finished the prototype this morning and I am ready to walk everyone through the results.",
        "visual_cues": {
            "captured": True,
            "smile": 0.52,
            "brow_furrow": 0.08,
            "eye_wide": 0.15,
            "signing_energy": 0.25,
        },
        "suggested_voice": "ryan",
    },
    {
        "id": "demo-excited",
        "title": "Big Win — Excited & Energetic",
        "context": "Voice Note to Friend",
        "transcript": "We just got accepted! I am so excited, I cannot wait to celebrate with you tonight!",
        "visual_cues": {
            "captured": True,
            "smile": 0.85,
            "brow_furrow": 0.05,
            "eye_wide": 0.62,
            "signing_energy": 0.88,
        },
        "suggested_voice": "vivian",
    },
    {
        "id": "demo-urgent",
        "title": "Urgent Help — High Intensity",
        "context": "Clinic / Front Desk",
        "transcript": "Please wait, I need help right now. I am allergic to penicillin and my chest hurts.",
        "visual_cues": {
            "captured": True,
            "smile": 0.04,
            "brow_furrow": 0.78,
            "eye_wide": 0.72,
            "signing_energy": 0.84,
        },
        "suggested_voice": "sohee",
    },
    {
        "id": "demo-concerned",
        "title": "Checking In — Concerned & Empathetic",
        "context": "Family Voice Message",
        "transcript": "Are you okay? I am a little worried because I missed your message earlier.",
        "visual_cues": {
            "captured": True,
            "smile": 0.08,
            "brow_furrow": 0.62,
            "eye_wide": 0.25,
            "signing_energy": 0.30,
        },
        "suggested_voice": "aiden",
    },
]


class SynthesizeRequest(BaseModel):
    text: str
    voice_id: str = "serena"
    emotion: str = "neutral"
    prosody: Optional[Dict[str, str]] = None
    compare_robot: bool = True


class AnalyzeRequest(BaseModel):
    text: str
    visual_cues: Optional[Dict[str, Any]] = None


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "sign_speak_configured": sign_speak.is_configured,
        "default_model": DEFAULT_MODEL,
        "models": MODEL_RATES_PER_MIN,
        "voices": VOICE_PERSONAS,
        "tts_engine": get_active_tts_engine_name(),
        "emotions": list(EMOTION_PROSODY.keys()),
        "live_calls_used": session_stats["live_calls_used"],
        "max_live_calls": MAX_LIVE_CALLS,
        "estimated_spend_usd": round(session_stats["estimated_spend_usd"], 4),
    }


SAMPLES_DIR = Path(__file__).parent.parent / "samples"

PRE_RECORDED_CLIPS: List[Dict[str, Any]] = [
    {
        "id": "clip-excited",
        "filename": "demo_excited.mp4",
        "title": "Excited Project Update (720p ASL)",
        "context": "Presentation · Vivian",
        "suggested_voice": "vivian",
        "model": "iris.5.glance",
    },
    {
        "id": "clip-urgent",
        "filename": "demo_urgent.mp4",
        "title": "Urgent Medical Alert (720p ASL)",
        "context": "Clinic / ER · Sohee",
        "suggested_voice": "sohee",
        "model": "iris.5.glance",
    },
    {
        "id": "clip-calm",
        "filename": "demo_calm.mp4",
        "title": "Calm Meeting Check-in (720p ASL)",
        "context": "Zoom Standup · Ryan",
        "suggested_voice": "ryan",
        "model": "iris.5.glance",
    },
]


@app.get("/api/demos")
async def get_demos() -> Dict[str, Any]:
    enriched = []
    for item in DEMO_SCENARIOS:
        analysis = analyze_emotion(item["transcript"], item["visual_cues"])
        enriched.append({**item, "emotion_analysis": analysis})

    available_clips = []
    for clip in PRE_RECORDED_CLIPS:
        if (SAMPLES_DIR / clip["filename"]).exists():
            available_clips.append({**clip, "video_url": f"/api/samples/{clip['filename']}"})

    return {"demos": enriched, "sample_videos": available_clips}


@app.get("/api/samples/{filename}")
async def get_sample_video(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    video_path = SAMPLES_DIR / safe_name
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Sample video not found.")
    return FileResponse(str(video_path), media_type="video/mp4", filename=safe_name)


@app.post("/api/analyze")
async def analyze_only(req: AnalyzeRequest) -> Dict[str, Any]:
    return analyze_emotion(req.text, req.visual_cues)


@app.post("/api/translate")
async def translate_sign_clip(
    video: UploadFile = File(...),
    visual_cues: str = Form("{}"),
    model: str = Form(DEFAULT_MODEL),
    mode: str = Form("mock"),
) -> Dict[str, Any]:
    try:
        cues_dict = json.loads(visual_cues) if visual_cues else {}
    except Exception:
        cues_dict = {}

    video_bytes = await video.read()
    if not video_bytes:
        raise HTTPException(status_code=400, detail="Empty video clip uploaded.")

    if mode == "mock":
        # Zero-credit local simulation using real visual cues from MediaPipe!
        smile = float(cues_dict.get("smile", 0.0))
        brow = float(cues_dict.get("brow_furrow", 0.0))
        energy = float(cues_dict.get("signing_energy", 0.35))
        if smile >= 0.45 and energy >= 0.55:
            mock_text = "I am so excited to share this project with everyone today!"
        elif brow >= 0.38 and energy >= 0.55:
            mock_text = "Please hold on, I need help with this right away."
        elif brow >= 0.35:
            mock_text = "I am a little worried about the schedule, can we double check?"
        else:
            mock_text = "Hello everyone, thank you for listening to my presentation today."

        analysis = analyze_emotion(mock_text, cues_dict)
        return {
            "transcript": mock_text,
            "model": "mock-local ($0)",
            "cached": True,
            "estimated_cost_usd": 0.0,
            "duration_sec": 4.0,
            "emotion_analysis": analysis,
            "live_calls_used": session_stats["live_calls_used"],
            "max_live_calls": MAX_LIVE_CALLS,
        }

    # Live Sign-Speak IRIS 5 mode with credit safety guard
    if session_stats["live_calls_used"] >= MAX_LIVE_CALLS:
        raise HTTPException(
            status_code=429,
            detail=f"Session live-call safety cap ({MAX_LIVE_CALLS}) reached to protect your credits. Switch to Mock Mode or raise MAX_LIVE_CALLS_PER_SESSION in backend/.env.",
        )

    try:
        result = await sign_speak.translate_video(
            video_bytes=video_bytes,
            filename=video.filename or "clip.webm",
            model=model,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    if not result.get("cached"):
        session_stats["live_calls_used"] += 1
        session_stats["estimated_spend_usd"] += float(result.get("estimated_cost_usd", 0.0))

    analysis = analyze_emotion(result["transcript"], cues_dict)
    return {
        **result,
        "emotion_analysis": analysis,
        "live_calls_used": session_stats["live_calls_used"],
        "max_live_calls": MAX_LIVE_CALLS,
    }


@app.post("/api/synthesize")
async def synthesize(req: SynthesizeRequest) -> Dict[str, Any]:
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")

    try:
        sv_res = await synthesize_speech_file(
            text=req.text,
            voice_id=req.voice_id,
            emotion=req.emotion,
            prosody=req.prosody,
            robot_mode=False,
        )
        robot_url = None
        if req.compare_robot:
            rb_res = await synthesize_speech_file(
                text=req.text,
                robot_mode=True,
            )
            robot_url = f"/api/audio/{rb_res['filename']}"
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"TTS synthesis failed: {exc}")

    return {
        "signvoice_audio_url": f"/api/audio/{sv_res['filename']}",
        "robot_audio_url": robot_url,
        "voice_id": req.voice_id,
        "emotion": req.emotion,
        "tts_engine": sv_res["engine"],
    }


@app.get("/api/audio/{filename}")
async def get_audio(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    audio_path = AUDIO_CACHE_DIR / safe_name
    if not audio_path.exists():
        raise HTTPException(status_code=404, detail="Audio file not found.")
    media_type = "audio/wav" if safe_name.endswith(".wav") else "audio/mpeg"
    return FileResponse(str(audio_path), media_type=media_type, filename=safe_name)
