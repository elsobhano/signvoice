import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  Check,
  Copy,
  Download,
  History,
  Mic,
  Sparkles,
  Square,
  Upload,
  Volume2,
  Zap,
} from 'lucide-react';
import { NonManualTracker } from './mediapipeTracker';

const EMOTIONS = ['excited', 'happy', 'urgent', 'frustrated', 'concerned', 'calm', 'neutral'];
const MAX_RECORD_SECONDS = 15;
const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const apiUrl = (path) => `${API_BASE}${path}`;

export default function App() {
  const [health, setHealth] = useState(null);
  const [demos, setDemos] = useState([]);
  const [sampleVideos, setSampleVideos] = useState([]);
  const [mode, setMode] = useState('mock'); // 'mock' ($0) or 'live' (IRIS 5)
  const [model, setModel] = useState('iris.5.glimpse');
  const [accessibleMode, setAccessibleMode] = useState(false);

  // Camera, Upload Playback & MediaPipe state
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const trackerRef = useRef(new NonManualTracker());
  const rafRef = useRef(null);
  const recordingFlagRef = useRef(false);

  const [cameraOn, setCameraOn] = useState(false);
  const [uploadedPreviewUrl, setUploadedPreviewUrl] = useState(null);
  const [analyzingUpload, setAnalyzingUpload] = useState(false);
  const [trackerReady, setTrackerReady] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [liveCues, setLiveCues] = useState({
    smile: 0,
    brow_furrow: 0,
    eye_wide: 0,
    signing_energy: 0,
  });

  // Translation, Voice & History state
  const [transcript, setTranscript] = useState('');
  const [voiceId, setVoiceId] = useState('serena');
  const [emotion, setEmotion] = useState('neutral');
  const [emotionInfo, setEmotionInfo] = useState(null);
  const [signVoiceAudio, setSignVoiceAudio] = useState(null);
  const [robotAudio, setRobotAudio] = useState(null);
  const [ttsEngineUsed, setTtsEngineUsed] = useState('');
  const [isSpeakingAloud, setIsSpeakingAloud] = useState(false);
  const [history, setHistory] = useState([]);
  const [copiedId, setCopiedId] = useState(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch(apiUrl('/api/health'))
      .then((r) => r.json())
      .then((data) => {
        setHealth(data);
        if (data.default_model) setModel(data.default_model);
      })
      .catch(() => setErrorMsg('Backend not reachable yet. Start FastAPI on port 8000.'));

    fetch(apiUrl('/api/demos'))
      .then((r) => r.json())
      .then((data) => {
        setDemos(data.demos || []);
        setSampleVideos(data.sample_videos || []);
      })
      .catch(() => {});

    return () => {
      stopCamera();
    };
  }, []);

  // Countdown timer while recording (protects credits by capping clips at 15s)
  useEffect(() => {
    if (!isRecording) return undefined;
    const interval = setInterval(() => {
      setRecordSeconds((prev) => {
        if (prev + 1 >= MAX_RECORD_SECONDS) {
          stopRecording();
          return MAX_RECORD_SECONDS;
        }
        return prev + 1;
      });
    }, 1000);
    return () => clearInterval(interval);
  }, [isRecording]);

  const startCamera = async () => {
    setErrorMsg('');
    if (uploadedPreviewUrl) {
      URL.revokeObjectURL(uploadedPreviewUrl);
      setUploadedPreviewUrl(null);
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 960, height: 600, facingMode: 'user' },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.src = '';
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraOn(true);
      setStatusMsg('Camera active. Loading local MediaPipe expression & hand tracker ($0)...');

      const ok = await trackerRef.current.init();
      setTrackerReady(ok);
      setStatusMsg(
        ok
          ? 'Ready! Keep your face and hands inside the dashed guide and press Start Signing.'
          : 'Camera ready (MediaPipe tracker unavailable in this browser — text emotion will still work).'
      );

      const loop = () => {
        if (videoRef.current && trackerRef.current.ready && streamRef.current) {
          const cue = trackerRef.current.processFrame(
            videoRef.current,
            performance.now(),
            recordingFlagRef.current
          );
          if (cue) setLiveCues(cue);
        }
        rafRef.current = requestAnimationFrame(loop);
      };
      rafRef.current = requestAnimationFrame(loop);
    } catch (err) {
      setErrorMsg(`Could not access webcam: ${err.message}`);
    }
  };

  const stopCamera = () => {
    if (rafRef.current) cancelAnimationFrame(rafRef.current);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOn(false);
    setIsRecording(false);
    recordingFlagRef.current = false;
  };

  const startRecording = () => {
    if (!streamRef.current) return;
    setErrorMsg('');
    setSignVoiceAudio(null);
    setRobotAudio(null);
    chunksRef.current = [];
    trackerRef.current.resetRecording();

    const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp8')
      ? 'video/webm;codecs=vp8'
      : 'video/webm';
    const recorder = new MediaRecorder(streamRef.current, { mimeType });
    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
    };
    recorder.onstop = async () => {
      const blob = new Blob(chunksRef.current, { type: mimeType });
      const cuesSummary = trackerRef.current.summarizeRecording();
      await sendVideoForTranslation(blob, 'signed_clip.webm', cuesSummary);
    };

    recorderRef.current = recorder;
    recorder.start(250);
    setRecordSeconds(0);
    setIsRecording(true);
    recordingFlagRef.current = true;
    setStatusMsg('Recording ASL clip + capturing facial expressions & signing speed...');
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    setIsRecording(false);
    recordingFlagRef.current = false;
  };

  /**
   * Play an uploaded ASL video in the stage and extract REAL MediaPipe
   * facial affect + hand energy cues across its frames before calling IRIS 5!
   */
  const extractCuesFromUploadedVideo = async (file) => {
    stopCamera();
    if (uploadedPreviewUrl) URL.revokeObjectURL(uploadedPreviewUrl);
    const objUrl = URL.createObjectURL(file);
    setUploadedPreviewUrl(objUrl);
    setAnalyzingUpload(true);
    setStatusMsg('Running local MediaPipe Face & Hand analysis on uploaded ASL clip ($0)...');

    const ok = await trackerRef.current.init();
    setTrackerReady(ok);
    trackerRef.current.resetRecording();

    const videoEl = videoRef.current;
    if (!videoEl) {
      setAnalyzingUpload(false);
      return { captured: false, smile: 0.15, brow_furrow: 0.1, eye_wide: 0.15, signing_energy: 0.4 };
    }

    videoEl.srcObject = null;
    videoEl.src = objUrl;
    videoEl.muted = true;
    videoEl.currentTime = 0;

    return new Promise((resolve) => {
      let finished = false;
      let scanRaf = null;
      const startTime = performance.now();

      const finish = () => {
        if (finished) return;
        finished = true;
        if (scanRaf) cancelAnimationFrame(scanRaf);
        videoEl.onended = null;
        videoEl.onerror = null;
        setAnalyzingUpload(false);
        resolve(trackerRef.current.summarizeRecording());
      };

      const step = () => {
        if (finished) return;
        if (trackerRef.current.ready && !videoEl.paused && !videoEl.ended) {
          const cue = trackerRef.current.processFrame(videoEl, performance.now(), true);
          if (cue) setLiveCues(cue);
        }
        // Cap MediaPipe scan at 8 seconds so long uploads don't stall UX
        if (performance.now() - startTime > 8000 || videoEl.ended) {
          finish();
          return;
        }
        scanRaf = requestAnimationFrame(step);
      };

      videoEl.onended = finish;
      videoEl.onerror = finish;
      videoEl
        .play()
        .then(() => {
          scanRaf = requestAnimationFrame(step);
        })
        .catch(finish);
    });
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg('');
    setBusy(true);
    try {
      const cuesSummary = await extractCuesFromUploadedVideo(file);
      await sendVideoForTranslation(file, file.name, cuesSummary);
    } finally {
      setBusy(false);
      e.target.value = '';
    }
  };

  const sendVideoForTranslation = async (
    blobOrFile,
    filename,
    cuesSummary,
    overrideOpts = {}
  ) => {
    const activeMode = overrideOpts.mode || mode;
    const activeModel = overrideOpts.model || model;
    const activeVoice = overrideOpts.voiceId || voiceId;

    setBusy(true);
    setErrorMsg('');
    setStatusMsg(
      activeMode === 'live'
        ? `Uploading clip to Sign-Speak IRIS 5 (${activeModel})...`
        : 'Running local Mock Mode ($0 credits) with your real MediaPipe cues...'
    );

    try {
      const form = new FormData();
      form.append('video', blobOrFile, filename);
      form.append('visual_cues', JSON.stringify(cuesSummary));
      form.append('model', activeModel);
      form.append('mode', activeMode);

      const res = await fetch(apiUrl('/api/translate'), { method: 'POST', body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Translation failed');

      setTranscript(data.transcript);
      setEmotion(data.emotion_analysis.emotion);
      setEmotionInfo(data.emotion_analysis);
      setHealth((prev) =>
        prev
          ? {
              ...prev,
              live_calls_used: data.live_calls_used ?? prev.live_calls_used,
            }
          : prev
      );

      setStatusMsg(
        data.cached
          ? `Translated (${data.model}, cached — $0.00). Synthesizing expressive speech...`
          : `Translated via ${data.model} (est. $${data.estimated_cost_usd}). Synthesizing speech...`
      );

      await synthesizeSpeech(
        data.transcript,
        activeVoice,
        data.emotion_analysis.emotion,
        data.emotion_analysis.prosody
      );
    } catch (err) {
      setErrorMsg(err.message);
      setStatusMsg('');
    } finally {
      setBusy(false);
    }
  };

  const runSampleVideo = async (clip) => {
    setErrorMsg('');
    setBusy(true);
    try {
      setMode('live');
      setModel(clip.model || 'iris.5.glance');
      if (clip.suggested_voice) setVoiceId(clip.suggested_voice);
      setStatusMsg(`Loading pre-recorded 720p ASL clip: ${clip.title}...`);

      const resp = await fetch(apiUrl(clip.video_url));
      if (!resp.ok) throw new Error(`Could not load sample clip ${clip.filename}`);
      const blob = await resp.blob();
      const file = new File([blob], clip.filename, { type: 'video/mp4' });

      const cuesSummary = await extractCuesFromUploadedVideo(file);
      await sendVideoForTranslation(file, clip.filename, cuesSummary, {
        mode: 'live',
        model: clip.model || 'iris.5.glance',
        voiceId: clip.suggested_voice || voiceId,
      });
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const synthesizeSpeech = async (textVal, selectedVoice, selectedEmotion, customProsody = null) => {
    if (!textVal.trim()) return;
    setBusy(true);
    setErrorMsg('');
    try {
      const res = await fetch(apiUrl('/api/synthesize'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: textVal,
          voice_id: selectedVoice,
          emotion: selectedEmotion,
          prosody: customProsody,
          compare_robot: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Speech synthesis failed');

      const svUrl = apiUrl(data.signvoice_audio_url);
      const rbUrl = data.robot_audio_url ? apiUrl(data.robot_audio_url) : null;
      setSignVoiceAudio(svUrl);
      setRobotAudio(rbUrl);
      setTtsEngineUsed(data.tts_engine || '');
      setStatusMsg(
        `Speech ready (${data.tts_engine || 'SignVoice'})! Compare Flat Robot TTS vs. SignVoice below.`
      );

      setHistory((prev) => [
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          transcript: textVal,
          voiceId: selectedVoice,
          emotion: selectedEmotion,
          engine: data.tts_engine || 'SignVoice',
          audioUrl: svUrl,
        },
        ...prev.slice(0, 9),
      ]);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const loadDemoScenario = async (demo) => {
    setErrorMsg('');
    setTranscript(demo.transcript);
    setLiveCues(demo.visual_cues);
    setEmotion(demo.emotion_analysis.emotion);
    setEmotionInfo(demo.emotion_analysis);
    const chosenVoice = demo.suggested_voice || voiceId;
    setVoiceId(chosenVoice);
    await synthesizeSpeech(
      demo.transcript,
      chosenVoice,
      demo.emotion_analysis.emotion,
      demo.emotion_analysis.prosody
    );
  };

  const copyText = (id, textToCopy) => {
    navigator.clipboard?.writeText(textToCopy);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const voices = health?.voices || [];
  const showVideoEl = cameraOn || Boolean(uploadedPreviewUrl);

  return (
    <div className={`app-shell ${accessibleMode ? 'accessible-mode' : ''}`}>
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">
            <Volume2 size={24} />
          </div>
          <div>
            <h1>SignVoice</h1>
            <p>Expressive, Emotion-Aware Sign-to-Speech · Powered by IRIS 5</p>
          </div>
        </div>

        <div className="controls-bar">
          <button
            className={`a11y-btn ${accessibleMode ? 'on' : ''}`}
            onClick={() => setAccessibleMode((v) => !v)}
            title="Toggle High-Contrast & Large Text Mode"
          >
            A+ {accessibleMode ? 'Accessible ON' : 'Accessible'}
          </button>

          <div
            className="pill-toggle"
            title="Use Mock Mode ($0) while testing UI, switch to Live IRIS 5 for real ASL clips"
          >
            <button
              className={mode === 'mock' ? 'active' : ''}
              onClick={() => setMode('mock')}
            >
              Mock ($0)
            </button>
            <button
              className={mode === 'live' ? 'active-live' : ''}
              onClick={() => setMode('live')}
            >
              Live IRIS 5
            </button>
          </div>

          <select
            className="select-input"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            aria-label="IRIS 5 Model Tier"
          >
            <option value="iris.5.glimpse">Glimpse ($0.05/min)</option>
            <option value="iris.5.glance">Glance ($0.125/min)</option>
            <option value="iris.5.view">View ($0.20/min)</option>
            <option value="iris.5.gaze">Gaze ($0.30/min)</option>
          </select>

          <div className="credit-badge">
            Live Calls: {health?.live_calls_used ?? 0} / {health?.max_live_calls ?? 25}
          </div>
        </div>
      </header>

      <main className="main-grid">
        {/* LEFT COLUMN: Camera / Uploaded Clip, Non-Manual Markers HUD, Demo Presets */}
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">
              <Camera size={18} /> 1. Sign Capture & Expression HUD
            </h2>
            <span className="subtle-tag">
              {trackerReady ? 'MediaPipe Active ($0)' : 'Local Tracker'}
            </span>
          </div>

          <div
            className={`video-stage ${isRecording ? 'recording' : ''} ${
              analyzingUpload ? 'analyzing' : ''
            }`}
          >
            <video
              ref={videoRef}
              playsInline
              muted
              className={cameraOn ? 'mirrored' : ''}
              style={{ display: showVideoEl ? 'block' : 'none' }}
            />
            {!showVideoEl && (
              <div className="camera-placeholder">
                <Camera size={38} />
                <div>
                  <strong>Start your camera</strong> or upload any 720p ASL video clip
                </div>
                <div style={{ fontSize: '0.82rem' }}>
                  MediaPipe extracts facial expression & signing speed locally ($0). Clips are cached by SHA-256 so you never waste credits.
                </div>
              </div>
            )}
            {cameraOn && (
              <div className="framing-guide">
                <span>Keep face & hands inside frame (720p+)</span>
              </div>
            )}
            {isRecording && (
              <div className="rec-banner">
                <span className="rec-dot" />
                SIGNING · {recordSeconds}s / {MAX_RECORD_SECONDS}s
              </div>
            )}
            {analyzingUpload && (
              <div className="rec-banner scan">
                <span className="rec-dot" />
                SCANNING FACIAL AFFECT & SIGNING ENERGY...
              </div>
            )}
          </div>

          <div className="action-row">
            {!cameraOn ? (
              <button className="btn btn-primary" onClick={startCamera} disabled={busy}>
                <Camera size={16} /> Enable Camera
              </button>
            ) : !isRecording ? (
              <button className="btn btn-primary" onClick={startRecording} disabled={busy}>
                <Mic size={16} /> Start Signing (Max {MAX_RECORD_SECONDS}s)
              </button>
            ) : (
              <button className="btn btn-danger" onClick={stopRecording}>
                <Square size={16} /> Stop & Translate
              </button>
            )}

            <label className="btn btn-secondary">
              <Upload size={16} /> Upload ASL Clip
              <input
                type="file"
                accept="video/*"
                onChange={handleFileUpload}
                style={{ display: 'none' }}
                disabled={busy}
              />
            </label>
          </div>

          {/* Live Non-Manual Marker Meters */}
          <div className="hud-grid">
            <div className="meter-box">
              <div className="meter-label">
                <span>Smile / Warmth</span>
                <span>{Math.round((liveCues.smile || 0) * 100)}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${Math.min(100, (liveCues.smile || 0) * 100)}%` }}
                />
              </div>
            </div>
            <div className="meter-box">
              <div className="meter-label">
                <span>Brow Furrow / Intensity</span>
                <span>{Math.round((liveCues.brow_furrow || 0) * 100)}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${Math.min(100, (liveCues.brow_furrow || 0) * 100)}%` }}
                />
              </div>
            </div>
            <div className="meter-box">
              <div className="meter-label">
                <span>Eye Widening / Alertness</span>
                <span>{Math.round((liveCues.eye_wide || 0) * 100)}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${Math.min(100, (liveCues.eye_wide || 0) * 100)}%` }}
                />
              </div>
            </div>
            <div className="meter-box">
              <div className="meter-label">
                <span>Signing Energy / Speed</span>
                <span>{Math.round((liveCues.signing_energy || 0) * 100)}%</span>
              </div>
              <div className="meter-track">
                <div
                  className="meter-fill"
                  style={{ width: `${Math.min(100, (liveCues.signing_energy || 0) * 100)}%` }}
                />
              </div>
            </div>
          </div>

          {/* 1-Click Pre-Recorded 720p ASL Videos (Full MediaPipe + IRIS 5 + Qwen3-TTS Pipeline!) */}
          {sampleVideos.length > 0 && (
            <div style={{ marginTop: 18 }}>
              <div className="card-header" style={{ marginBottom: 6 }}>
                <h3 className="card-title" style={{ fontSize: '0.92rem' }}>
                  <Camera size={15} /> Pre-Recorded 720p ASL Videos (1-Click Full Pipeline · Cached $0)
                </h3>
              </div>
              <div className="demo-grid">
                {sampleVideos.map((clip) => (
                  <button
                    key={clip.id}
                    className="demo-btn"
                    style={{ borderColor: 'rgba(16, 185, 129, 0.45)' }}
                    onClick={() => runSampleVideo(clip)}
                    disabled={busy}
                  >
                    <strong>{clip.title}</strong>
                    <span>{clip.context} · Real Video → MediaPipe → IRIS 5 → TTS</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Zero-Credit Demo Scenarios */}
          <div style={{ marginTop: 18 }}>
            <div className="card-header" style={{ marginBottom: 6 }}>
              <h3 className="card-title" style={{ fontSize: '0.92rem' }}>
                <Zap size={15} /> Instant Zero-Credit Demos (For Testing & Judges)
              </h3>
            </div>
            <div className="demo-grid">
              {demos.map((d) => (
                <button
                  key={d.id}
                  className="demo-btn"
                  onClick={() => loadDemoScenario(d)}
                  disabled={busy}
                >
                  <strong>{d.title}</strong>
                  <span>
                    {d.context} · {d.emotion_analysis?.emotion}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* RIGHT COLUMN: Voice Persona Picker, Editable Transcript, Emotion Override, Audio Comparison */}
        <section className="card">
          <div className="card-header">
            <h2 className="card-title">
              <Sparkles size={18} /> 2. "My Voice" Identity & Expressive Speech
            </h2>
            <span className="subtle-tag">
              {ttsEngineUsed || health?.tts_engine || 'Qwen3-TTS / Edge-TTS'}
            </span>
          </div>

          <div style={{ fontSize: '0.82rem', color: 'var(--muted)', marginBottom: 8 }}>
            Choose how <strong>your</strong> voice sounds to the hearing world:
          </div>
          <div className="voice-grid">
            {voices.map((v) => (
              <button
                key={v.id}
                className={`voice-card ${voiceId === v.id ? 'selected' : ''}`}
                disabled={busy}
                onClick={() => {
                  setVoiceId(v.id);
                  if (transcript.trim()) {
                    synthesizeSpeech(transcript, v.id, emotion);
                  }
                }}
              >
                <strong>{v.name}</strong>
                <span>{v.tag}</span>
              </button>
            ))}
          </div>

          <div style={{ marginTop: 16 }}>
            <div className="card-header" style={{ marginBottom: 6 }}>
              <h3 className="card-title" style={{ fontSize: '0.92rem' }}>
                Preview & Edit Before Speaking
              </h3>
              {emotionInfo && (
                <span className="subtle-tag">
                  Detected: <strong>{emotionInfo.emotion}</strong> (
                  {Math.round(emotionInfo.confidence * 100)}%)
                </span>
              )}
            </div>
            <textarea
              className="transcript-box"
              placeholder="Your translated ASL text appears here — edit any word or choose a tone before speaking aloud..."
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
            />

            <div className="emotion-chips">
              {EMOTIONS.map((em) => (
                <button
                  key={em}
                  className={`chip ${emotion === em ? 'active' : ''}`}
                  disabled={busy}
                  onClick={() => {
                    setEmotion(em);
                    if (transcript.trim()) {
                      synthesizeSpeech(transcript, voiceId, em);
                    }
                  }}
                >
                  {em}
                </button>
              ))}
            </div>

            {emotionInfo?.explanation && (
              <div className="fusion-note">
                <strong>Emotion Fusion:</strong> {emotionInfo.explanation}
              </div>
            )}

            <div className="action-row">
              <button
                className="btn btn-success"
                onClick={() => synthesizeSpeech(transcript, voiceId, emotion)}
                disabled={busy || !transcript.trim()}
              >
                <Volume2 size={16} /> {busy ? 'Synthesizing...' : 'Speak with SignVoice'}
              </button>

              {signVoiceAudio && (
                <a
                  className="btn btn-secondary"
                  href={signVoiceAudio}
                  download={signVoiceAudio.endsWith('.wav') ? 'signvoice_message.wav' : 'signvoice_message.mp3'}
                  style={{ textDecoration: 'none' }}
                >
                  <Download size={16} /> Download Voice Note
                </a>
              )}
            </div>
          </div>

          {/* Deaf-First Visual "Speaking Aloud" Indicator */}
          {isSpeakingAloud && (
            <div className="speaking-banner" role="status" aria-live="polite">
              <span>SPEAKING ALOUD TO ROOM / CALL...</span>
              <span className="wave-bars" aria-hidden="true">
                <span />
                <span />
                <span />
                <span />
                <span />
              </span>
            </div>
          )}

          {statusMsg && <div className="status-banner">{statusMsg}</div>}
          {errorMsg && <div className="status-banner error">{errorMsg}</div>}

          {(signVoiceAudio || robotAudio) && (
            <div className="compare-box">
              <div className="audio-card highlight">
                <h4>
                  <span>SignVoice ({voiceId})</span>
                  <span className="subtle-tag" style={{ textTransform: 'capitalize' }}>
                    {emotion}
                  </span>
                </h4>
                {signVoiceAudio && (
                  <audio
                    key={signVoiceAudio}
                    controls
                    autoPlay
                    src={signVoiceAudio}
                    onPlay={() => setIsSpeakingAloud(true)}
                    onPause={() => setIsSpeakingAloud(false)}
                    onEnded={() => setIsSpeakingAloud(false)}
                  />
                )}
              </div>

              <div className="audio-card">
                <h4>
                  <span>Standard Robot TTS</span>
                  <span className="subtle-tag">Flat Baseline</span>
                </h4>
                {robotAudio && <audio key={robotAudio} controls src={robotAudio} />}
              </div>
            </div>
          )}
        </section>
      </main>

      {/* BOTTOM SECTION: Recent Voice Notes & Meeting Log */}
      {history.length > 0 && (
        <section className="card history-card">
          <div className="card-header">
            <h2 className="card-title">
              <History size={18} /> 3. Recent Voice Notes & Meeting Log
            </h2>
            <span className="subtle-tag">{history.length} saved this session</span>
          </div>
          <div className="history-list">
            {history.map((item) => (
              <div key={item.id} className="history-item">
                <div style={{ flex: '1 1 320px' }}>
                  <div className="history-meta">
                    <span className="subtle-tag">{item.timestamp}</span>
                    <span className="subtle-tag" style={{ textTransform: 'capitalize' }}>
                      {item.voiceId} · {item.emotion}
                    </span>
                    <span className="subtle-tag">{item.engine}</span>
                  </div>
                  <p className="history-text">{item.transcript}</p>
                </div>

                <div className="history-actions">
                  <audio controls src={item.audioUrl} />
                  <button
                    className="btn btn-secondary"
                    style={{ padding: '7px 10px', fontSize: '0.8rem' }}
                    onClick={() => copyText(item.id, item.transcript)}
                  >
                    {copiedId === item.id ? <Check size={14} /> : <Copy size={14} />}
                    {copiedId === item.id ? 'Copied' : 'Copy'}
                  </button>
                  <a
                    className="btn btn-secondary"
                    style={{ padding: '7px 10px', fontSize: '0.8rem', textDecoration: 'none' }}
                    href={item.audioUrl}
                    download={`signvoice_${item.id}.${item.audioUrl.endsWith('.wav') ? 'wav' : 'mp3'}`}
                  >
                    <Download size={14} />
                  </a>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
