import { contentPoint } from './coordinate-utils.js';
import { chooseCamera } from './camera-devices.js';
import { SelectorDeCaja, aCamara, leerCajas, puntoEnCaja, tramoEnDiapositiva } from './slide-boxes.js';
// El micrófono se graba en esta misma página (index.html, alternarAuto).
// El modo remoto (cámara y micro en otro equipo) sigue en gestures-remote.js.
const cameraSelect = document.getElementById('gesture-camera');
const cameraStatus = document.getElementById('gesture-camera-status');
const refreshCamerasButton = document.getElementById('gesture-refresh-cameras');
async function refreshCameras() {
  const devices = await navigator.mediaDevices.enumerateDevices();
  const previous = cameraSelect.value;
  cameraSelect.replaceChildren(new Option('Automática: cámara USB', ''));
  devices.filter(device => device.kind === 'videoinput').forEach((device, i) => {
    cameraSelect.add(new Option(device.label || `Cámara ${i+1} (nombre disponible al conceder permiso)`, device.deviceId));
  });
  if (previous) {
    if (!devices.some(device => device.deviceId === previous)) cameraSelect.add(new Option('Cámara seleccionada desconectada', previous));
    cameraSelect.value = previous;
  }
  return devices;
}
refreshCamerasButton.addEventListener('click', () => refreshCameras().catch(error => { cameraStatus.textContent = error.message; }));
cameraSelect.addEventListener('change', () => {
  if (stream) { stop('Cambiando de cámara. Se debe recalibrar la pizarra.'); toggleCamera(); }
});
if (navigator.mediaDevices?.enumerateDevices) {
  refreshCameras().catch(() => {});
  navigator.mediaDevices.addEventListener('devicechange', () => refreshCameras().catch(() => {}));
}
const button = document.getElementById('gesture-toggle');
const status = document.getElementById('gesture-status');
const video = document.getElementById('gesture-video');
const canvas = document.getElementById('gesture-overlay');
const ctx = canvas.getContext('2d');
let stream, pose, hands, pointing, renderer, extract;
let lastTime = -1;
const ANALYSIS_WIDTH = 640;
const analysis = document.createElement('canvas');
let frame = 0;
let generation = 0;
const calibrateButton = document.getElementById('gesture-calibrate');
const resetBoardButton = document.getElementById('gesture-reset-board');
const calibrationStatus = document.getElementById('gesture-calibration-status');
const slideImage = document.getElementById('slide-img');
const slideDescription = document.getElementById('slide-description');
const pizarraButton = document.getElementById('mode-pizarra');
const selector = new SelectorDeCaja();
let boxes = null;  // cajas de la diapositiva actual; se releen cuando cambia la descripción
new MutationObserver(() => { boxes = null; }).observe(slideDescription, { childList: true, subtree: true });
const cornerNames = ['superior izquierda', 'superior derecha', 'inferior derecha', 'inferior izquierda'];
let homography, grounding;
let corners = [], calibrating = false, boardSize = null;
let lastPublished = 0;
function updateCalibrationAvailability() {
  const ready = Boolean(stream && homography && video.readyState >= 2 && video.videoWidth && video.videoHeight);
  calibrateButton.disabled = !ready;
  return ready;
}
for (const event of ['loadeddata', 'playing', 'resize', 'emptied']) {
  video.addEventListener(event, updateCalibrationAvailability);
}
// `point` es el de la foto de la pizarra. En la diapositiva puede ser otro (el de la caja
// elegida al señalar a distancia), que llega en `slide`.
function publishPoint(point, method = '', message = '', slide = { point }) {
  window.dispatchEvent(new CustomEvent('gesture-slide-point', { detail: { point: slide.point, box: slide.box || null, method, message } }));
  const sid = document.body.dataset.sessionId;
  if (!sid) return;
  const board = {
    corners: corners.length === 4 && boardSize ? corners.map(p => ({ x: p.x/boardSize.width, y: p.y/boardSize.height })) : [],
    pointer: point ? { ...point, source: 'gesture' } : null,
  };
  fetch(`/api/pizarra/sessions/${sid}/board`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(board) }).catch(() => {});
}
function resetBoard(message = 'Sin calibración. Marca las cuatro esquinas de la diapositiva proyectada.') {
  corners = [];
  calibrating = false;
  boardSize = null;
  homography?.dispose();
  grounding?.reset();
  selector.reset();
  canvas.style.cursor = 'default';
  calibrateButton.textContent = 'Calibrar pizarra';
  resetBoardButton.disabled = true;
  calibrationStatus.textContent = message;
  publishPoint(null, '', 'pizarra sin calibrar.');
}
calibrateButton.addEventListener('click', () => {
  if (!updateCalibrationAvailability()) {
    calibrationStatus.textContent = 'Esperando una imagen de la cámara. Si no aparece, desactiva y vuelve a activar la cámara.';
    return;
  }
  if (calibrating) { resetBoard(); return; }
  resetBoard();
  calibrating = true;
  boardSize = { width: video.videoWidth, height: video.videoHeight };
  canvas.width = boardSize.width;
  canvas.height = boardSize.height;
  canvas.style.cursor = 'crosshair';
  calibrateButton.textContent = 'Cancelar calibración';
  resetBoardButton.disabled = false;
  calibrationStatus.textContent = 'Paso 1/4: pulsa la esquina superior izquierda de la diapositiva proyectada en la cámara.';
});
resetBoardButton.addEventListener('click', () => resetBoard());
canvas.addEventListener('click', event => {
  if (!calibrating || !boardSize) return;
  const p = contentPoint(event.clientX, event.clientY, canvas.getBoundingClientRect(), canvas.width, canvas.height);
  if (!p) return;
  corners.push({ x: p.x * canvas.width, y: p.y * canvas.height });
  if (corners.length < 4) {
    calibrationStatus.textContent = `Paso ${corners.length+1}/4: pulsa la esquina ${cornerNames[corners.length]} de la diapositiva proyectada.`;
    return;
  }
  try {
    homography.compute(corners, 1, 1);
    grounding.reset();
    calibrating = false;
    canvas.style.cursor = 'default';
    calibrateButton.textContent = 'Recalibrar pizarra';
    calibrationStatus.textContent = 'Pizarra calibrada. La plataforma y la pizarra deben mostrar la misma diapositiva, ocupando toda el área marcada.';
  } catch (error) { resetBoard(error.message); }
});
// Al señalar a distancia sobre la diapositiva, la línea del brazo elige una de sus cajas.
// En modo Pizarra no hay cajas y con el dedo sobre la proyección el punto ya es exacto.
function boxPoint(result, timestamp) {
  const { todas, candidatas } = boxes ??= leerCajas(slideDescription);
  const origin = { x: result.origin.x * canvas.width, y: result.origin.y * canvas.height };
  const direction = { x: result.vector.x * canvas.width, y: result.vector.y * canvas.height };
  const box = selector.actualizar(candidatas, tramoEnDiapositiva(origin, direction, corners, homography), timestamp);
  return box ? { point: puntoEnCaja(box, todas), box } : { point: null };
}
function drawBoard(result, timestamp) {
  if (boardSize && (boardSize.width !== canvas.width || boardSize.height !== canvas.height)) resetBoard('La resolución de la cámara ha cambiado. Recalibra la pizarra.');
  if (corners.length) {
    ctx.save();
    ctx.strokeStyle = '#facc15'; ctx.fillStyle = '#facc15'; ctx.lineWidth = 2;
    ctx.beginPath();
    corners.forEach((p, i) => i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y));
    if (corners.length === 4) ctx.closePath();
    ctx.stroke();
    corners.forEach((p, i) => {
      ctx.beginPath(); ctx.arc(p.x, p.y, 6, 0, Math.PI*2); ctx.fill();
      ctx.font = 'bold 18px sans-serif'; ctx.fillText(String(i+1), p.x+9, p.y-9);
    });
    ctx.restore();
  }
  if (!homography?.isReady || calibrating) return;
  const hit = grounding.project(result, canvas.width, canvas.height, corners);
  const pizarra = pizarraButton.getAttribute('aria-pressed') === 'true' || slideImage.style.display === 'none';
  let slide, marker = hit?.hitPx;
  if (!hit) { grounding.reset(); selector.reset(); }
  else if (hit.fingertipDirect || pizarra) selector.reset();
  else {
    slide = boxPoint(result, timestamp);
    marker = slide.point && aCamara(homography, slide.point);
  }
  if (marker) {
    ctx.beginPath(); ctx.arc(marker.x, marker.y, 9, 0, Math.PI*2);
    ctx.fillStyle = '#06b6d4'; ctx.fill();
  }
  if (timestamp - lastPublished < 100) return;
  lastPublished = timestamp;
  if (!hit) {
    publishPoint(null, '', result.isGesture ? 'el gesto no alcanza el área calibrada.' : 'sin gesto de apuntado.');
  } else {
    publishPoint({ x: hit.xn, y: hit.yn },
      hit.fingertipDirect ? 'dedo en proyección' : slide ? 'elemento señalado' : 'rayo al borde',
      slide && !slide.point ? 'la línea del brazo no pasa por ningún elemento reconocido.' : '', slide);
  }
}
slideImage.addEventListener('load', () => {
  grounding?.reset();
  selector.reset();
  publishPoint(null, '', 'esperando detección en la nueva diapositiva.');
});
function stop(message = 'Cámara desactivada.') {
  if (stream) window.registrarAccionProfesor?.('camara_desactivada', message);
  generation++;
  cancelAnimationFrame(frame);
  stream?.getTracks().forEach(track => track.stop());
  stream = null;
  video.srcObject = null;
  pose?.dispose(); hands?.dispose();
  pose = hands = null;
  pointing?.reset();
  resetBoard();
  calibrateButton.disabled = true;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  button.textContent = 'Activar cámara';
  button.setAttribute('aria-pressed','false');
  status.textContent = message;
}
async function toggleCamera() {
  if (stream) { stop(); return; }
  const current = ++generation;
  button.disabled = true;
  cameraSelect.disabled = refreshCamerasButton.disabled = true;
  status.textContent = 'Preparando cámara y detector…';
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Abre la aplicación en localhost o mediante HTTPS.');
    const modules = await Promise.all([
      import('/gestures/modules/estimacion_corporal/pose.js'),
      import('/gestures/modules/estimacion_corporal/hands.js'),
      import('/gestures/modules/estimacion_corporal/landmarks.js'),
      import('/gestures/modules/heuristica/pointing.js'),
      import('/gestures/modules/heuristica/renderer.js'),
      import('/gestures/modules/homografia/planar.js'),
      import('/gestures/modules/grounding/grounding.js'),
      import('/gestures/modules/homografia/coordinates.js'),
    ]);
    if (current !== generation) return;
    const poseInstance = new modules[0].PoseEstimator();
    const handsInstance = new modules[1].HandEstimator();
    pose = poseInstance; hands = handsInstance;
    extract = modules[2].extractDeicticLandmarks;
    pointing = new modules[3].PointingEstimator();
    renderer = new modules[4].PointingRenderer();
    homography = new modules[5].PlanarHomography();
    grounding = new modules[6].BoardGrounding(homography, new modules[7].CoordinateSystem());
    const initialized = await Promise.allSettled([poseInstance.init(), handsInstance.init()]);
    if (current !== generation) { poseInstance.dispose(); handsInstance.dispose(); return; }
    const failure = initialized.find(result => result.status === 'rejected');
    if (failure) throw failure.reason;
    let devices = await refreshCameras();
    if (!devices.some(device => device.kind === 'videoinput' && device.label)) {
      const permission = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      permission.getTracks().forEach(track => track.stop());
      if (current !== generation) return;
      devices = await refreshCameras();
    }
    const selected = chooseCamera(devices, cameraSelect.value);
    const acquired = await navigator.mediaDevices.getUserMedia({ audio: false,
      video: { deviceId: { exact: selected.deviceId }, width: { ideal: 1920 }, height: { ideal: 1080 } },
    });
    if (current !== generation) { acquired.getTracks().forEach(track => track.stop()); return; }
    stream = acquired;
    cameraStatus.textContent = `Cámara activa: ${stream.getVideoTracks()[0].label || selected.label}`;
    window.registrarAccionProfesor?.('camara_activada', stream.getVideoTracks()[0].label || selected.label || '');
    stream.getVideoTracks()[0].addEventListener('ended', () => stop('La cámara se ha desconectado.'));
    video.srcObject = stream;
    await video.play();
    if (current !== generation) return;
    lastTime = -1;
    button.textContent = 'Desactivar cámara';
    button.setAttribute('aria-pressed', 'true');
    updateCalibrationAvailability();
    frame = requestAnimationFrame(draw);
  } catch (error) {
    console.error('Inicio de gestos:', error);
    cameraStatus.textContent = error.message;
    stop(error.name === 'NotAllowedError' ? 'Permiso de cámara denegado. Permite el acceso y vuelve a intentarlo.'
      : error.name === 'NotFoundError' ? 'No se ha encontrado una cámara.'
      : error.name === 'NotReadableError' ? 'La cámara está ocupada o no está disponible.'
      : 'No se pudo iniciar el detector. Comprueba el módulo de gestos, Internet y el acceso desde localhost o HTTPS.');
  } finally {
    button.disabled = false;
    cameraSelect.disabled = refreshCamerasButton.disabled = false;
  }
}
button.addEventListener('click', toggleCamera);
window.addEventListener('pagehide', () => stop());
const photoUploads = new Set();
async function photograph(requestId, sid) {
  const photo = document.createElement('canvas');
  const scale = Math.min(1, 1920/video.videoWidth, 1080/video.videoHeight);
  photo.width = Math.round(video.videoWidth*scale);
  photo.height = Math.round(video.videoHeight*scale);
  photo.getContext('2d').drawImage(video, 0, 0, photo.width, photo.height);
  const blob = await new Promise(resolve => photo.toBlob(resolve, 'image/jpeg', .92));
  if (!blob) throw new Error('No se pudo fotografiar la pizarra.');
  const form = new FormData();
  form.append('file', blob, 'pizarra.jpg');
  const response = await fetch(`/api/pizarra/sessions/${sid}/captures/${requestId}`, { method: 'POST', body: form });
  if (!response.ok && response.status !== 409) throw new Error('No se pudo enviar la foto al servidor.');
}
async function pendingPhotographs() {
  const sid = document.body.dataset.sessionId;
  try {
    if (sid && stream && video.readyState >= 2) {
      const response = await fetch(`/api/pizarra/sessions/${sid}/pending`, { cache: 'no-store' });
      if (!response.ok) throw new Error('No se pudo consultar las fotos pendientes.');
      for (const item of (await response.json()).requests) {
        if (photoUploads.has(item.request_id)) continue;
        photoUploads.add(item.request_id);
        try { await photograph(item.request_id, sid); } finally { photoUploads.delete(item.request_id); }
      }
    }
  } catch (error) {
    cameraStatus.textContent = error.message;
  } finally {
    setTimeout(pendingPhotographs, 400);
  }
}
pendingPhotographs();
function draw(timestamp) {
  if (!stream) return;
  updateCalibrationAvailability();
  try {
    if (video.readyState >= 2 && video.currentTime !== lastTime) {
      lastTime = video.currentTime;
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      // El gesto se analiza a baja resolucion; la captura completa queda para la foto de Gemini.
      const scale = Math.min(1, ANALYSIS_WIDTH/video.videoWidth);
      const width = Math.round(video.videoWidth*scale), height = Math.round(video.videoHeight*scale);
      if (analysis.width !== width || analysis.height !== height) { analysis.width = width; analysis.height = height; }
      analysis.getContext('2d').drawImage(video, 0, 0, width, height);
      const landmarks = extract(pose.detect(analysis, timestamp), hands.detect(analysis, timestamp));
      const result = pointing.estimate(landmarks.pose, landmarks.hands);
      for (const chain of [[11, 13, 15], [12, 14, 16]]) {
        ctx.beginPath();
        let connected = false;
        for (const index of chain) {
          const p = landmarks.pose?.[index];
          if (!p || (p.visibility ?? 1) < 0.5) { connected = false; continue; }
          const x = p.x * canvas.width, y = p.y * canvas.height;
          if (connected) ctx.lineTo(x, y); else ctx.moveTo(x, y);
          connected = true;
        }
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 3;
        ctx.stroke();
      }
      renderer.drawPointingRay(ctx, result, canvas.width, canvas.height);
      drawBoard(result, timestamp);
      const message = result.isGesture
        ? `Apuntado detectado · brazo ${result.side === 'Left' ? 'izquierdo' : 'derecho'}`
        : landmarks.pose ? 'Sin gesto de apuntado.' : 'Buscando al profesor…';
      if (status.textContent !== message) status.textContent = message;
    }
    frame = requestAnimationFrame(draw);
  } catch (error) {
    console.error('Detección de gestos:', error);
    stop('No se pudo continuar la detección. Puedes volver a activar la cámara.');
  }
}
