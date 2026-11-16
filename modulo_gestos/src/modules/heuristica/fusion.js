import { normalize2D, scale2D, add2D, magnitude2D } from './vectores.js';
const BASE_WEIGHTS = {
  shoulderElbow: 0.35,
  shoulderWrist: 0.15,
  elbowWrist:    0.35,
  wristIndex:    0.15,
};
const HANDS_WEIGHTS = {
  shoulderElbow: 0.10,
  shoulderWrist: 0.05,
  elbowWrist:    0.25,
  wristIndex:    0.60,
};
export function fuseVectors(vectors, visibility, hasHands, handsReliable = false) {
  const VIS_MIN        = 0.4;
  const VIS_INDEX_H    = 0.35;
  const VIS_INDEX_POSE = 0.15;
  const useBase   = vectors.shoulderElbow !== null && visibility.shoulder >= VIS_MIN && visibility.elbow >= VIS_MIN;
  const useSW     = vectors.shoulderWrist !== null && visibility.wrist    >= VIS_MIN;
  const useEW     = vectors.elbowWrist    !== null && visibility.elbow    >= VIS_MIN && visibility.wrist >= VIS_MIN;
  const useIndex  = vectors.wristIndex    !== null &&
    (hasHands ? visibility.index >= VIS_INDEX_H : visibility.index >= VIS_INDEX_POSE);
  if (!useBase) {
    return { vector: null, weights: {}, mode: 'lost' };
  }
  let mode;
  if (useSW && useEW && useIndex) mode = 'full';
  else if (useSW || useEW)        mode = 'partial';
  else                            mode = 'fallback';
  const W = handsReliable ? HANDS_WEIGHTS : BASE_WEIGHTS;
  const active = {};
  active.shoulderElbow = W.shoulderElbow;
  if (useSW)    active.shoulderWrist = W.shoulderWrist;
  if (useEW)    active.elbowWrist    = W.elbowWrist;
  if (useIndex) active.wristIndex    = W.wristIndex;
  const total = Object.values(active).reduce((a, b) => a + b, 0);
  const weights = {};
  for (const [k, w] of Object.entries(active)) weights[k] = w / total;
  let fused = { x: 0, y: 0 };
  for (const [k, w] of Object.entries(weights)) {
    if (vectors[k]) fused = add2D(fused, scale2D(normalize2D(vectors[k]), w));
  }
  const mag = magnitude2D(fused);
  const vector = mag > 1e-9 ? normalize2D(fused) : null;
  return { vector, weights, mode };
}
