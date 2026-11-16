import { rayPolygonIntersect, isPointInConvexPolygon } from './interseccion.js';
const EMA_ALPHA = 0.25;
const REGION_CHANGE_FRAMES = 5;
export class BoardGrounding {
  constructor(homography, coordSystem) {
    this.homography  = homography;
    this.coordSystem = coordSystem;
    this._smoothed          = null;
    this._lastRegion        = null;
    this._pendingRegion     = null;
    this._pendingRegionCount = 0;
    this._regionChangeFrames = REGION_CHANGE_FRAMES;
  }
  setRegionDebounce(n) {
    this._regionChangeFrames = Math.max(1, Math.round(n));
  }
  project(result, canvasWidth, canvasHeight, corners, forceRay = false) {
    if (!result.isGesture || !result.vector || !result.origin) {
      if (this._smoothed) {
        this._smoothed = { x: this._smoothed.x * 0.95, y: this._smoothed.y * 0.95 };
      }
      return null;
    }
    if (!this.homography.isReady || !corners || corners.length !== 4) return null;
    const origin = {
      x: result.origin.x * canvasWidth,
      y: result.origin.y * canvasHeight,
    };
    const rawDx = result.vector.x * canvasWidth;
    const rawDy = result.vector.y * canvasHeight;
    const mag   = Math.hypot(rawDx, rawDy);
    if (mag < 1e-9) return null;
    const dir = { x: rawDx / mag, y: rawDy / mag };
    const indexH = result.handsReliable && result.armData?.points?.indexH;
    const indexPx = indexH
      ? { x: indexH.x * canvasWidth, y: indexH.y * canvasHeight }
      : null;
    const fingertipInside = !forceRay && indexPx ? isPointInConvexPolygon(indexPx, corners) : false;
    let hitPx;
    let hitT = null;
    if (fingertipInside) {
      hitPx = indexPx;
    } else {
      const rayHit = rayPolygonIntersect(origin, dir, corners);
      if (!rayHit) return null;
      hitPx = { x: rayHit.x, y: rayHit.y };
      hitT  = rayHit.t;
    }
    const rectPt = this.homography.transformPoint(hitPx.x, hitPx.y);
    const { xn, yn } = this.coordSystem.normalize(
      rectPt.x, rectPt.y,
      this.homography.rectWidth,
      this.homography.rectHeight,
    );
    if (this._smoothed) {
      this._smoothed = {
        x: EMA_ALPHA * xn + (1 - EMA_ALPHA) * this._smoothed.x,
        y: EMA_ALPHA * yn + (1 - EMA_ALPHA) * this._smoothed.y,
      };
    } else {
      this._smoothed = { x: xn, y: yn };
    }
    const rawRegion = this.coordSystem.classifyRegion(this._smoothed.x, this._smoothed.y);
    let stableRegion;
    if (this._lastRegion === null) {
      stableRegion             = rawRegion;
      this._lastRegion         = rawRegion;
      this._pendingRegion      = null;
      this._pendingRegionCount = 0;
    } else if (rawRegion.col === this._lastRegion.col && rawRegion.row === this._lastRegion.row) {
      stableRegion             = rawRegion;
      this._pendingRegion      = null;
      this._pendingRegionCount = 0;
    } else {
      if (this._pendingRegion &&
          rawRegion.col === this._pendingRegion.col &&
          rawRegion.row === this._pendingRegion.row) {
        this._pendingRegionCount++;
      } else {
        this._pendingRegion      = rawRegion;
        this._pendingRegionCount = 1;
      }
      if (this._pendingRegionCount >= this._regionChangeFrames) {
        stableRegion             = rawRegion;
        this._lastRegion         = rawRegion;
        this._pendingRegion      = null;
        this._pendingRegionCount = 0;
      } else {
        stableRegion = this._lastRegion;
      }
    }
    return {
      hitPx:   { x: hitPx.x,  y: hitPx.y  },
      rectPx:  { x: rectPt.x, y: rectPt.y },
      xn,
      yn,
      smoothed: { ...this._smoothed },
      region:  stableRegion,
      fingertipDirect: fingertipInside,
      t: hitT,
    };
  }
  reset() {
    this._smoothed          = null;
    this._lastRegion        = null;
    this._pendingRegion     = null;
    this._pendingRegionCount = 0;
  }
}
