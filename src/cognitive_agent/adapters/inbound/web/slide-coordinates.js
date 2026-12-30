import { contentPoint, contentRect, coordinateLabel } from './coordinate-utils.js';
const img = document.getElementById('slide-img');
const viewer = document.getElementById('slide-viewer');
const clickOutput = document.getElementById('slide-click-coordinates');
const gestureOutput = document.getElementById('slide-gesture-coordinates');
const points = { click: null, gesture: null };
const markers = {};
for (const [source, color] of [['click', '#db2777'], ['gesture', '#0891b2']]) {
  const marker = document.createElement('div');
  marker.setAttribute('aria-hidden', 'true');
  marker.style.cssText = `display:none;position:absolute;width:20px;height:20px;border:3px solid white;border-radius:50%;background:${color};box-shadow:0 0 0 2px ${color};transform:translate(-50%,-50%);pointer-events:none;z-index:12;`;
  viewer.appendChild(marker);
  markers[source] = marker;
}
// Elemento elegido al señalar a distancia. Solo se resalta aquí, no en la proyección.
const boxMarker = document.createElement('div');
boxMarker.id = 'gesture-box';
boxMarker.setAttribute('aria-hidden', 'true');
boxMarker.style.cssText = 'display:none;position:absolute;border:3px solid #0891b2;border-radius:4px;background:rgba(8,145,178,.18);box-shadow:0 0 0 1px white;pointer-events:none;z-index:11;';
viewer.appendChild(boxMarker);
let box = null;
function available() { return img.style.display !== 'none' && img.complete && img.naturalWidth > 0; }
function render() {
  const r = available() && contentRect(img.getBoundingClientRect(), img.naturalWidth, img.naturalHeight);
  const base = viewer.getBoundingClientRect();
  for (const source of ['click', 'gesture']) {
    const p = points[source], marker = markers[source];
    marker.style.display = r && p ? 'block' : 'none';
    if (r && p) {
      marker.style.left = `${r.left-base.left-viewer.clientLeft+p.x*r.width}px`;
      marker.style.top = `${r.top-base.top-viewer.clientTop+p.y*r.height}px`;
    }
  }
  boxMarker.style.display = r && box ? 'block' : 'none';
  if (r && box) {
    boxMarker.style.left = `${r.left-base.left-viewer.clientLeft+box.x0*r.width}px`;
    boxMarker.style.top = `${r.top-base.top-viewer.clientTop+box.y0*r.height}px`;
    boxMarker.style.width = `${(box.x1-box.x0)*r.width}px`;
    boxMarker.style.height = `${(box.y1-box.y0)*r.height}px`;
  }
}
viewer.addEventListener('click', event => {
  if (event.target.closest('button') || !available()) return;
  const p = contentPoint(event.clientX, event.clientY, img.getBoundingClientRect(), img.naturalWidth, img.naturalHeight);
  if (!p) return;
  points.click = p;
  clickOutput.textContent = `Clic: ${coordinateLabel(p, img.naturalWidth, img.naturalHeight)}`;
  render();
  window.dispatchEvent(new CustomEvent('slide-pointer-click', { detail: p }));
});
// Clic hecho en la ventana de proyección: misma marca, sin volver a enviarlo al servidor.
window.addEventListener('slide-remote-click', event => {
  if (!available()) return;
  points.click = event.detail;
  clickOutput.textContent = `Clic (en la proyección): ${coordinateLabel(event.detail, img.naturalWidth, img.naturalHeight)}`;
  render();
});
window.addEventListener('gesture-slide-point', event => {
  const { point, method, message } = event.detail;
  points.gesture = available() ? point : null;
  box = points.gesture ? event.detail.box : null;
  gestureOutput.textContent = points.gesture
    ? `Gesto estimado (${method}): ${coordinateLabel(point, img.naturalWidth, img.naturalHeight)}`
    : `Gesto: ${message || 'sin punto sobre la diapositiva.'}`;
  render();
});
function clear() {
  points.click = points.gesture = box = null;
  clickOutput.textContent = 'Clic: sin selección en esta diapositiva.';
  gestureOutput.textContent = 'Gesto: esperando detección sobre la pizarra calibrada.';
  render();
}
new MutationObserver(clear).observe(img, { attributes: true, attributeFilter: ['src'] });
new ResizeObserver(render).observe(viewer);
img.addEventListener('load', render);
img.addEventListener('error', clear);
document.addEventListener('fullscreenchange', render);
