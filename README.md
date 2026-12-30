# SignVoice — Expressive, Emotion-Aware Sign-to-Speech

> **Sign-Speak IRIS 5 solves *what* a Deaf person signs. SignVoice solves *how* they sound when they say it.**

Built for the **IRIS 5 Hackathon** (Sign-Speak, December 2026).

### Live Demo & Video
* **Demo Video (YouTube):** https://youtu.be/Yq5lBtDmOtg
* **Web App (Vercel):** https://signvoice-chi.vercel.app/
* **Backend API (Render):** https://signvoice-api.onrender.com/api/health *(Note: Render free tier may take ~30s to wake on the first request)*

---

## Why SignVoice?
Standard sign-to-speech tools output flat, monotone robotic audio that erases a Deaf signer's tone, urgency, and personal identity. In ASL, **non-manual markers** (facial expressions, eyebrow movement, eye widening, and signing tempo) carry essential emotional meaning.

**SignVoice** preserves that expressiveness by combining:
1. **Sign-Speak IRIS 5 (Batch SLR)** — Word-for-word ASL-to-English translation via `POST /v1/files` and `POST /v1/sign/translations` (`iris.5.glimpse`, `iris.5.glance`, `iris.5.view`, `iris.5.gaze`).
2. **Local MediaPipe Face & Hand Landmarker ($0)** — Runs directly in the browser on both live webcam capture and uploaded 720p ASL clips to measure facial affect (smile, brow furrow, eye widening) and hand signing energy/speed.
3. **"My Voice" Identity Picker** — Lets Deaf signers choose their own voice persona (`Ryan`, `Aiden`, `Serena`, `Vivian`, `Sohee`, `Anna`) instead of guessing gender from text.
4. **Hybrid Expressive TTS ($0)** — Uses **`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`** locally on GPU (driven by natural-language emotion instructions from the ASL non-manual markers), with automatic **Edge-TTS** fallback for free CPU cloud deployments.
5. **Deaf-First UX** — Camera framing guide, **Preview & Edit Before Speaking**, animated visual **"SPEAKING ALOUD"** soundwave confirmation, **A+ High-Contrast / Large Text** mode, **Standard Robot TTS vs. SignVoice** side-by-side comparison, and a replayable **Voice Notes & Meeting Log**.

---

## Architecture & Credit Protection
```text
720p ASL Video (Webcam / Upload / Pre-Recorded)
  ├──► Local MediaPipe Face + Hand ($0) ──► Facial Affect & Signing Energy
  └──► FastAPI Server Proxy ──► Sign-Speak IRIS 5 (/v1/files → /v1/sign/translations)
                                      │
                                      ▼
                     Emotion & Prosody Fusion Engine
                                      │
                                      ▼
           Qwen3-TTS-1.7B (Local GPU) / Edge-TTS (Cloud CPU)
```

* **Server-side secret key:** `SIGN_SPEAK_API_KEY` stays strictly in `backend/.env` (never exposed in the browser).
* **Zero-waste caching:** SHA-256 video hash caching + pre-seeded `demo_translations.json` so re-running the 3 included 720p ASL demo clips costs `$0.00`.
* **Built-in guardrails:** 15-second recording cap, `Mock ($0)` mode, and configurable session live-call cap.

---

## Run Locally

### 1. Backend (FastAPI)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Optional for local NVIDIA GPU studio TTS:
# pip install -U qwen-tts soundfile
cp .env.example .env   # add your SIGN_SPEAK_API_KEY
uvicorn main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` and click any of the **Pre-Recorded 720p ASL Videos** or enable your webcam!
