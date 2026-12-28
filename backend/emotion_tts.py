import asyncio
import hashlib
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import edge_tts

AUDIO_CACHE_DIR = Path(__file__).parent / "cache" / "audio"
TTS_ENGINE_PREF = os.getenv("TTS_ENGINE", "auto").strip().lower()  # auto | qwen3 | edge
QWEN3_MODEL_ID = os.getenv("QWEN3_TTS_MODEL", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice").strip()

VOICE_PERSONAS: List[Dict[str, str]] = [
    {
        "id": "ryan",
        "qwen_speaker": "Ryan",
        "edge_voice": "en-US-GuyNeural",
        "name": "Ryan",
        "tag": "Dynamic · Expressive · Masculine (EN)",
        "description": "Strong rhythmic drive, ideal for presentations and meetings.",
    },
    {
        "id": "aiden",
        "qwen_speaker": "Aiden",
        "edge_voice": "en-US-AndrewMultilingualNeural",
        "name": "Aiden",
        "tag": "Sunny · Clear · Masculine (EN)",
        "description": "Warm, approachable American midrange voice.",
    },
    {
        "id": "serena",
        "qwen_speaker": "Serena",
        "edge_voice": "en-US-AriaNeural",
        "name": "Serena",
        "tag": "Warm · Gentle · Feminine",
        "description": "Empathetic, natural warmth with smooth emotional inflection.",
    },
    {
        "id": "vivian",
        "qwen_speaker": "Vivian",
        "edge_voice": "en-US-EmmaMultilingualNeural",
        "name": "Vivian",
        "tag": "Bright · Energetic · Feminine",
        "description": "Crisp, lively voice great for casual updates and excitement.",
    },
    {
        "id": "sohee",
        "qwen_speaker": "Sohee",
        "edge_voice": "en-US-JennyNeural",
        "name": "Sohee",
        "tag": "Rich · Emotional · Feminine",
        "description": "Deeply expressive delivery for heartfelt or urgent messages.",
    },
    {
        "id": "anna",
        "qwen_speaker": "Ono_Anna",
        "edge_voice": "en-US-JennyNeural",
        "name": "Anna",
        "tag": "Light · Playful · Feminine",
        "description": "Nimble, upbeat tone for friendly voice notes.",
    },
]

VOICE_BY_ID = {v["id"]: v for v in VOICE_PERSONAS}

EMOTION_PROSODY: Dict[str, Dict[str, str]] = {
    "excited": {
        "rate": "+14%",
        "pitch": "+8Hz",
        "volume": "+10%",
        "instruct": "Speak with genuine excitement, bright enthusiasm, and energetic upward inflection.",
    },
    "happy": {
        "rate": "+6%",
        "pitch": "+5Hz",
        "volume": "+4%",
        "instruct": "Speak warmly with a genuine smile and a friendly, upbeat cadence.",
    },
    "urgent": {
        "rate": "+20%",
        "pitch": "+6Hz",
        "volume": "+15%",
        "instruct": "Speak urgently and briskly with high intensity, firm stress on key words, and clear concern.",
    },
    "frustrated": {
        "rate": "+10%",
        "pitch": "-4Hz",
        "volume": "+12%",
        "instruct": "Speak with noticeable frustration, tense emphasis, and assertive delivery.",
    },
    "concerned": {
        "rate": "-6%",
        "pitch": "-3Hz",
        "volume": "+0%",
        "instruct": "Speak softly with sincere empathy, gentle concern, and a thoughtful, slightly slower pace.",
    },
    "calm": {
        "rate": "-10%",
        "pitch": "-2Hz",
        "volume": "-2%",
        "instruct": "Speak slowly, calmly, and steadily with a relaxed, reassuring tone.",
    },
    "neutral": {
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "instruct": "Speak clearly, naturally, and conversationally.",
    },
}

POSITIVE_WORDS = {
    "happy", "excited", "awesome", "great", "love", "wonderful", "amazing",
    "thank", "thanks", "yay", "glad", "good", "congrats", "celebrate", "win",
    "yes", "thrilled", "proud", "fantastic", "nice", "welcome",
}
URGENT_WORDS = {
    "help", "urgent", "emergency", "now", "hurry", "quick", "immediately",
    "pain", "hurt", "hurts", "doctor", "ambulance", "stop", "wait", "danger",
    "fire", "allergic", "breathe", "chest", "asap", "need",
}
NEGATIVE_WORDS = {
    "angry", "mad", "frustrated", "annoyed", "upset", "hate", "terrible",
    "wrong", "broken", "never", "worst", "tired", "sick", "bad", "problem",
    "worried", "scared", "nervous", "sorry", "sad", "miss", "confused",
}

# Lazy singleton for Qwen3-TTS on CUDA
_qwen_model = None
_qwen_load_error: Optional[str] = None
_qwen_lock = asyncio.Lock()


def _load_qwen_sync():
    global _qwen_model, _qwen_load_error
    if _qwen_model is not None:
        return _qwen_model
    if _qwen_load_error is not None:
        return None
    if TTS_ENGINE_PREF == "edge":
        _qwen_load_error = "Disabled by TTS_ENGINE=edge"
        return None

    try:
        import torch
        from qwen_tts import Qwen3TTSModel

        if not torch.cuda.is_available() and TTS_ENGINE_PREF == "auto":
            _qwen_load_error = "No CUDA GPU detected; using Edge-TTS fallback"
            return None

        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
        if torch.cuda.is_available():
            torch.backends.cudnn.enabled = False
        _qwen_model = Qwen3TTSModel.from_pretrained(
            QWEN3_MODEL_ID,
            device_map=device,
            dtype=dtype,
        )
        return _qwen_model
    except Exception as exc:
        _qwen_load_error = str(exc)
        return None


def get_active_tts_engine_name() -> str:
    if TTS_ENGINE_PREF == "edge":
        return "edge-tts (CPU)"
    if _qwen_model is not None:
        return f"Qwen3-TTS ({QWEN3_MODEL_ID.split('/')[-1]})"
    if _qwen_load_error is not None:
        return f"edge-tts (fallback: {_qwen_load_error[:45]})"
    try:
        import torch
        import qwen_tts  # noqa: F401

        if torch.cuda.is_available():
            return f"Qwen3-TTS ready ({torch.cuda.get_device_name(0)})"
    except Exception:
        pass
    return "edge-tts"


def analyze_emotion(text: str, visual_cues: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Fuse ASL non-manual markers (facial affect + signing speed/energy)
    with text sentiment to determine expressive TTS prosody & Qwen3-TTS style instruction.
    """
    cues = visual_cues or {}
    smile = float(cues.get("smile", 0.0))
    brow_furrow = float(cues.get("brow_furrow", 0.0))
    eye_wide = float(cues.get("eye_wide", 0.0))
    signing_energy = float(cues.get("signing_energy", 0.35))
    has_visual = bool(cues.get("captured", False))

    tokens = set(re.findall(r"[a-z']+", (text or "").lower()))
    exclamations = (text or "").count("!")
    questions = (text or "").count("?")

    pos_hits = len(tokens & POSITIVE_WORDS)
    urg_hits = len(tokens & URGENT_WORDS)
    neg_hits = len(tokens & NEGATIVE_WORDS)

    scores: Dict[str, float] = {
        "excited": 0.10,
        "happy": 0.12,
        "urgent": 0.08,
        "frustrated": 0.08,
        "concerned": 0.10,
        "calm": 0.15,
        "neutral": 0.22,
    }

    scores["happy"] += pos_hits * 0.30
    scores["excited"] += pos_hits * 0.28 + exclamations * 0.25
    scores["urgent"] += urg_hits * 0.45 + exclamations * 0.18
    scores["frustrated"] += neg_hits * 0.32 + exclamations * 0.12
    scores["concerned"] += neg_hits * 0.25 + questions * 0.18

    reasons: List[str] = []
    if has_visual:
        if smile >= 0.42:
            scores["happy"] += smile * 0.65
            scores["excited"] += smile * (0.45 + signing_energy * 0.5)
            reasons.append(f"smiling expression ({int(smile * 100)}%)")
        if brow_furrow >= 0.35:
            scores["frustrated"] += brow_furrow * 0.60
            scores["concerned"] += brow_furrow * 0.55
            scores["urgent"] += brow_furrow * 0.45
            reasons.append(f"furrowed brow ({int(brow_furrow * 100)}%)")
        if eye_wide >= 0.38:
            scores["urgent"] += eye_wide * 0.50
            scores["excited"] += eye_wide * 0.35
            reasons.append(f"widened eyes ({int(eye_wide * 100)}%)")
        if signing_energy >= 0.65:
            scores["excited"] += signing_energy * 0.45
            scores["urgent"] += signing_energy * 0.45
            scores["frustrated"] += signing_energy * 0.25
            reasons.append(f"high signing energy ({int(signing_energy * 100)}%)")
        elif signing_energy <= 0.28:
            scores["calm"] += (1.0 - signing_energy) * 0.50
            reasons.append(f"relaxed signing tempo ({int(signing_energy * 100)}%)")

    if urg_hits > 0:
        reasons.append("urgent wording")
    elif pos_hits > 0:
        reasons.append("positive wording")
    elif neg_hits > 0:
        reasons.append("tense/concerned wording")

    emotion = max(scores, key=lambda k: scores[k])
    total = sum(scores.values()) or 1.0
    confidence = round(min(0.98, max(0.52, scores[emotion] / total + 0.38)), 2)

    base_prosody = dict(EMOTION_PROSODY.get(emotion, EMOTION_PROSODY["neutral"]))
    if has_visual and signing_energy > 0.75 and emotion in ("excited", "urgent"):
        base_prosody["rate"] = "+22%"

    if not reasons:
        explanation = "Balanced facial posture and neutral wording → clear conversational tone"
    else:
        explanation = f"Detected {', '.join(reasons[:3])} → {emotion.capitalize()} delivery"

    return {
        "emotion": emotion,
        "confidence": confidence,
        "prosody": base_prosody,
        "explanation": explanation,
        "visual_cues_used": has_visual,
    }


def _generate_qwen_wav_sync(text: str, speaker: str, instruct: str, out_path: Path) -> None:
    import soundfile as sf

    model = _load_qwen_sync()
    if model is None:
        raise RuntimeError(_qwen_load_error or "Qwen3-TTS unavailable")
    wavs, sr = model.generate_custom_voice(
        text=text,
        language="English",
        speaker=speaker,
        instruct=instruct,
    )
    sf.write(str(out_path), wavs[0], sr)


async def synthesize_speech_file(
    text: str,
    voice_id: str = "serena",
    emotion: str = "neutral",
    prosody: Optional[Dict[str, str]] = None,
    robot_mode: bool = False,
) -> Dict[str, str]:
    """
    Generate expressive speech using Qwen3-TTS (on CUDA GPU) with automatic
    Edge-TTS fallback, and disk caching. Returns {"filename", "engine"}.
    """
    AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    clean_text = (text or "").strip() or "Hello, this is SignVoice."
    voice_cfg = VOICE_BY_ID.get(voice_id, VOICE_PERSONAS[0])

    # Baseline Robot TTS always uses flat Edge-TTS so the contrast is unmistakable
    if robot_mode:
        edge_voice = "en-US-ChristopherNeural"
        cache_key = hashlib.sha256(f"robot|{clean_text}|{edge_voice}".encode("utf-8")).hexdigest()[:20]
        filename = f"robot_{cache_key}.mp3"
        out_path = AUDIO_CACHE_DIR / filename
        if not out_path.exists():
            comm = edge_tts.Communicate(text=clean_text, voice=edge_voice, rate="+0%", pitch="-4Hz")
            await comm.save(str(out_path))
        return {"filename": filename, "engine": "edge-tts (flat baseline)"}

    p = prosody or EMOTION_PROSODY.get(emotion, EMOTION_PROSODY["neutral"])
    instruct = p.get("instruct") or EMOTION_PROSODY.get(emotion, EMOTION_PROSODY["neutral"])["instruct"]
    qwen_speaker = voice_cfg["qwen_speaker"]

    # Try Qwen3-TTS first (when GPU/qwen-tts is available)
    if TTS_ENGINE_PREF != "edge":
        q_key = hashlib.sha256(
            f"qwen3|{QWEN3_MODEL_ID}|{clean_text}|{qwen_speaker}|{instruct}".encode("utf-8")
        ).hexdigest()[:20]
        q_filename = f"sv_qwen3_{q_key}.wav"
        q_path = AUDIO_CACHE_DIR / q_filename
        if q_path.exists():
            return {"filename": q_filename, "engine": "Qwen3-TTS-1.7B"}

        async with _qwen_lock:
            try:
                await asyncio.to_thread(_generate_qwen_wav_sync, clean_text, qwen_speaker, instruct, q_path)
                if q_path.exists():
                    return {"filename": q_filename, "engine": "Qwen3-TTS-1.7B"}
            except Exception:
                pass  # Gracefully fall back to Edge-TTS below

    # Fallback: Edge-TTS ($0, CPU-friendly)
    edge_voice = voice_cfg["edge_voice"]
    rate = p.get("rate", "+0%")
    pitch = p.get("pitch", "+0Hz")
    volume = p.get("volume", "+0%")
    e_key = hashlib.sha256(
        f"edge|{clean_text}|{edge_voice}|{rate}|{pitch}|{volume}".encode("utf-8")
    ).hexdigest()[:20]
    e_filename = f"sv_edge_{e_key}.mp3"
    e_path = AUDIO_CACHE_DIR / e_filename
    if not e_path.exists():
        comm = edge_tts.Communicate(
            text=clean_text,
            voice=edge_voice,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )
        await comm.save(str(e_path))
    return {"filename": e_filename, "engine": "edge-tts"}
