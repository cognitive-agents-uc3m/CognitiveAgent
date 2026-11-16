export function contentRect(box, width, height) {
  if (!(width > 0 && height > 0 && box.width > 0 && box.height > 0)) return null;
  const scale = Math.min(box.width / width, box.height / height);
  const w = width * scale, h = height * scale;
  return { left: box.left + (box.width-w)/2, top: box.top + (box.height-h)/2, width: w, height: h };
}
export function contentPoint(clientX, clientY, box, width, height) {
  const r = contentRect(box, width, height);
  if (!r) return null;
  const x = (clientX-r.left)/r.width, y = (clientY-r.top)/r.height;
  return x >= 0 && x <= 1 && y >= 0 && y <= 1 ? { x, y } : null;
}
export function coordinateLabel(point, width, height) {
  return `X=${point.x.toFixed(3)}, Y=${point.y.toFixed(3)} · píxeles: (${Math.round(point.x*(width-1))}, ${Math.round(point.y*(height-1))}) en imagen ${width}×${height}`;
}
