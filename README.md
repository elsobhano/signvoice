# SignVoice — Expressive, Emotion-Aware Sign-to-Speech

Built for the **IRIS 5 Hackathon** (Sign-Speak).

SignVoice translates American Sign Language (ASL) clips into **expressive, personalized speech** by combining:
1. **Sign-Speak IRIS 5** (Batch SLR) for accurate ASL-to-text translation.
2. **Local MediaPipe Face + Hand Landmarker ($0)** in the browser to capture ASL non-manual markers (facial affect + signing energy/tempo).
3. **"My Voice" Identity Picker** so Deaf signers choose how their own voice sounds to the hearing world.
4. **Expressive TTS ($0 via Qwen3-TTS-1.7B-CustomVoice on GPU, with automatic Edge-TTS fallback)** with natural-language emotion instructions and a side-by-side **Standard Robot TTS vs. SignVoice** comparison player.

## Credit Protection Built In
- **Mock Mode ($0):** Develop and test the full UI, MediaPipe HUD, and expressive TTS with zero Sign-Speak spend.
- **SHA-256 Video Cache:** Re-uploading the same clip never bills twice.
- **15-second Clip Cap & Session Live-Call Cap:** Protects your $100 hackathon credits.

## Run Locally

### 1. Backend (FastAPI)
```bash
cd backend
source .venv/bin/activate
uvicorn main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm run dev
```
Open `http://localhost:5173`.
