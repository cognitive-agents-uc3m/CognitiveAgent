export function isPointInConvexPolygon(pt, polygon) {
  const n = polygon.length;
  let sign = 0;
  for (let i = 0; i < n; i++) {
    const a = polygon[i];
    const b = polygon[(i + 1) % n];
    const cross = (b.x - a.x) * (pt.y - a.y) - (b.y - a.y) * (pt.x - a.x);
    if (Math.abs(cross) < 1e-9) continue;
    const s = cross > 0 ? 1 : -1;
    if (sign === 0) sign = s;
    else if (s !== sign) return false;
  }
  return true;
}
export function raySegmentIntersect(O, D, A, B) {
  const ex = B.x - A.x, ey = B.y - A.y;
  const rx = O.x - A.x, ry = O.y - A.y;
  const denom = D.x * ey - D.y * ex;
  if (Math.abs(denom) < 1e-9) return null;
  const t = (ex * ry - ey * rx) / denom;
  const s = (D.x * ry - rx * D.y) / denom;
  if (t < 0 || s < -1e-9 || s > 1 + 1e-9) return null;
  return { t, s, x: O.x + t * D.x, y: O.y + t * D.y };
}
export function rayPolygonIntersect(origin, dir, polygon) {
  const n = polygon.length;
  let best = null;
  for (let i = 0; i < n; i++) {
    const A = polygon[i];
    const B = polygon[(i + 1) % n];
    const hit = raySegmentIntersect(origin, dir, A, B);
    if (hit && (best === null || hit.t < best.t)) {
      best = { x: hit.x, y: hit.y, t: hit.t, edgeIdx: i };
    }
  }
  return best;
}
