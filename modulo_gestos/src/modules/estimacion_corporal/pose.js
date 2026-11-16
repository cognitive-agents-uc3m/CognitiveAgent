import { PoseLandmarker } from
  'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs';
import { getVisionResolver } from './vision.js';
const MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task';
export class PoseEstimator {
  constructor() {
    this._landmarker = null;
  }
  async init(mode = 'VIDEO') {
    const vision = await getVisionResolver();
    this._landmarker = await PoseLandmarker.createFromOptions(vision, {
      baseOptions: {
        modelAssetPath: MODEL_URL,
        delegate: 'GPU',
      },
      runningMode: mode,
      numPoses: 1,
      minPoseDetectionConfidence: 0.5,
      minPosePresenceConfidence:  0.5,
      minTrackingConfidence:      0.5,
    });
    this._mode = mode;
  }
  detect(source, timestampMs) {
    if (!this._landmarker) return null;
    return this._mode === 'IMAGE'
      ? this._landmarker.detect(source)
      : this._landmarker.detectForVideo(source, timestampMs);
  }
  get isReady() { return this._landmarker !== null; }
  dispose() {
    this._landmarker?.close();
    this._landmarker = null;
  }
}
