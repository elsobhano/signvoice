# SignVoice — IRIS 5 Hackathon Submission Pack

*(Ready-to-paste answers for `sign-speak.com/hackathon` — deadline **Dec 31, 2026 at 11:59 PM ET**. Remember: submissions are final once sent!)*

---

## 1. Project Name
**SignVoice**

## 2. One-Line Pitch
SignVoice turns American Sign Language (ASL) into **expressive, personalized speech** by fusing Sign-Speak IRIS 5 translation with local facial-expression & signing-energy cues and user-chosen voice personas.

## 3. Problem & Impact on the Deaf Community
Most sign-to-speech prototypes output flat, monotone robotic audio that strips away a Deaf signer's personality, urgency, and emotion. In ASL, **non-manual markers** (facial expressions, eyebrow movement, eye widening, and signing tempo) carry essential emotional and grammatical meaning.

**SignVoice** gives Deaf and hard-of-hearing signers ownership over how they sound to the hearing world—in Zoom meetings, presentations, classrooms, clinics, or async voice notes:
* **"My Voice" Identity Picker:** Instead of awkwardly guessing a signer's gender, signers choose their own voice persona.
* **Non-Manual Marker Emotion Fusion:** Local browser MediaPipe tracks facial affect and hand signing speed/energy (zero extra API cost) and fuses them with IRIS 5 text to drive expressive speech.
* **Deaf-First Safety & UX:** Includes a framing guide overlay, **Preview & Edit Before Speaking** (so users are never misquoted aloud), an unmistakable **visual "Speaking Aloud" animated waveform**, a **High-Contrast / Large Text** toggle, and a replayable **Voice Notes & Meeting Log**.

## 4. New Build Statement
This is a **100% brand-new project** built from scratch during the IRIS 5 Hackathon (December 2026) specifically around the Sign-Speak IRIS 5 API.

## 5. Sign-Speak API Integration Details
* **Endpoints Used:**
  * `POST /v1/files` (`purpose=input` multipart upload + polling `GET /v1/files/{id}` until `ready`)
  * `POST /v1/sign/translations` (with `Idempotency-Key`, supporting all IRIS 5 tiers: `iris.5.glimpse`, `iris.5.glance`, `iris.5.view`, `iris.5.gaze` + polling until `completed`)
* **Architecture & Credit Guardrails:**
  * Secret key (`s8k_sk_...`) is kept strictly server-side in a FastAPI proxy.
  * Incoming browser `.webm` clips are converted to standard H.264 `.mp4` via `ffmpeg`.
  * **SHA-256 disk caching** prevents duplicate API billing on repeated clips, and a 15-second clip cap + session live-call limit protects credits.
  * **Hybrid Expressive TTS:** Runs **`Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice`** locally on GPU (with natural-language emotion instructions generated from the ASL non-manual markers), and automatically falls back to **Edge-TTS** on CPU cloud deployments.

## 6. Product Feedback on the Sign-Speak API
* **What worked well:** The async `/v1/files` → `/v1/sign/translations` workflow is clean, well-documented, and fast (~8–12s for short clips). `iris.5.glance` produced **word-for-word accurate** English captions on 720p ASL video.
* **What could be improved:**
  1. When testing low-resolution (240p/288p) clips, `/v1/sign/translations` returned `status: "completed"` with an empty `text: ""` and no warning. Returning a diagnostic hint (e.g., `low_resolution_warning` or `no_hands_detected`) would help developers guide users to adjust camera framing/resolution immediately.
  2. Documenting minimum recommended video resolution/FPS prominently on the `/v1/files` quickstart page would save onboarding time.

---

## 7. 2-Minute Demo Video Script (YouTube/Vimeo — Under 3 Min!)

* **0:00 – 0:20 | The Hook**
  * Open SignVoice. Explain: *"When Deaf signers use sign-to-speech tools, they usually get a flat, monotone robot voice that erases their emotion and identity. SignVoice fixes that using Sign-Speak IRIS 5 + ASL non-manual markers + Qwen3-TTS."*
* **0:20 – 1:05 | Live IRIS 5 + MediaPipe Upload Demo**
  * Switch toggle to **Live IRIS 5** (`Glance`).
  * Click **Upload ASL Clip** and pick `samples/signspeak_asl_sample.mp4`.
  * Point out the **live MediaPipe Expression & Signing Energy HUD** reacting to the signer, followed by **IRIS 5's exact transcript** and the **Emotion Fusion explanation**.
  * Hit **Speak with SignVoice** → point out the **Deaf-first "SPEAKING ALOUD" animated banner**.
* **1:05 – 1:35 | The "Wow" Comparison (Robot vs. SignVoice)**
  * Play **Standard Robot TTS** first, then play **SignVoice** right after so judges immediately *hear* the emotional difference.
  * Click one of the **Urgent** or **Concerned** demo presets and switch the **"My Voice"** persona (e.g., `Vivian` → `Ryan`) to show how the signer controls their own voice identity.
* **1:35 – 2:00 | Deaf-First UX & Wrap-Up**
  * Click **A+ Accessible** (high-contrast/large-text mode), show **Preview & Edit Before Speaking**, and show the **Recent Voice Notes & Meeting Log** (copy/download).
  * Close: *"SignVoice gives Deaf signers a voice that truly sounds like them—powered by Sign-Speak IRIS 5."*
