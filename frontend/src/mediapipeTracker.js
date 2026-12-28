import { FaceLandmarker, HandLandmarker, FilesetResolver } from '@mediapipe/tasks-vision';

export class NonManualTracker {
  constructor() {
    this.faceLandmarker = null;
    this.handLandmarker = null;
    this.ready = false;
    this.loading = false;
    this.prevHandPoints = null;
    this.samples = [];
  }

  async init() {
    if (this.ready || this.loading) return this.ready;
    this.loading = true;
    try {
      const vision = await FilesetResolver.forVisionTasks(
        'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.17/wasm'
      );

      this.faceLandmarker = await FaceLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath:
            'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
          delegate: 'GPU',
        },
        outputFaceBlendshapes: true,
        runningMode: 'VIDEO',
        numFaces: 1,
      });

      this.handLandmarker = await HandLandmarker.createFromOptions(vision, {
        baseOptions: {
          modelAssetPath:
            'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
          delegate: 'GPU',
        },
        runningMode: 'VIDEO',
        numHands: 2,
      });

      this.ready = true;
    } catch (err) {
      console.warn('MediaPipe initialization fell back to manual/demo cues:', err);
      this.ready = false;
    } finally {
      this.loading = false;
    }
    return this.ready;
  }

  resetRecording() {
    this.samples = [];
    this.prevHandPoints = null;
  }

  processFrame(videoEl, timestampMs, isRecording = false) {
    if (!this.ready || !videoEl || videoEl.readyState < 2) {
      return null;
    }

    let smile = 0;
    let browFurrow = 0;
    let eyeWide = 0;
    let signingEnergy = 0;

    try {
      const faceRes = this.faceLandmarker.detectForVideo(videoEl, timestampMs);
      const shapes = faceRes?.faceBlendshapes?.[0]?.categories;
      if (shapes && shapes.length) {
        const map = {};
        for (const c of shapes) {
          map[c.categoryName] = c.score;
        }
        smile = ((map.mouthSmileLeft || 0) + (map.mouthSmileRight || 0)) / 2;
        browFurrow = ((map.browDownLeft || 0) + (map.browDownRight || 0)) / 2;
        eyeWide = ((map.eyeWideLeft || 0) + (map.eyeWideRight || 0)) / 2;
      }

      const handRes = this.handLandmarker.detectForVideo(videoEl, timestampMs);
      const hands = handRes?.landmarks || [];
      if (hands.length > 0) {
        const currentPoints = hands.map((h) => h[9] || h[0]); // middle MCP / wrist
        if (this.prevHandPoints && this.prevHandPoints.length > 0) {
          let totalDist = 0;
          const count = Math.min(currentPoints.length, this.prevHandPoints.length);
          for (let i = 0; i < count; i++) {
            const dx = currentPoints[i].x - this.prevHandPoints[i].x;
            const dy = currentPoints[i].y - this.prevHandPoints[i].y;
            totalDist += Math.hypot(dx, dy);
          }
          // Scale frame-to-frame normalized displacement into 0..1 energy
          signingEnergy = Math.min(1, (totalDist / Math.max(count, 1)) * 14);
        }
        this.prevHandPoints = currentPoints;
      } else {
        this.prevHandPoints = null;
      }
    } catch {
      return null;
    }

    const frameCue = {
      smile: Number(smile.toFixed(3)),
      brow_furrow: Number(browFurrow.toFixed(3)),
      eye_wide: Number(eyeWide.toFixed(3)),
      signing_energy: Number(signingEnergy.toFixed(3)),
      captured: true,
    };

    if (isRecording) {
      this.samples.push(frameCue);
    }
    return frameCue;
  }

  summarizeRecording() {
    if (!this.samples.length) {
      return {
        captured: false,
        smile: 0.15,
        brow_furrow: 0.1,
        eye_wide: 0.15,
        signing_energy: 0.35,
      };
    }

    // Use 80th percentile so brief expressive peaks aren't washed out by idle start/end frames
    const p80 = (key) => {
      const vals = this.samples.map((s) => s[key]).sort((a, b) => a - b);
      const idx = Math.min(vals.length - 1, Math.floor(vals.length * 0.8));
      return Number(vals[idx].toFixed(3));
    };

    return {
      captured: true,
      smile: p80('smile'),
      brow_furrow: p80('brow_furrow'),
      eye_wide: p80('eye_wide'),
      signing_energy: p80('signing_energy'),
    };
  }
}
