import { contentPoint } from './coordinate-utils.js';
import { configureRemoteTeacher, mediaControl } from './remote-teacher.js';
configureRemoteTeacher();
let pollingController;
const cameraSelect=document.getElementById('gesture-camera');
const cameraStatus=document.getElementById('gesture-camera-status');
async function refreshRemoteDevices(){
  const sessionId=document.body.dataset.sessionId;if(!sessionId)return;
  const state=await mediaControl(sessionId),devices=state.devices.cameras||[];
  const selected=cameraSelect.value,signature=JSON.stringify(devices);
  if(cameraSelect.dataset.devices!==signature){
    cameraSelect.replaceChildren(new Option('Automática: cámara USB',''));
    devices.filter(d=>d.device_id).forEach((d,i)=>cameraSelect.add(new Option(d.label||`Cámara ${i+1}`,d.device_id)));
    cameraSelect.value=selected;cameraSelect.dataset.devices=signature;
  }
  if(state.devices.error)cameraStatus.textContent=state.devices.error;
  else if(state.devices.camera_active)cameraStatus.textContent=`Cámara activa: ${devices.find(d=>d.device_id===state.device_id)?.label||'USB'}`;
  if(state.audio)document.getElementById('auto-status').textContent=state.devices.audio_active?'Escuchando…':'Pulsa una tecla en el portátil del alumno para activar el audio.';
}
document.getElementById('gesture-refresh-cameras').addEventListener('click',()=>refreshRemoteDevices().catch(e=>{cameraStatus.textContent=e.message;}));
cameraSelect.addEventListener('change',async()=>{if(!stream)return;try{await mediaControl(document.body.dataset.sessionId,{device_id:cameraSelect.value});resetBoard();}catch(e){cameraStatus.textContent=e.message;}});
setInterval(()=>refreshRemoteDevices().catch(()=>{}),1500);
const button = document.getElementById('gesture-toggle');
const status = document.getElementById('gesture-status');
const video = document.getElementById('gesture-video');
const canvas = document.getElementById('gesture-overlay');
const ctx = canvas.getContext('2d');
let stream, pointing, renderer;
let remoteSequence=0;
let frame = 0;
let generation = 0;
const calibrateButton = document.getElementById('gesture-calibrate');
const resetBoardButton = document.getElementById('gesture-reset-board');
const calibrationStatus = document.getElementById('gesture-calibration-status');
const slideImage = document.getElementById('slide-img');
const cornerNames = ['superior izquierda', 'superior derecha', 'inferior derecha', 'inferior izquierda'];
let homography, grounding;
let corners = [], calibrating = false, boardSize = null;
let lastPublished = 0;
function updateCalibrationAvailability() {
  const ready = Boolean(stream && homography && video.complete && video.naturalWidth && video.naturalHeight);
  calibrateButton.disabled = !ready;
  return ready;
}
for (const event of ['load', 'error']) {
  video.addEventListener(event, updateCalibrationAvailability);
}
function publishPoint(point, method = '', message = '') {
  window.dispatchEvent(new CustomEvent('gesture-slide-point', { detail: { point, method, message } }));
  const sid=document.body.dataset.sessionId;
  if(!sid)return;
  const board={corners:corners.length===4&&boardSize?corners.map(p=>({x:p.x/boardSize.width,y:p.y/boardSize.height})):[],pointer:point?{...point,source:'gesture'}:null};
  fetch(`/api/pizarra/sessions/${sid}/board`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(board)}).catch(()=>{});
}
function resetBoard(message = 'Sin calibración. Marca las cuatro esquinas de la diapositiva proyectada.') {
  corners = [];
  calibrating = false;
  boardSize = null;
  homography?.dispose();
  grounding?.reset();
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
  boardSize = { width: video.naturalWidth, height: video.naturalHeight };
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
  if (hit) {
    ctx.beginPath(); ctx.arc(hit.hitPx.x, hit.hitPx.y, 9, 0, Math.PI*2);
    ctx.fillStyle = '#06b6d4'; ctx.fill();
  } else grounding.reset();
  if (timestamp - lastPublished < 100) return;
  lastPublished = timestamp;
  if (!hit) {
    publishPoint(null, '', result.isGesture ? 'el gesto no alcanza el área calibrada.' : 'sin gesto de apuntado.');
  } else {
    publishPoint({ x: hit.xn, y: hit.yn }, hit.fingertipDirect ? 'dedo en proyección' : 'rayo al borde');
  }
}
slideImage.addEventListener('load', () => {
  grounding?.reset();
  publishPoint(null, '', 'esperando detección en la nueva diapositiva.');
});
function draw(packet, timestamp) {
  if (!stream) return;
  updateCalibrationAvailability();
  try {
    if (video.complete && video.naturalWidth) {
      canvas.width = video.naturalWidth;
      canvas.height = video.naturalHeight;
      const landmarks = { pose: packet.pose, hands: packet.hands };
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
  } catch (error) {
    console.error('Detección de gestos:', error);
    stop('No se pudo continuar la detección. Puedes volver a activar la cámara.');
  }
}
function stop(message='Cámara desactivada.') {
  generation++;
  clearTimeout(frame);
  pollingController?.abort();
  stream=null;
  video.removeAttribute('src');
  video.style.visibility='hidden';
  pointing?.reset();
  resetBoard();
  calibrateButton.disabled=true;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  button.textContent='Activar cámara';
  button.setAttribute('aria-pressed','false');
  status.textContent=message;
}
async function pollRemote(sessionId,current) {
  if(current!==generation||!stream)return;
  if(document.body.dataset.sessionId!==sessionId){stop('La clase ha cambiado. Conecta de nuevo la cámara.');return;}
  try {
    pollingController=new AbortController();
    const response=await fetch(`/api/classroom/sessions/${sessionId}/camera?since=${remoteSequence}`,{cache:'no-store',signal:pollingController.signal});
    if(!response.ok)throw new Error('No se pudo consultar la cámara de esta clase.');
    const packet=await response.json();
    if(current!==generation)return;
    if(!packet.connected){
      video.removeAttribute('src');ctx.clearRect(0,0,canvas.width,canvas.height);
      video.style.visibility='hidden';
      updateCalibrationAvailability();publishPoint(null,'','sin cámara del alumno.');
      status.textContent='Esperando cámara…';
    }else if(!packet.unchanged){
      await new Promise((resolve,reject)=>{video.onload=resolve;video.onerror=reject;video.src=packet.image;});
      if(current!==generation)return;
      remoteSequence=packet.sequence;draw(packet,performance.now());
    }
  }catch(error){
    if(current!==generation)return;
    video.removeAttribute('src');ctx.clearRect(0,0,canvas.width,canvas.height);
    video.style.visibility='hidden';
    updateCalibrationAvailability();publishPoint(null,'','sin conexión con la cámara.');
    status.textContent=error.message;
  }
  if(current===generation&&stream)frame=setTimeout(()=>pollRemote(sessionId,current),80);
}
async function toggleCamera(){
  if(stream){await mediaControl(document.body.dataset.sessionId,{camera:false});stop();return;}
  const sessionId=document.body.dataset.sessionId;
  if(!sessionId){status.textContent='Inicia una sesión antes de activar la cámara.';return;}
  const current=++generation;button.disabled=true;
  try{
    const [p,r,h,g,c]=await Promise.all([
      import('/gestures/modules/heuristica/pointing.js'),import('/gestures/modules/heuristica/renderer.js'),
      import('/gestures/modules/homografia/planar.js'),import('/gestures/modules/grounding/grounding.js'),
      import('/gestures/modules/homografia/coordinates.js')]);
    if(current!==generation)return;
    pointing=new p.PointingEstimator();renderer=new r.PointingRenderer();homography=new h.PlanarHomography();
    grounding=new g.BoardGrounding(homography,new c.CoordinateSystem());stream={};remoteSequence=0;
    await mediaControl(sessionId,{camera:true,device_id:cameraSelect.value});
    button.textContent='Desactivar cámara';button.setAttribute('aria-pressed','true');
    pollRemote(sessionId,current);
  }catch(error){stop('No se pudo iniciar la cámara remota: '+error.message);}
  finally{button.disabled=false;}
}
button.addEventListener('click',toggleCamera);
window.addEventListener('pagehide',()=>stop());
