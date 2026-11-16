import { BoardGrounding } from '/web/gestos/grounding/grounding.js';
import { CoordinateSystem } from '/web/gestos/homografia/coordinates.js';
import { isPointInConvexPolygon } from '/web/gestos/grounding/interseccion.js';
import {
  CORNER_LABELS,
  PlanarHomography,
  eventToCanvasPoint,
  validateCorners,
} from '/web/gesture_calibration.js';
const RECT = 1000;
const HIT_MAX_AGE_S = 4;
const CALIBRATION_KEY = 'modulo-pizarra-calibracion';
const $ = (id) => document.getElementById(id);
const canvas = $('stage');
const ctx = canvas.getContext('2d');
const video = document.createElement('video');
video.muted = true;
video.playsInline = true;
const photo = new Image();
const hitCanvas = document.createElement('canvas');
const homography = new PlanarHomography();
const grounding = new BoardGrounding(homography, new CoordinateSystem());
const state = {
  kind: null,
  stream: null,
  objectUrl: null,
  sized: false,
  corners: null,
  calibrating: null,
  manualMode: false,
  manual: null,
  hit: null,
  landmarks: null,
  result: null,
  frame: 0,
  lastTime: -1,
  generation: 0,
};
function setStatus(message) {
  if ($('status').textContent !== message) $('status').textContent = message;
}
function notify(message) {
  $('notice').textContent = message;
}
function formatTime(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}
function clamp01(value) {
  return Math.min(1, Math.max(0, value));
}
function sourceElement() {
  return state.kind === 'photo' ? photo : video;
}
function refreshButtons() {
  const ready = Boolean(state.kind);
  $('calibrate-button').disabled = !ready;
  $('calibrate-button').setAttribute('aria-pressed', String(Boolean(state.calibrating)));
  $('manual-button').disabled = !ready || !state.corners;
  $('manual-button').setAttribute('aria-pressed', String(state.manualMode));
  $('clear-manual-button').disabled = !state.manual;
  $('camera-button').textContent = state.kind === 'camera' ? 'Detener cámara' : 'Cámara en vivo';
  $('video-controls').classList.toggle('visible', state.kind === 'video');
  canvas.style.cursor = state.calibrating || state.manualMode ? 'crosshair' : '';
}
let modulesPromise = null;
const trackers = {};
const ready = {};
function loadModules() {
  modulesPromise ??= Promise.all([
    import('/web/gestos/estimacion_corporal/pose.js'),
    import('/web/gestos/estimacion_corporal/hands.js'),
    import('/web/gestos/estimacion_corporal/landmarks.js'),
    import('/web/gestos/heuristica/pointing.js'),
    import('/web/gestos/heuristica/renderer.js'),
  ]);
  return modulesPromise;
}
function getTracker(mode) {
  trackers[mode] ??= (async () => {
    const [poseModule, handsModule, landmarks, pointing, renderer] = await loadModules();
    const pose = new poseModule.PoseEstimator();
    const hands = new handsModule.HandEstimator();
    await Promise.all([pose.init(mode), hands.init(mode)]);
    ready[mode] = {
      pose,
      hands,
      extract: landmarks.extractDeicticLandmarks,
      pointing: new pointing.PointingEstimator(),
      renderer: new renderer.PointingRenderer(),
    };
    return ready[mode];
  })();
  trackers[mode].catch(() => { delete trackers[mode]; });
  return trackers[mode];
}
function gestureFailed(error) {
  console.error('Detección de gestos:', error);
  $('gesture-toggle').checked = false;
  state.landmarks = null;
  state.result = null;
  notify('No se pudo cargar o ejecutar MediaPipe; se desactiva el gesto. Puedes marcar el punto a mano.');
}
function prepareVideoTracker() {
  if (!$('gesture-toggle').checked) return;
  setStatus('Cargando el detector de gestos…');
  getTracker('VIDEO').then(tracker => tracker.pointing.reset()).catch(gestureFailed);
}
function calibrationKey() {
  return `${state.kind}:${canvas.width}x${canvas.height}`;
}
function loadCalibration() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(CALIBRATION_KEY) || '{}');
    const corners = saved[calibrationKey()];
    if (corners && !validateCorners(corners)) return corners;
  } catch (_) {                                               }
  return null;
}
function saveCalibration(corners) {
  try {
    const saved = JSON.parse(window.localStorage.getItem(CALIBRATION_KEY) || '{}');
    saved[calibrationKey()] = corners;
    window.localStorage.setItem(CALIBRATION_KEY, JSON.stringify(saved));
  } catch (_) {                                                   }
}
function applyCalibration(corners) {
  state.corners = corners;
  state.hit = null;
  state.manual = null;
  grounding.reset();
  if (corners) homography.compute(corners, RECT, RECT);
  else homography.dispose();
  refreshButtons();
}
function calibrationPrompt() {
  return `Calibración: haz clic en la esquina ${CORNER_LABELS[state.calibrating.length]} `
    + 'de la pizarra. Esc para cancelar.';
}
function startCalibration() {
  state.manualMode = false;
  state.calibrating = [];
  notify(calibrationPrompt());
  refreshButtons();
}
function stopCalibration(message) {
  state.calibrating = null;
  notify(message || '');
  refreshButtons();
  render();
}
function addCalibrationPoint(point) {
  state.calibrating.push(point);
  if (state.calibrating.length < 4) {
    notify(calibrationPrompt());
    render();
    return;
  }
  const corners = state.calibrating;
  const problem = validateCorners(corners);
  if (problem) {
    stopCalibration(`${problem} Pulsa «Calibrar pizarra» para repetirla.`);
    return;
  }
  applyCalibration(corners);
  saveCalibration(corners);
  stopCalibration('Pizarra calibrada.');
  if (state.kind === 'photo') groundPhoto();
}
function setManualPoint(point) {
  if (!isPointInConvexPolygon(point, state.corners)) {
    notify('El punto debe estar dentro de la pizarra calibrada.');
    return;
  }
  const rect = homography.transformPoint(point.x, point.y);
  state.manual = { x: clamp01(rect.x / RECT), y: clamp01(rect.y / RECT), px: point };
  state.manualMode = false;
  notify('Punto manual marcado: tiene prioridad sobre el gesto.');
  refreshButtons();
  render();
}
canvas.addEventListener('click', (event) => {
  const point = eventToCanvasPoint(event, canvas);
  if (!point) return;
  if (state.calibrating) addCalibrationPoint(point);
  else if (state.manualMode) setManualPoint(point);
});
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape') return;
  if (state.calibrating) {
    stopCalibration(state.corners ? 'Calibración cancelada; se mantiene la anterior.' : 'Calibración cancelada.');
  } else if (state.manualMode) {
    state.manualMode = false;
    notify('');
    refreshButtons();
  }
});
function drawDot(point, colour, radius = 8) {
  ctx.fillStyle = colour;
  ctx.strokeStyle = '#fff';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(point.x, point.y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
}
function drawCalibration() {
  const points = state.calibrating || state.corners;
  if (!points || !points.length) return;
  const scale = Math.max(1, canvas.width / 900);
  ctx.save();
  ctx.strokeStyle = state.calibrating ? '#facc15' : 'rgba(255,255,255,0.85)';
  ctx.lineWidth = 2 * scale;
  ctx.setLineDash([6 * scale, 4 * scale]);
  ctx.beginPath();
  points.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
  if (points.length === 4) ctx.closePath();
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.font = `bold ${14 * scale}px system-ui, sans-serif`;
  points.forEach((p, i) => {
    drawDot(p, '#facc15', 5 * scale);
    ctx.fillStyle = '#fff';
    ctx.fillText(String(i + 1), p.x + 9 * scale, p.y - 7 * scale);
  });
  ctx.restore();
}
function drawArms() {
  const pose = state.landmarks?.pose;
  if (!pose) return;
  for (const chain of [[11, 13, 15], [12, 14, 16]]) {
    ctx.beginPath();
    let connected = false;
    for (const index of chain) {
      const p = pose[index];
      if (!p || (p.visibility ?? 1) < 0.5) { connected = false; continue; }
      const x = p.x * canvas.width;
      const y = p.y * canvas.height;
      if (connected) ctx.lineTo(x, y); else ctx.moveTo(x, y);
      connected = true;
    }
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 3;
    ctx.stroke();
  }
}
function render() {
  if (!state.kind) return;
  ctx.drawImage(sourceElement(), 0, 0, canvas.width, canvas.height);
  if ($('gesture-toggle').checked && state.result) {
    drawArms();
    ready[state.kind === 'photo' ? 'IMAGE' : 'VIDEO']
      ?.renderer.drawPointingRay(ctx, state.result, canvas.width, canvas.height);
  }
  drawCalibration();
  const scale = Math.max(1, canvas.width / 900);
  if (state.hit && hitIsFresh()) drawDot(state.hit.px, '#ef4444', 8 * scale);
  if (state.manual) drawDot(state.manual.px, '#22d3ee', 9 * scale);
}
function clockNow() {
  return state.kind === 'video' ? video.currentTime : performance.now() / 1000;
}
function hitIsFresh() {
  return state.kind === 'photo' || Math.abs(clockNow() - state.hit.t) <= HIT_MAX_AGE_S;
}
function rememberHit(hit) {
  hitCanvas.width = canvas.width;
  hitCanvas.height = canvas.height;
  hitCanvas.getContext('2d').drawImage(sourceElement(), 0, 0, canvas.width, canvas.height);
  state.hit = {
    x: clamp01(hit.smoothed.x), y: clamp01(hit.smoothed.y), px: hit.hitPx, t: clockNow(), frame: hitCanvas,
  };
}
function describeGesture() {
  if (!$('gesture-toggle').checked) return 'Detección de gesto desactivada.';
  if (!state.landmarks?.pose) return 'Buscando al profesor…';
  if (!state.result?.isGesture) return 'Sin gesto de apuntado.';
  const arm = state.result.side === 'Left' ? 'izquierdo' : 'derecho';
  if (!state.corners) return `Apuntado detectado · brazo ${arm}. Calibra la pizarra para usarlo.`;
  return state.hit && hitIsFresh()
    ? `Apuntado · brazo ${arm} · sobre la pizarra`
    : `Apuntado · brazo ${arm} · fuera de la pizarra`;
}
function pendingPointer() {
  if (state.manual) return { pointer: { x: state.manual.x, y: state.manual.y, source: 'manual' }, frame: null };
  if (state.hit && hitIsFresh()) {
    return {
      pointer: { x: state.hit.x, y: state.hit.y, source: 'gesture' },
      frame: state.kind === 'photo' ? null : state.hit.frame,
    };
  }
  return { pointer: null, frame: null };
}
function updatePointerStatus() {
  const { pointer } = pendingPointer();
  const text = !pointer ? 'Punto que se enviará: ninguno (Gemini localizará el referente por la frase).'
    : pointer.source === 'manual' ? `Punto que se enviará: manual (x=${pointer.x.toFixed(2)}, y=${pointer.y.toFixed(2)}).`
      : `Punto que se enviará: gesto (x=${pointer.x.toFixed(2)}, y=${pointer.y.toFixed(2)}).`;
  if ($('pointer-status').textContent !== text) $('pointer-status').textContent = text;
}
function resizeCanvas(width, height) {
  if (state.sized && canvas.width === width && canvas.height === height) return;
  canvas.width = width;
  canvas.height = height;
  state.sized = true;
  applyCalibration(loadCalibration());
}
function loop(timestamp, generation) {
  if (generation !== state.generation) return;
  try {
    if (video.readyState >= 2) {
      resizeCanvas(video.videoWidth, video.videoHeight);
      const tracker = ready.VIDEO;
      if ($('gesture-toggle').checked && tracker && video.currentTime !== state.lastTime) {
        state.lastTime = video.currentTime;
        const landmarks = tracker.extract(
          tracker.pose.detect(video, timestamp), tracker.hands.detect(video, timestamp),
        );
        state.landmarks = landmarks;
        state.result = tracker.pointing.estimate(landmarks.pose, landmarks.hands);
        const hit = state.corners
          ? grounding.project(state.result, canvas.width, canvas.height, state.corners)
          : null;
        if (hit) rememberHit(hit);
      }
      render();
      if (!state.calibrating && (ready.VIDEO || !$('gesture-toggle').checked)) setStatus(describeGesture());
      updatePointerStatus();
      if (state.kind === 'video') {
        $('seek').value = String(video.currentTime);
        $('time-label').textContent = `${formatTime(video.currentTime)} / ${formatTime(video.duration)}`;
      }
    }
  } catch (error) {
    gestureFailed(error);
  }
  state.frame = requestAnimationFrame(ts => loop(ts, generation));
}
function startLoop() {
  prepareVideoTracker();
  grounding.reset();
  state.lastTime = -1;
  const generation = state.generation;
  state.frame = requestAnimationFrame(ts => loop(ts, generation));
}
function stopSource() {
  state.generation++;
  cancelAnimationFrame(state.frame);
  state.stream?.getTracks().forEach(track => track.stop());
  state.stream = null;
  video.pause();
  video.srcObject = null;
  video.removeAttribute('src');
  if (state.objectUrl) URL.revokeObjectURL(state.objectUrl);
  state.objectUrl = null;
  Object.assign(state, {
    kind: null, sized: false, calibrating: null, manualMode: false, manual: null, hit: null, landmarks: null, result: null,
  });
  canvas.hidden = true;
  $('placeholder').hidden = false;
  setStatus('');
  $('pointer-status').textContent = '';
  refreshButtons();
}
function showStage(kind) {
  state.kind = kind;
  canvas.hidden = false;
  $('placeholder').hidden = true;
  notify('');
  refreshButtons();
}
async function startCamera(deviceId) {
  stopSource();
  if (!navigator.mediaDevices?.getUserMedia) {
    notify('Abre la página en localhost o mediante HTTPS para usar la cámara.');
    return;
  }
  const generation = state.generation;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: deviceId
        ? { deviceId: { exact: deviceId }, width: { ideal: 1920 }, height: { ideal: 1080 } }
        : { width: { ideal: 1920 }, height: { ideal: 1080 } },
    });
    if (generation !== state.generation) { stream.getTracks().forEach(track => track.stop()); return; }
    state.stream = stream;
    video.srcObject = stream;
    await video.play();
    showStage('camera');
    startLoop();
    await listCameras(stream.getVideoTracks()[0].getSettings().deviceId);
  } catch (error) {
    console.error('Cámara:', error);
    notify(error.name === 'NotAllowedError' ? 'Permiso de cámara denegado.'
      : error.name === 'NotFoundError' ? 'No se ha encontrado una cámara.'
        : 'No se pudo abrir la cámara.');
  }
}
async function listCameras(activeId) {
  const select = $('camera-select');
  const cameras = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput');
  select.replaceChildren(...cameras.map((camera, i) => {
    const option = new Option(camera.label || `Cámara ${i + 1}`, camera.deviceId);
    option.selected = camera.deviceId === activeId;
    return option;
  }));
  select.hidden = cameras.length < 2;
}
async function startVideo(file) {
  stopSource();
  state.objectUrl = URL.createObjectURL(file);
  video.src = state.objectUrl;
  try {
    await new Promise((resolve, reject) => {
      video.onloadeddata = resolve;
      video.onerror = () => reject(new Error('formato no compatible'));
    });
  } catch (error) {
    notify(`No se pudo abrir el vídeo: ${error.message}.`);
    stopSource();
    return;
  }
  $('seek').max = String(video.duration || 0);
  $('play-button').textContent = 'Reproducir';
  showStage('video');
  startLoop();
}
async function startPhoto(file) {
  stopSource();
  state.objectUrl = URL.createObjectURL(file);
  photo.src = state.objectUrl;
  try {
    await photo.decode();
  } catch (_) {
    notify('No se pudo abrir la foto.');
    stopSource();
    return;
  }
  showStage('photo');
  resizeCanvas(photo.naturalWidth, photo.naturalHeight);
  render();
  await detectPhoto();
}
async function detectPhoto() {
  state.landmarks = null;
  state.result = null;
  state.hit = null;
  if (!$('gesture-toggle').checked) {
    setStatus(describeGesture());
    render();
    updatePointerStatus();
    return;
  }
  const generation = state.generation;
  setStatus('Buscando el gesto en la foto…');
  try {
    const tracker = await getTracker('IMAGE');
    if (generation !== state.generation) return;
    tracker.pointing.reset();
    const landmarks = tracker.extract(tracker.pose.detect(photo), tracker.hands.detect(photo));
    const raw = tracker.pointing.estimate(landmarks.pose, landmarks.hands, 'auto', true);
    state.landmarks = landmarks;
    state.result = { ...raw, isGesture: raw.rawIsGesture, vector: raw.rawVector, confidence: raw.rawConfidence };
  } catch (error) {
    gestureFailed(error);
  }
  groundPhoto();
}
function groundPhoto() {
  grounding.reset();
  state.hit = null;
  const hit = state.result && state.corners
    ? grounding.project(state.result, canvas.width, canvas.height, state.corners)
    : null;
  if (hit) state.hit = { x: clamp01(hit.smoothed.x), y: clamp01(hit.smoothed.y), px: hit.hitPx, t: 0, frame: null };
  setStatus(describeGesture());
  render();
  updatePointerStatus();
}
function captureFrame(source) {
  const capture = document.createElement('canvas');
  capture.width = canvas.width;
  capture.height = canvas.height;
  capture.getContext('2d').drawImage(source, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => capture.toBlob(
    blob => (blob ? resolve(blob) : reject(new Error('No se pudo capturar la imagen.'))),
    'image/jpeg', 0.92,
  ));
}
async function send({ auto = false } = {}) {
  const utterance = $('utterance').value.trim();
  if (!utterance) { notify('Escribe o dicta la frase del profesor.'); return; }
  if (!state.kind) { notify('Elige primero una fuente: cámara, foto o vídeo.'); return; }
  if (!state.corners) { notify('Calibra la pizarra antes de pedir una aclaración.'); return; }
  const { pointer, frame } = pendingPointer();
  const form = new FormData();
  form.append('frame', await captureFrame(frame || sourceElement()), 'pizarra.jpg');
  form.append('corners', JSON.stringify(state.corners));
  form.append('utterance', utterance);
  form.append('pointer', pointer ? JSON.stringify(pointer) : '');
  form.append('context', $('context').value);
  form.append('subject', $('subject').value);
  form.append('force', String($('force').checked));
  const entry = createEntry(utterance, pointer);
  try {
    const response = await fetch('/api/aclarar', { method: 'POST', body: form });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || `HTTP ${response.status}`);
    fillEntry(entry, data, auto);
    if (data.clarification && $('auto-speak').checked) speak(data.clarification);
  } catch (error) {
    entry.querySelector('.chip').className = 'chip error';
    entry.querySelector('.chip').textContent = 'Error';
    entry.append(paragraph('meta', error.message));
  }
}
function paragraph(className, text) {
  const p = document.createElement('p');
  p.className = className;
  p.textContent = text;
  return p;
}
function createEntry(utterance, pointer) {
  const entry = document.createElement('article');
  entry.className = 'entry';
  const header = document.createElement('div');
  const chip = document.createElement('span');
  chip.className = 'chip';
  chip.textContent = 'Procesando…';
  const phrase = document.createElement('span');
  phrase.className = 'phrase';
  phrase.textContent = `«${utterance}»`;
  header.append(chip, phrase);
  const where = !pointer ? 'sin punto' : pointer.source === 'manual' ? 'punto manual' : 'punto del gesto';
  entry.append(header, paragraph('meta', where));
  $('history').prepend(entry);
  return entry;
}
function fillEntry(entry, data, auto) {
  const chip = entry.querySelector('.chip');
  const expressions = data.expressions.map(e => `«${e.surface}» (${e.kind})`).join(', ') || 'ninguna';
  const probability = data.probability == null ? '' : ` · p=${data.probability.toFixed(2)} (umbral ${data.threshold.toFixed(2)})`;
  const detection = `Deixis: ${expressions} · ${data.detector}${probability}`;
  if (data.skipped) {
    chip.className = 'chip skip';
    chip.textContent = 'Sin aclaración';
    if (auto) entry.classList.add('compact');
    entry.append(paragraph('meta', `${detection} · ${data.skipped}`));
    return;
  }
  chip.className = data.error ? 'chip error' : 'chip ok';
  chip.textContent = data.error ? 'Respuesta descartada' : 'Aclaración';
  entry.append(paragraph('clarification', data.clarification || data.error));
  const tokens = data.input_tokens == null ? '' : ` · ${data.input_tokens}+${data.output_tokens} tokens`;
  entry.append(paragraph('meta', `${detection} · ${data.model} · ${data.latency_ms} ms${tokens}${data.truncated ? ' · recortada' : ''}`));
  const images = document.createElement('div');
  images.className = 'images';
  data.images.forEach((src, i) => {
    const img = document.createElement('img');
    img.src = src;
    img.alt = i === 0 ? 'Pizarra rectificada enviada a Gemini' : 'Ampliación de la zona señalada';
    img.addEventListener('click', () => window.open(src, '_blank'));
    images.append(img);
  });
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'Prompt enviado';
  const pre = document.createElement('pre');
  pre.textContent = data.prompt;
  details.append(summary, pre);
  entry.append(images, details);
  if (data.clarification) {
    const listen = document.createElement('button');
    listen.type = 'button';
    listen.textContent = 'Escuchar';
    listen.addEventListener('click', () => speak(data.clarification));
    entry.append(listen);
  }
}
function speak(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = 'es-ES';
  window.speechSynthesis.speak(utterance);
}
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
function stopListening(message) {
  const current = recognition;
  recognition = null;
  current?.stop();
  $('mic-button').setAttribute('aria-pressed', 'false');
  $('mic-button').textContent = 'Dictar con micrófono';
  if (message) notify(message);
}
function startListening() {
  recognition = new Recognition();
  recognition.lang = 'es-ES';
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const transcript = event.results[i][0].transcript.trim();
      $('utterance').value = transcript;
      if (event.results[i].isFinal && transcript) send({ auto: true });
    }
  };
  recognition.onerror = (event) => {
    if (['not-allowed', 'service-not-allowed', 'network', 'audio-capture'].includes(event.error)) {
      stopListening(`Dictado detenido: ${event.error}.`);
    }
  };
  recognition.onend = () => { if (recognition) recognition.start(); };
  recognition.start();
  $('mic-button').setAttribute('aria-pressed', 'true');
  $('mic-button').textContent = 'Detener dictado';
}
if (!Recognition) {
  $('mic-button').disabled = true;
  $('mic-button').title = 'Este navegador no admite dictado; usa Chrome o Edge.';
}
$('camera-button').addEventListener('click', () => (state.kind === 'camera' ? stopSource() : startCamera()));
$('camera-select').addEventListener('change', event => startCamera(event.target.value));
$('photo-input').addEventListener('change', (event) => {
  if (event.target.files[0]) startPhoto(event.target.files[0]);
  event.target.value = '';
});
$('video-input').addEventListener('change', (event) => {
  if (event.target.files[0]) startVideo(event.target.files[0]);
  event.target.value = '';
});
document.querySelectorAll('.file-button').forEach(label => label.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); label.querySelector('input').click(); }
}));
$('calibrate-button').addEventListener('click', () => (
  state.calibrating ? stopCalibration('Calibración cancelada.') : startCalibration()
));
$('manual-button').addEventListener('click', () => {
  state.manualMode = !state.manualMode;
  notify(state.manualMode ? 'Haz clic en la pizarra donde apunta el profesor. Esc para cancelar.' : '');
  refreshButtons();
});
$('clear-manual-button').addEventListener('click', () => {
  state.manual = null;
  refreshButtons();
  render();
  updatePointerStatus();
});
$('gesture-toggle').addEventListener('change', () => {
  state.landmarks = null;
  state.result = null;
  state.hit = null;
  if (state.kind === 'photo') detectPhoto();
  else if (state.kind) prepareVideoTracker();
});
$('play-button').addEventListener('click', () => {
  if (video.paused) video.play(); else video.pause();
});
video.addEventListener('play', () => { $('play-button').textContent = 'Pausar'; });
video.addEventListener('pause', () => { $('play-button').textContent = 'Reproducir'; });
$('seek').addEventListener('input', (event) => { video.currentTime = Number(event.target.value); });
$('send-button').addEventListener('click', () => send());
$('utterance').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send(); }
});
$('mic-button').addEventListener('click', () => (recognition ? stopListening() : startListening()));
window.addEventListener('pagehide', () => { stopListening(); stopSource(); });
fetch('/api/estado')
  .then(response => response.json())
  .then(info => { $('server-info').textContent = `Modelo: ${info.modelo} · Detector: ${info.detector}`; })
  .catch(() => { $('server-info').textContent = 'Servidor no disponible'; });
refreshButtons();
