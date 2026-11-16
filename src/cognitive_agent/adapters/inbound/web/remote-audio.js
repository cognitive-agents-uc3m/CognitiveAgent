export function createRemoteAudio(stream, sessionId, report) {
const App={stream,sessionId,autoMode:true};
const $=()=>({set textContent(value){report(value);}});
const fallar=report;
async function api(method,url,body){const response=await fetch(url,{method,body});const result=await response.json();if(!response.ok)throw new Error(result.detail||'Audio upload failed');return result;}
const VAD_POR_DEFECTO = {
  vad_energy_threshold: 0.01, vad_preroll_seconds: 0.2,
  vad_silence_seconds: 0.8, vad_min_speech_seconds: 0.3,
  vad_max_segment_seconds: 10.0, vad_calibration_seconds: 0.8,
  vad_threshold_factor: 2.5,
  vad_preview_interval_seconds: 2.0, vad_preview_window_seconds: 6.0,
  vad_deictic_silence_seconds: 1.4,
};
let vadCtx = null, vadSource = null, vadNode = null;
let vadFlush = null;
let audioUploadChain = Promise.resolve();
function codificarWav(muestras, frecuencia) {
  const n = muestras.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const txt = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); };
  txt(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); txt(8, 'WAVE');
  txt(12, 'fmt '); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, frecuencia, true); v.setUint32(28, frecuencia * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  txt(36, 'data'); v.setUint32(40, n * 2, true);
  let off = 44;
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, muestras[i]));
    v.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
    off += 2;
  }
  return new Blob([buf], { type: 'audio/wav' });
}
async function enviarSegmento(muestras, frecuencia, sessionId) {
  const fd = new FormData();
  fd.append('file', codificarWav(muestras, frecuencia), 'segmento.wav');
  try {
    await api('POST', `/api/teacher/sessions/${sessionId}/audio`, fd);
    if (App.autoMode) $('auto-status').textContent = 'Escuchando…';
  } catch (e) {
    $('auto-status').textContent = 'Error al enviar el audio';
    fallar('No se pudo transcribir: ' + e.message);
  }
}
async function enviarPrevisualizacion(muestras, frecuencia, sessionId) {
  const fd = new FormData();
  fd.append('file', codificarWav(muestras, frecuencia), 'preview.wav');
  return api('POST', `/api/teacher/sessions/${sessionId}/audio/preview`, fd);
}
function encolarSegmento(muestras, frecuencia) {
  const sessionId = App.sessionId;
  if (!sessionId) return;
  audioUploadChain = audioUploadChain
    .catch(() => {})
    .then(() => enviarSegmento(muestras, frecuencia, sessionId));
}
function arrancarVad(cfg) {
  vadCtx = new (window.AudioContext || window.webkitAudioContext)();
  const frecuencia = vadCtx.sampleRate;
  vadSource = vadCtx.createMediaStreamSource(App.stream);
  vadNode = vadCtx.createScriptProcessor(2048, 1, 1);
  const prerollObjetivo = Math.round(cfg.vad_preroll_seconds * frecuencia);
  const maxMuestras = Math.round(cfg.vad_max_segment_seconds * frecuencia);
  const minMuestras = Math.round(cfg.vad_min_speech_seconds * frecuencia);
  const intervaloPreview = Math.round(
    Math.max(0.5, cfg.vad_preview_interval_seconds) * frecuencia
  );
  const ventanaPreview = Math.round(
    Math.max(cfg.vad_preview_interval_seconds, cfg.vad_preview_window_seconds) * frecuencia
  );
  const silencioDeixis = Math.max(
    cfg.vad_silence_seconds,
    cfg.vad_deictic_silence_seconds,
  );
  let preroll = [], prerollLen = 0;
  let voz = [], vozLen = 0;
  let hablando = false, silencio = 0;
  let calibracion = Math.ceil(cfg.vad_calibration_seconds * frecuencia / 2048);
  let calAcum = 0, calN = 0;
  let umbral = cfg.vad_energy_threshold;
  let previewEnCurso = false, deixisPendiente = false, versionSegmento = 0;
  let proximaPreview = intervaloPreview;
  const copiarUltimasMuestras = (trozos, total, limite) => {
    const longitud = Math.min(total, limite);
    const resultado = new Float32Array(longitud);
    let destino = longitud;
    for (let i = trozos.length - 1; i >= 0 && destino > 0; i--) {
      const trozo = trozos[i];
      const cantidad = Math.min(trozo.length, destino);
      destino -= cantidad;
      resultado.set(trozo.subarray(trozo.length - cantidad), destino);
    }
    return resultado;
  };
  const solicitarPreview = () => {
    if (previewEnCurso || vozLen < minMuestras || !App.sessionId) return false;
    const version = versionSegmento;
    const sessionId = App.sessionId;
    const muestras = copiarUltimasMuestras(voz, vozLen, ventanaPreview);
    previewEnCurso = true;
    enviarPrevisualizacion(muestras, frecuencia, sessionId)
      .then((resultado) => {
        if (version !== versionSegmento || !hablando || !App.autoMode) return;
        if (resultado.detected) {
          deixisPendiente = true;
          $('auto-status').textContent = 'Referencia detectada; esperando fin de frase…';
        }
      })
      .catch(() => {})
      .finally(() => { previewEnCurso = false; });
    return true;
  };
  const guardarPreroll = (trozo) => {
    preroll.push(trozo); prerollLen += trozo.length;
    while (prerollLen > prerollObjetivo && preroll.length > 1) {
      prerollLen -= preroll[0].length; preroll.shift();
    }
  };
  const cerrarSegmento = () => {
    if (vozLen === 0) return;
    const seg = new Float32Array(vozLen);
    let o = 0;
    for (const t of voz) { seg.set(t, o); o += t.length; }
    voz = []; vozLen = 0;
    versionSegmento++;
    deixisPendiente = false;
    proximaPreview = intervaloPreview;
    if (seg.length < minMuestras) return;
    $('auto-status').textContent = 'Frase enviada, transcribiendo…';
    encolarSegmento(seg, frecuencia);
  };
  vadFlush = () => {
    hablando = false;
    silencio = 0;
    cerrarSegmento();
  };
  vadNode.onaudioprocess = (ev) => {
    if (!App.autoMode) return;
    const trozo = new Float32Array(ev.inputBuffer.getChannelData(0));
    const seg = trozo.length / frecuencia;
    let suma = 0;
    for (let i = 0; i < trozo.length; i++) suma += trozo[i] * trozo[i];
    const rms = Math.sqrt(suma / trozo.length);
    if (calibracion > 0) {
      calibracion--;
      if (rms < cfg.vad_energy_threshold) {
        calAcum += rms;
        calN++;
      }
      if (calibracion === 0 && calN > 0 && !hablando) {
        umbral = Math.max(cfg.vad_energy_threshold,
                          (calAcum / calN) * cfg.vad_threshold_factor);
      }
    }
    if (rms >= umbral) {
      if (!hablando) {
        hablando = true; silencio = 0;
        voz = preroll.slice(); vozLen = prerollLen;
        deixisPendiente = false;
        proximaPreview = intervaloPreview;
        $('auto-status').textContent = 'Voz detectada…';
      }
      voz.push(trozo); vozLen += trozo.length; silencio = 0;
    } else if (hablando) {
      voz.push(trozo); vozLen += trozo.length; silencio += seg;
      const silencioObjetivo = deixisPendiente ? silencioDeixis : cfg.vad_silence_seconds;
      if (silencio >= silencioObjetivo) {
        hablando = false; silencio = 0; cerrarSegmento();
      }
    }
    if (hablando && vozLen >= proximaPreview && solicitarPreview()) {
      while (proximaPreview <= vozLen) proximaPreview += intervaloPreview;
    }
    if (hablando && vozLen >= maxMuestras) cerrarSegmento();
    guardarPreroll(trozo);
  };
  vadSource.connect(vadNode);
  const mudo = vadCtx.createGain();
  mudo.gain.value = 0;
  vadNode.connect(mudo);
  mudo.connect(vadCtx.destination);
}
function pararVad() {
  if (vadFlush) {
    const flush = vadFlush;
    vadFlush = null;
    flush();
  }
  try { if (vadNode) vadNode.disconnect(); } catch (_) {}
  try { if (vadSource) vadSource.disconnect(); } catch (_) {}
  try { if (vadCtx) vadCtx.close(); } catch (_) {}
  vadNode = vadSource = vadCtx = null;
}
return {async start(){const response=await fetch('/api/config/audio');if(!response.ok)throw new Error('Audio configuration unavailable');arrancarVad({...VAD_POR_DEFECTO,...await response.json()});await vadCtx.resume();},resume(){return vadCtx?.resume();},async stop(){App.autoMode=false;pararVad();await audioUploadChain;}};
}
