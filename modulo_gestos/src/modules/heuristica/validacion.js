import { computeExtensionAngle, normalize2D, extractArmVectors } from './vectores.js';
const EXT_ANGLE_REF     = 150;
const MIN_PROXIMAL_VIS  = 0.4;
const MIN_WRIST_VIS     = 0.3;
const MIN_ANGLE_FROM_DOWN = 30;
const MIN_WRIST_REACH = 0.12;
export function validateGesture(armData, extensionAngle) {
  const { visibility, vectors, points } = armData;
  if (visibility.shoulder < MIN_PROXIMAL_VIS) {
    return { isGesture: false, confidence: 0, reason: 'hombro_no_visible' };
  }
  if (visibility.elbow < MIN_PROXIMAL_VIS) {
    return { isGesture: false, confidence: 0, reason: 'codo_no_visible' };
  }
  if (!vectors.shoulderElbow) {
    return { isGesture: false, confidence: 0, reason: 'vector_proximal_ausente' };
  }
  const dirVec = vectors.shoulderWrist ?? vectors.shoulderElbow;
  let angleFromDown = 180;
  if (dirVec) {
    const v = normalize2D(dirVec);
    angleFromDown = Math.acos(Math.max(-1, Math.min(1, v.y))) * (180 / Math.PI);
    if (angleFromDown < MIN_ANGLE_FROM_DOWN) {
      return { isGesture: false, confidence: 0.1, reason: 'brazo_colgante' };
    }
  }
  if (points.shoulder && points.wrist && visibility.wrist >= MIN_WRIST_VIS) {
    const elbowFar = points.elbow && Math.hypot(
      points.elbow.x - points.shoulder.x,
      points.elbow.y - points.shoulder.y,
    ) > 0.10;
    const armStraight = extensionAngle < 60;
    if (!elbowFar && !armStraight) {
      const dist = Math.hypot(
        points.wrist.x - points.shoulder.x,
        points.wrist.y - points.shoulder.y,
      );
      if (dist < MIN_WRIST_REACH) {
        return { isGesture: false, confidence: 0.1, reason: 'muneca_muy_cerca' };
      }
    }
  }
  const visScore = (visibility.shoulder + visibility.elbow) / 2;
  const extScore = 1 - Math.min(1, extensionAngle / EXT_ANGLE_REF);
  const elevScore = Math.max(0, Math.min(1,
    (angleFromDown - MIN_ANGLE_FROM_DOWN) / (90 - MIN_ANGLE_FROM_DOWN)
  ));
  const confidence = visScore * 0.5 + extScore * 0.3 + elevScore * 0.2;
  return { isGesture: true, confidence, reason: 'ok' };
}
const SIDE_SWITCH_MARGIN_ACTIVE = 0.50;
const SIDE_SWITCH_MARGIN_LOST = 0.10;
export function detectActiveSide(poseLandmarks, currentSide = null) {
  if (!poseLandmarks) return currentSide ?? 'Right';
  const scoreForSide = (side) => {
    const armData = extractArmVectors(poseLandmarks, null, side);
    const { vectors, visibility } = armData;
    const seVec = vectors.shoulderElbow;
    const ewVec = vectors.elbowWrist;
    const extensionAngle = (seVec && ewVec)
      ? computeExtensionAngle(seVec, ewVec)
      : 180;
    const { isGesture, confidence } = validateGesture(armData, extensionAngle);
    if (isGesture) return 1.0 + confidence;
    const visBase = (visibility.shoulder + visibility.elbow) / 2;
    return visBase * 0.3;
  };
  const scoreRight = scoreForSide('Right');
  const scoreLeft  = scoreForSide('Left');
  if (currentSide === null) {
    return scoreRight >= scoreLeft ? 'Right' : 'Left';
  }
  const scoreCurrent = currentSide === 'Right' ? scoreRight : scoreLeft;
  const scoreOther   = currentSide === 'Right' ? scoreLeft  : scoreRight;
  const other        = currentSide === 'Right' ? 'Left'     : 'Right';
  const currentGesturing = scoreCurrent > 1.0;
  const margin = currentGesturing ? SIDE_SWITCH_MARGIN_ACTIVE : SIDE_SWITCH_MARGIN_LOST;
  return scoreOther >= scoreCurrent + margin ? other : currentSide;
}
