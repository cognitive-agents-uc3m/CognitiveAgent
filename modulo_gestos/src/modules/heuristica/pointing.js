import { extractArmVectors, computeExtensionAngle } from './vectores.js';
import { fuseVectors } from './fusion.js';
import { validateGesture, detectActiveSide } from './validacion.js';
import { normalize2D } from './vectores.js';
const EMA_ALPHA = 0.3;
const CONF_RISE            = 0.40;
const CONF_FALL            = 0.10;
const ACTIVATION_THRESHOLD = 0.45;
const HOLD_THRESHOLD       = 0.20;
const HANDS_WINDOW     = 10;
const HANDS_MIN_STABLE =  6;
const SIDE_CHANGE_FRAMES = 5;
export class PointingEstimator {
  constructor() {
    this._smoothed      = null;
    this._accumConf     = 0;
    this._gestureActive = false;
    this._lastReason    = 'lost';
    this._handStableFrames = 0;
    this._lastSide         = null;
    this._pendingSide      = null;
    this._pendingSideCount = 0;
  }
  estimate(poseLandmarks, hands, side = 'auto', singleFrame = false) {
    const rawSide = side === 'auto'
      ? detectActiveSide(poseLandmarks, this._lastSide)
      : side;
    let activeSide;
    if (this._lastSide === null || side !== 'auto') {
      activeSide             = rawSide;
      this._lastSide         = rawSide;
      this._pendingSide      = null;
      this._pendingSideCount = 0;
    } else if (rawSide === this._lastSide) {
      activeSide             = rawSide;
      this._pendingSide      = null;
      this._pendingSideCount = 0;
    } else {
      if (rawSide !== this._pendingSide) {
        this._pendingSide      = rawSide;
        this._pendingSideCount = 1;
      } else {
        this._pendingSideCount++;
      }
      if (this._pendingSideCount >= SIDE_CHANGE_FRAMES) {
        activeSide             = rawSide;
        this._lastSide         = rawSide;
        this._pendingSide      = null;
        this._pendingSideCount = 0;
        this._handStableFrames = 0;
      } else {
        activeSide = this._lastSide;
      }
    }
    const probeData = extractArmVectors(poseLandmarks, hands, activeSide);
    let handsReliable;
    if (singleFrame) {
      handsReliable = probeData.hasHands;
    } else {
      if (probeData.hasHands) {
        this._handStableFrames = Math.min(this._handStableFrames + 1, HANDS_WINDOW);
      } else {
        this._handStableFrames = Math.max(0, this._handStableFrames - 1);
      }
      handsReliable = this._handStableFrames >= HANDS_MIN_STABLE;
    }
    const armData = handsReliable
      ? probeData
      : extractArmVectors(poseLandmarks, null, activeSide);
    const seVec = armData.vectors.shoulderElbow;
    const ewVec = armData.vectors.elbowWrist;
    const extensionAngle = (seVec && ewVec)
      ? computeExtensionAngle(seVec, ewVec)
      : 180;
    const validation = validateGesture(armData, extensionAngle);
    const { vector: rawVector, weights, mode } = fuseVectors(
      armData.vectors,
      armData.visibility,
      armData.hasHands,
      handsReliable,
    );
    const originPt = armData.points.wristH ?? armData.points.wrist ?? armData.points.shoulder;
    const origin   = originPt ? { x: originPt.x, y: originPt.y } : null;
    if (validation.isGesture) {
      this._accumConf  = Math.min(1, this._accumConf + CONF_RISE * validation.confidence);
      this._lastReason = validation.reason;
    } else {
      this._accumConf  = Math.max(0, this._accumConf - CONF_FALL);
    }
    if (!this._gestureActive && this._accumConf >= ACTIVATION_THRESHOLD) {
      this._gestureActive = true;
    } else if (this._gestureActive && this._accumConf < HOLD_THRESHOLD) {
      this._gestureActive = false;
    }
    let vector = null;
    if (rawVector && validation.isGesture) {
      vector = this._smoothed
        ? normalize2D({
            x: EMA_ALPHA * rawVector.x + (1 - EMA_ALPHA) * this._smoothed.x,
            y: EMA_ALPHA * rawVector.y + (1 - EMA_ALPHA) * this._smoothed.y,
          })
        : normalize2D(rawVector);
      this._smoothed = vector;
    } else if (this._smoothed) {
      this._smoothed = normalize2D({
        x: this._smoothed.x * 0.9,
        y: this._smoothed.y * 0.9,
      });
    }
    if (this._gestureActive) {
      vector = vector ?? this._smoothed;
    }
    return {
      isGesture:     this._gestureActive,
      rawIsGesture:  validation.isGesture,
      confidence:    this._accumConf,
      rawConfidence: validation.confidence,
      reason:        this._gestureActive
                       ? this._lastReason
                       : (validation.reason ?? 'lost'),
      mode,
      vector,
      rawVector,
      smoothed:      this._smoothed,
      extensionAngle,
      weights,
      origin,
      armData,
      side:          activeSide,
      handsReliable,
      handStability: this._handStableFrames / HANDS_WINDOW,
    };
  }
  reset() {
    this._smoothed         = null;
    this._accumConf        = 0;
    this._gestureActive    = false;
    this._lastReason       = 'lost';
    this._handStableFrames = 0;
    this._lastSide         = null;
    this._pendingSide      = null;
    this._pendingSideCount = 0;
  }
}
