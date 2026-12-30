from __future__ import annotations
import html as html_lib
import logging
import os
import tempfile
import time
from pathlib import Path
from ....application.dto import (
    ExportNotesCommand,
    InsertClarificationCommand,
    RenameSessionCommand,
    UpdateNotesCommand,
)
from ....domain.errors import DomainError, NoClarificationAvailable
from ....domain.value_objects.identifiers import ClarificationId, SessionId
from ....infrastructure.dependency_injection.container import Container
from ..keyboard import shortcuts as shortcut_registry
logger = logging.getLogger(__name__)
STUDENT_CSS = """footer,
.api-docs,
.built-with,
a[href*="gradio.app"],
button[aria-label="Code"],
button[aria-label="View API"],
button[aria-label="Show API"],
.api,
.show-api,
.fixed.bottom-0,
.fixed.bottom-4 {
  display: none !important;
}
html, body, .gradio-container {
  background: #f3f6fb !important;
  color: #172033 !important;
  font-family: system-ui, -apple-system, "Segoe UI Variable", "Segoe UI", sans-serif !important;
  font-size: 24px !important;
  min-height: 100dvh !important;
  height: auto !important;
  overflow-x: hidden !important;
  overflow-y: auto !important;
}
.gradio-container button {
  font-size: 24px !important;
}
.gradio-container {
  width: 100vw !important;
  max-width: none !important;
  height: auto !important;
  min-height: 100dvh !important;
  margin: 0 !important;
  padding: 16px 28px !important;
  overflow: visible !important;
}
.gradio-container h1 {
  margin: 0 0 18px !important;
  color: #111827 !important;
  font-size: 2rem !important;
  font-weight: 800 !important;
  letter-spacing: 0 !important;
}
.gradio-container .block,
.gradio-container .form,
.gradio-container .panel {
  border-color: #d5deeb !important;
  box-shadow: none !important;
}
.gradio-container > div,
.gradio-container .main {
  max-height: none !important;
  overflow: visible !important;
}
textarea[readonly] { user-select: text !important; }
#announce-slide-btn,
#insert-clar-btn,
#jump-slide-notes-btn,
#slide-sync,
#tts-audio,
#beep-trigger,
#puente-locucion,
#descarga-trigger,
#historial-datos,
#historial-cid,
#historial-insertar-btn {
  display: none !important;
}
/* Indicadores de estado de Gradio ocultos: con opacity 0 seguian en el arbol de
   accesibilidad y el lector anunciaba "0.0s" cada segundo (WCAG 4.1.3). */
[data-testid="status-tracker"].hide { display: none !important; }
.history { margin-top: 10px; }
.history-toggle {
  width: 100%;
  min-height: 46px;
  padding: 8px 14px;
  border: 1px solid #b7c4d6;
  border-radius: 8px;
  background: #ffffff;
  color: #172033;
  font-size: 1rem !important;
  font-weight: 700;
  text-align: left;
  cursor: pointer;
}
.history-toggle::before { content: "▸ "; }
.history-toggle[aria-expanded="true"]::before { content: "▾ "; }
.history-toggle:hover { background: #eaf1ff; border-color: #2563eb; }
.history-toggle:focus-visible,
.history-item button:focus-visible,
.history-empty:focus-visible { outline: 3px solid #1a73e8; outline-offset: 2px; }
.history-body {
  max-height: 40dvh;
  overflow-y: auto;
  margin-top: 6px;
  border: 1px solid #d5deeb;
  border-radius: 8px;
  background: #ffffff;
}
.history-list { list-style: none; margin: 0; padding: 0; }
.history-item { padding: 10px 14px; border-top: 1px solid #e5eaf2; }
.history-item:first-child { border-top: none; }
.history-meta { margin: 0; font-size: 0.8rem; font-weight: 700; color: #1e3a8a !important; }
.history-text { margin: 4px 0 8px; font-size: 0.95rem; line-height: 1.45; }
.history-item button {
  min-height: 40px;
  padding: 4px 12px;
  border: 1px solid #b7c4d6;
  border-radius: 8px;
  background: #f8fafc;
  font-size: 0.85rem !important;
  font-weight: 700;
  cursor: pointer;
}
.history-item button:hover { background: #eaf1ff; border-color: #2563eb; }
.history-item button[data-en-apuntes="1"] { background: #ecfdf5; border-color: #86c5a4; }
.history-empty { margin: 0; padding: 10px 14px; font-size: 0.95rem; }
.sr-focus :focus-visible { outline: 3px solid #1a73e8 !important; outline-offset: 2px !important; }
.gradio-container,
.gradio-container label,
.gradio-container textarea,
.gradio-container input,
.gradio-container button,
.gradio-container span,
.gradio-container p,
.gradio-container small {
  color: #172033 !important;
}
.gradio-container [style*="color"],
.gradio-container [class*="text-gray"],
.gradio-container [class*="text-slate"],
.gradio-container [class*="secondary"],
.gradio-container [class*="disabled"] {
  color: #172033 !important;
}
.gradio-container button:disabled,
.gradio-container input:disabled,
.gradio-container textarea:disabled {
  color: #334155 !important;
  opacity: 1 !important;
}
.gradio-container textarea::placeholder,
.gradio-container input::placeholder {
  color: #334155 !important;
  opacity: 1 !important;
}
.gradio-container button.primary,
.gradio-container .primary {
  color: #ffffff !important;
}
#respuesta-llm label,
#notas-alumno label {
  color: #3730a3 !important;
}
.field-heading {
  margin: 0 0 0.45rem 0 !important;
  color: #1e3a8a !important;
  font-size: 1.02rem !important;
  font-weight: 700 !important;
}
#respuesta-llm,
#notas-alumno {
  background: #ffffff !important;
  border: 1px solid #d5deeb !important;
  border-radius: 8px !important;
}
#respuesta-llm textarea,
#notas-alumno textarea {
  background: #ffffff !important;
  color: #111827 !important;
  border: 1px solid #64748b !important;
  border-radius: 8px !important;
  font-size: 1rem !important;
  line-height: 1.55 !important;
}
#respuesta-llm textarea {
  height: 104px !important;
  min-height: 104px !important;
  max-height: 104px !important;
  overflow-y: auto !important;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
}
#notas-alumno textarea {
  height: clamp(130px, calc(100dvh - 520px), 42dvh) !important;
  min-height: 130px !important;
  max-height: 42dvh !important;
  overflow-y: auto !important;
}
#respuesta-llm textarea:focus,
#notas-alumno textarea:focus {
  border-color: #2563eb !important;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.2) !important;
}
#descargar-notas-btn button,
#descargar-notas-formateadas-btn button {
  min-height: 46px !important;
  border-radius: 8px !important;
  border: 1px solid #b7c4d6 !important;
  background: #ffffff !important;
  color: #172033 !important;
  font-weight: 700 !important;
}
#descargar-notas-btn button:hover,
#descargar-notas-formateadas-btn button:hover {
  background: #eaf1ff !important;
  border-color: #2563eb !important;
}
.feedback-status { margin: 4px 0 0; font-size: 0.9rem; color: #334155; }
.feedback-status:empty { display: none; }
.student-request-row { gap: 8px; }
.student-question-row { gap: 8px; align-items: flex-end !important; margin-top: 8px; }
#pregunta-alumno textarea, #pregunta-alumno input { font-size: 1rem !important; }
#preguntar-btn { min-height: 46px; }
#escuchar-btn button {
  min-height: 46px !important;
  border-radius: 8px !important;
  background: #1d4ed8 !important;
  border: 1px solid #1d4ed8 !important;
  color: #ffffff !important;
  font-weight: 800 !important;
}
.student-shell {
  width: 100% !important;
  height: auto !important;
  min-height: calc(100dvh - 112px) !important;
  margin: 0 0 24px !important;
  gap: 12px !important;
  overflow: visible !important;
}
.student-header {
  background: #ffffff;
  border: 1px solid #d7e0ec;
  border-radius: 8px;
  padding: 14px 20px;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.08);
  margin-bottom: 12px;
}
.student-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
}
.student-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.student-settings-button {
  width: 42px;
  height: 42px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 42px;
  border: 1px solid #b7c4d6;
  border-radius: 8px;
  background: #ffffff;
  color: #172033;
  font-size: 1.35rem;
  line-height: 1;
  cursor: pointer;
}
.student-settings-button:hover {
  background: #eaf1ff;
  border-color: #2563eb;
}
.student-settings-button:focus-visible {
  outline: 3px solid #1a73e8;
  outline-offset: 2px;
}
.student-settings-panel {
  position: fixed;
  z-index: 1000;
  top: 78px;
  right: 28px;
  width: min(320px, calc(100vw - 32px));
  padding: 16px;
  border: 1px solid #b7c4d6;
  border-radius: 8px;
  background: #ffffff;
  box-shadow: 0 14px 32px rgba(15, 23, 42, 0.18);
}
.student-settings-panel[hidden] {
  display: none !important;
}
.student-settings-title {
  margin: 0 0 14px;
  color: #111827;
  font-size: 1.1rem;
  font-weight: 800;
}
.student-setting {
  display: grid;
  gap: 7px;
  margin-top: 12px;
}
.student-setting label,
.student-setting-label {
  color: #172033;
  font-weight: 700;
}
.student-setting select {
  width: 100%;
  min-height: 42px;
  padding: 7px 10px;
  border: 1px solid #64748b;
  border-radius: 6px;
  background: #ffffff;
  color: #172033;
  font: inherit;
}
.student-setting-toggle {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 42px;
  cursor: pointer;
}
.student-setting-toggle input {
  width: 20px;
  height: 20px;
  margin: 0;
  accent-color: #1d4ed8;
}
.student-title {
  margin: 0;
  color: #111827;
  font-size: 1.5rem;
  font-weight: 850;
  letter-spacing: 0;
  line-height: 1.1;
}
.student-status-pill {
  border: 1px solid #bfdbfe;
  background: #eff6ff;
  color: #1e3a8a;
  border-radius: 999px;
  padding: 8px 14px;
  font-size: 0.9rem;
  font-weight: 700;
  white-space: nowrap;
}
.student-panel {
  background: #ffffff;
  border: 1px solid #d7e0ec;
  border-radius: 8px;
  padding: 14px 16px;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.07);
  overflow: hidden !important;
}
.clarification-panel {
  border-left: 5px solid #2563eb;
  min-height: 0 !important;
  flex: 0 0 auto !important;
}
.notes-panel {
  border-left: 5px solid #059669;
  flex: 0 0 auto !important;
  min-height: 0 !important;
}
.panel-title-row {
  display: flex;
  align-items: center;
  gap: 0;
  margin-bottom: 10px;
}
.field-heading {
  margin: 0 !important;
  color: #111827 !important;
  font-size: 1.1rem !important;
  font-weight: 800 !important;
}
.student-actions {
  gap: 12px !important;
  flex-shrink: 0 !important;
  margin-top: 10px !important;
}
@media (max-height: 680px) {
  .gradio-container {
    padding: 10px 18px !important;
  }
  .student-header {
    padding: 10px 16px !important;
    margin-bottom: 8px !important;
  }
  .student-title {
    font-size: 1.22rem !important;
  }
  .student-status-pill,
  .field-caption {
    display: none !important;
  }
  .student-shell {
    height: auto !important;
    min-height: calc(100dvh - 62px) !important;
    gap: 8px !important;
  }
  .student-panel {
    padding: 10px 12px !important;
  }
  .clarification-panel {
    flex-basis: auto !important;
  }
  .panel-title-row {
    margin-bottom: 6px !important;
  }
  .field-heading {
    font-size: 0.98rem !important;
  }
  #respuesta-llm textarea {
    height: 104px !important;
    min-height: 104px !important;
    max-height: 104px !important;
  }
  #notas-alumno textarea {
    height: calc(100dvh - 388px) !important;
    min-height: 96px !important;
    max-height: calc(100dvh - 388px) !important;
  }
  #descargar-notas-btn button,
  #descargar-notas-formateadas-btn button,
  #escuchar-btn button {
    min-height: 38px !important;
  }
}
@media (max-width: 760px) {
  .gradio-container {
    width: 100% !important;
    padding: 16px !important;
  }
  .student-header,
  .student-panel {
    padding: 16px !important;
  }
  .student-title {
    font-size: 1.35rem !important;
  }
  .student-settings-panel {
    top: 70px;
    right: 16px;
  }
}
"""
STUDENT_JS = """() => {
  document.title = 'Cognitive Agent';
  // La plantilla de Gradio declara lang="en" y luego lo cambia al idioma del navegador;
  // el contenido esta en espanol, asi que se fija siempre "es" (WCAG 3.1.1).
  document.documentElement.lang = 'es';
  if (window.__caAlumnoListo) return;
  window.__caAlumnoListo = true;
  new MutationObserver(() => {
    if (document.documentElement.lang !== 'es') document.documentElement.lang = 'es';
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  const PREFERENCIAS_CLAVE = 'cognitive-agent.student.preferences.v1';
  const VELOCIDADES = [1, 1.5, 2, 3];
  const preferencias = { velocidad: 1, avisoSonoro: true };
  try {
    const guardadas = JSON.parse(window.localStorage.getItem(PREFERENCIAS_CLAVE) || '{}');
    const velocidad = Number(guardadas.velocidad);
    if (VELOCIDADES.includes(velocidad)) preferencias.velocidad = velocidad;
    if (typeof guardadas.avisoSonoro === 'boolean') {
      preferencias.avisoSonoro = guardadas.avisoSonoro;
    }
  } catch (e) {}
  const guardarPreferencias = () => {
    try {
      window.localStorage.setItem(PREFERENCIAS_CLAVE, JSON.stringify(preferencias));
    } catch (e) {}
  };
  const cerrarAjustes = (devolverFoco = false) => {
    const boton = document.getElementById('student-settings-btn');
    const panel = document.getElementById('student-settings-panel');
    if (!boton || !panel || panel.hidden) return;
    panel.hidden = true;
    boton.setAttribute('aria-expanded', 'false');
    if (devolverFoco) boton.focus();
  };
  const prepararAjustes = () => {
    const boton = document.getElementById('student-settings-btn');
    const panel = document.getElementById('student-settings-panel');
    const velocidad = document.getElementById('student-reading-rate');
    const aviso = document.getElementById('student-sound-enabled');
    if (!boton || !panel || !velocidad || !aviso || boton.dataset.preparado === '1') return;
    boton.dataset.preparado = '1';
    velocidad.value = String(preferencias.velocidad);
    aviso.checked = preferencias.avisoSonoro;
    boton.addEventListener('click', () => {
      const abrir = panel.hidden;
      panel.hidden = !abrir;
      boton.setAttribute('aria-expanded', String(abrir));
      if (abrir) velocidad.focus();
    });
    velocidad.addEventListener('change', () => {
      const nueva = Number(velocidad.value);
      if (VELOCIDADES.includes(nueva)) preferencias.velocidad = nueva;
      guardarPreferencias();
    });
    aviso.addEventListener('change', () => {
      preferencias.avisoSonoro = aviso.checked;
      guardarPreferencias();
    });
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !panel.hidden) {
        ev.preventDefault();
        cerrarAjustes(true);
      }
    });
    document.addEventListener('click', (ev) => {
      if (!panel.hidden && !panel.contains(ev.target) && !boton.contains(ev.target)) {
        cerrarAjustes(false);
      }
    });
  };
  prepararAjustes();
  window._beepCtx = null;
  const initBeep = () => {
    if (!window._beepCtx) {
      try { window._beepCtx = new (window.AudioContext || window.webkitAudioContext)(); }
      catch (e) {}
    }
    if (window._beepCtx && window._beepCtx.state === 'suspended') {
      window._beepCtx.resume().catch(() => {});
    }
  };
  document.addEventListener('click', initBeep, true);
  document.addEventListener('keydown', initBeep, true);
  const beep = () => {
    const ctx = window._beepCtx;
    if (!ctx || ctx.state !== 'running') return;
    try {
      const osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.connect(gain); gain.connect(ctx.destination);
      osc.frequency.value = 880; osc.type = 'sine';
      gain.gain.setValueAtTime(0.25, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.18);
      osc.start(ctx.currentTime); osc.stop(ctx.currentTime + 0.18);
    } catch (e) {}
  };
  const campo = (id) => {
    const raiz = document.getElementById(id);
    return raiz ? raiz.querySelector('textarea, input') : null;
  };
  const puente = (id) => {
    const raiz = document.getElementById(id);
    if (!raiz) return '';
    const htmlBridge = raiz.querySelector('[data-value]');
    if (htmlBridge) return htmlBridge.getAttribute('data-value') || '';
    const control = raiz.querySelector('textarea, input');
    return control ? control.value : '';
  };
  const asociarEtiqueta = (id, texto) => {
    const raiz = document.getElementById(id);
    if (!raiz) return;
    const controles = raiz.querySelectorAll('textarea, input');
    if (!controles.length) return;
    controles.forEach((control, indice) => {
      const controlId = indice === 0 ? id + '-control' : id + '-control-' + indice;
      control.id = control.id || controlId;
      control.setAttribute('aria-label', texto);
    });
    const label = raiz.querySelector('label');
    if (label) {
      label.setAttribute('for', controles[0].id);
      // Gradio anade un texto oculto "Textbox" aunque el campo ya tiene aria-label (WCAG 1.3.1).
      label.querySelectorAll('span.sr-only').forEach((span) => {
        if (span.textContent.trim() === 'Textbox') span.setAttribute('aria-hidden', 'true');
      });
    }
  };
  const sanearFormularios = () => {
    asociarEtiqueta('respuesta-llm', 'Aclaración');
    asociarEtiqueta('notas-alumno', 'Notas');
    asociarEtiqueta('pregunta-alumno', 'Pregunta sobre la clase');
    document.querySelectorAll('label').forEach((label) => {
      const destino = label.getAttribute('for');
      const envuelveControl = label.querySelector('input, textarea, select');
      if (destino && document.getElementById(destino)) return;
      if (envuelveControl) return;
      label.remove();
    });
  };
  const refrescarEtiquetas = () => {
    sanearFormularios();
  };
  refrescarEtiquetas();
  setTimeout(refrescarEtiquetas, 500);
  setTimeout(refrescarEtiquetas, 1500);
  new MutationObserver(() => refrescarEtiquetas()).observe(document.body, {
    childList: true,
    subtree: true
  });
  const solicitarLecturaAutomatica = (intento = 0) => {
    const raiz = document.getElementById('escuchar-btn');
    const boton = raiz && (raiz.querySelector('button') || raiz);
    if (boton) {
      boton.click();
      return;
    }
    if (intento < 10) {
      setTimeout(() => solicitarLecturaAutomatica(intento + 1), 100);
    }
  };
  let ultimoBeep = '';
  setInterval(() => {
    const valor = puente('beep-trigger');
    if (!valor || valor === ultimoBeep) return;
    ultimoBeep = valor;
    if (preferencias.avisoSonoro) beep();
    else solicitarLecturaAutomatica();
  }, 300);
  let ultimaLocucion = '';
  setInterval(() => {
    const valor = puente('puente-locucion');
    if (!valor || valor === ultimaLocucion) return;
    ultimaLocucion = valor;
    const texto = valor.slice(valor.indexOf('|') + 1).trim();
    if (!texto || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(texto);
    u.lang = 'es-ES';
    u.rate = preferencias.velocidad;
    window.speechSynthesis.speak(u);
  }, 300);
  let ultimaDescarga = '';
  setInterval(() => {
    const valor = puente('descarga-trigger');
    if (!valor || valor === ultimaDescarga) return;
    ultimaDescarga = valor;
    const url = valor.slice(valor.indexOf('|') + 1);
    if (!url) return;
    fetch(url)
      .then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
      .then((blob) => {
        const partes = url.split('/');
        const nombre = decodeURIComponent(partes[partes.length - 1] || 'apuntes.txt');
        const objUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = objUrl; a.download = nombre;
        document.body.appendChild(a); a.click(); document.body.removeChild(a);
        setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
      })
      .catch(() => {});
  }, 300);
  // ---- Aclaraciones anteriores: plegadas por defecto. La lista la construye este codigo
  // (no Gradio) y solo se anaden elementos nuevos arriba: el foco del alumno no se pierde.
  const historial = { abierto: false, focoPrevio: null, ultimo: '', sesion: '', total: 0 };
  const hEl = (id) => document.getElementById(id);
  const historialFocoInicial = () => {
    const primero = hEl('historial-lista') && hEl('historial-lista').querySelector('button');
    return primero || hEl('historial-vacio');
  };
  const abrirHistorial = () => {
    const toggle = hEl('historial-toggle'), cuerpo = hEl('historial-contenido');
    if (!toggle || !cuerpo) return;
    const activo = document.activeElement;
    historial.focoPrevio = (activo && activo !== toggle && activo !== document.body) ? activo : null;
    historial.abierto = true;
    cuerpo.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    const destino = historialFocoInicial();
    if (destino) destino.focus();
  };
  const cerrarHistorial = (devolverFoco) => {
    const toggle = hEl('historial-toggle'), cuerpo = hEl('historial-contenido');
    if (!toggle || !cuerpo) return;
    historial.abierto = false;
    cuerpo.hidden = true;
    toggle.setAttribute('aria-expanded', 'false');
    if (!devolverFoco) return;
    const previo = historial.focoPrevio;
    historial.focoPrevio = null;
    (previo && document.contains(previo) ? previo : toggle).focus();
  };
  const textoToggle = () => {
    const toggle = hEl('historial-toggle');
    if (toggle) toggle.textContent = `Aclaraciones anteriores (${historial.total})`;
  };
  // Tras insertar, Gradio reescribe los apuntes y el cursor saltaria al final: se devuelve
  // a donde estaba, desplazado si el texto nuevo quedo por encima.
  const conservarCursor = () => {
    const f = campo('notas-alumno');
    if (!f) return;
    const antes = f.value, ini = f.selectionStart, fin = f.selectionEnd;
    const limite = Date.now() + 5000;
    const vigilar = () => {
      if (f.value !== antes) {
        const nuevo = f.value;
        let p = 0;
        const n = Math.min(antes.length, nuevo.length);
        while (p < n && antes[p] === nuevo[p]) p++;
        const d = nuevo.length - antes.length;
        const mover = (x) => (x > p ? x + d : x);
        try { f.setSelectionRange(mover(ini), mover(fin)); } catch (e) {}
        return;
      }
      if (Date.now() < limite) setTimeout(vigilar, 50);
    };
    setTimeout(vigilar, 50);
  };
  const insertarAnterior = (id) => {
    const f = campo('historial-cid');
    const raiz = hEl('historial-insertar-btn');
    const btn = raiz && (raiz.querySelector('button') || raiz);
    if (!f || !btn) return;
    f.value = id;
    f.dispatchEvent(new Event('input', { bubbles: true }));
    conservarCursor();
    setTimeout(() => btn.click(), 80);
  };
  const crearElemento = (item) => {
    const seguro = String(item.id).replace(/[^a-zA-Z0-9_-]/g, '');
    const li = document.createElement('li');
    li.className = 'history-item';
    li.dataset.id = item.id;
    const meta = document.createElement('p');
    meta.className = 'history-meta';
    const texto = document.createElement('p');
    texto.className = 'history-text';
    texto.id = 'historial-texto-' + seguro;
    const boton = document.createElement('button');
    boton.type = 'button';
    boton.dataset.id = item.id;
    boton.setAttribute('aria-describedby', texto.id);
    li.append(meta, texto, boton);
    return li;
  };
  const actualizarElemento = (li, item) => {
    const [meta, texto, boton] = li.children;
    const cabecera = `${item.donde} · ${item.hora}`;
    if (meta.textContent !== cabecera) meta.textContent = cabecera;
    if (texto.textContent !== item.texto) texto.textContent = item.texto;
    const visible = item.en_apuntes ? 'Ya está en tus apuntes' : 'Insertar en apuntes';
    const etiqueta = `${visible}: ${item.donde}, ${item.hora}`;
    if (boton.textContent !== visible) boton.textContent = visible;
    if (boton.getAttribute('aria-label') !== etiqueta) boton.setAttribute('aria-label', etiqueta);
    boton.dataset.enApuntes = item.en_apuntes ? '1' : '0';
  };
  const pintarHistorial = (datos) => {
    const lista = hEl('historial-lista'), vacio = hEl('historial-vacio');
    if (!lista || !vacio) return false;
    if (datos.s !== historial.sesion) {
      historial.sesion = datos.s;
      lista.replaceChildren();
      if (historial.abierto) cerrarHistorial(false);
    }
    const existentes = new Map([...lista.children].map((li) => [li.dataset.id, li]));
    const items = Array.isArray(datos.items) ? datos.items : [];
    const quedan = new Set(items.map((i) => i.id));
    existentes.forEach((li, id) => { if (!quedan.has(id)) li.remove(); });
    items.forEach((item, i) => {
      const li = existentes.get(item.id) || crearElemento(item);
      actualizarElemento(li, item);
      if (lista.children[i] !== li) lista.insertBefore(li, lista.children[i] || null);
    });
    historial.total = items.length;
    vacio.hidden = items.length > 0;
    textoToggle();
    return true;
  };
  const prepararHistorial = () => {
    const toggle = hEl('historial-toggle'), cuerpo = hEl('historial-contenido');
    const lista = hEl('historial-lista');
    if (!toggle || !cuerpo || !lista) return false;
    if (toggle.dataset.preparado === '1') return true;
    toggle.dataset.preparado = '1';
    toggle.addEventListener('click', () => {
      if (historial.abierto) cerrarHistorial(true); else abrirHistorial();
    });
    cuerpo.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Escape') return;
      ev.preventDefault();
      ev.stopPropagation();
      cerrarHistorial(true);
    });
    lista.addEventListener('click', (ev) => {
      const boton = ev.target.closest('button[data-id]');
      if (boton) insertarAnterior(boton.dataset.id);
    });
    return true;
  };
  if (!prepararHistorial()) {
    setTimeout(prepararHistorial, 300);
    setTimeout(prepararHistorial, 1200);
  }
  setInterval(() => {
    const valor = puente('historial-datos');
    if (!valor || valor === historial.ultimo) return;
    let datos;
    try { datos = JSON.parse(valor); } catch (e) { return; }
    prepararHistorial();
    if (pintarHistorial(datos)) historial.ultimo = valor;
  }, 300);
  const BOTON = {
    listen_clarification: 'escuchar-btn',
    announce_slide: 'announce-slide-btn',
    insert_clarification: 'insert-clar-btn',
    jump_to_slide_notes: 'jump-slide-notes-btn',
    report_clarification: 'no-entendi-btn',
    request_clarification: 'pedir-aclaracion-btn',
    mark_for_review: 'revisar-luego-btn',
    rate_correct: 'valorar-correcta-btn',
    rate_insufficient: 'valorar-insuficiente-btn',
    rate_wrong: 'valorar-erronea-btn',
    toggle_history: 'historial-toggle'
  };
  const coincide = (ev, combo) => {
    const partes = String(combo).split('+').map((p) => p.trim().toLowerCase());
    const tecla = partes[partes.length - 1];
    if (ev.altKey !== partes.includes('alt')) return false;
    if (ev.shiftKey !== partes.includes('shift')) return false;
    if (ev.ctrlKey !== (partes.includes('ctrl') || partes.includes('control'))) return false;
    return String(ev.key).toLowerCase() === tecla;
  };
  fetch('/api/config/accessibility')
    .then((r) => (r.ok ? r.json() : null))
    .then((cfg) => {
      const atajos = (cfg && cfg.shortcuts) || {
        listen_clarification: 'F7', announce_slide: 'F8',
        insert_clarification: 'F9', jump_to_slide_notes: 'F2',
        report_clarification: 'F4', request_clarification: 'Alt+Shift+P',
        mark_for_review: 'Alt+Shift+R', rate_correct: 'Alt+Shift+C',
        rate_insufficient: 'Alt+Shift+I', rate_wrong: 'Alt+Shift+E',
        toggle_history: 'Alt+Shift+H', ask_question: 'Alt+Shift+Q'
      };
      window.addEventListener('keydown', (ev) => {
        if (ev.repeat) return;
        for (const [accion, combo] of Object.entries(atajos)) {
          if (!combo || !coincide(ev, combo)) continue;
          if (accion === 'ask_question') {
            // No es un botón: lleva el foco al campo de la pregunta.
            const f = campo('pregunta-alumno');
            if (f) { ev.preventDefault(); ev.stopPropagation(); f.focus(); f.select(); }
            return;
          }
          const raiz = document.getElementById(BOTON[accion]);
          const btn = raiz && (raiz.querySelector('button') || raiz);
          if (btn) { ev.preventDefault(); ev.stopPropagation(); btn.click(); }
          return;
        }
      }, true);
    })
    .catch(() => {});
  ['announce-slide-btn', 'insert-clar-btn', 'jump-slide-notes-btn', 'tts-audio',
   'slide-sync', 'beep-trigger', 'puente-locucion', 'descarga-trigger',
   'historial-datos', 'historial-cid', 'historial-insertar-btn'].forEach((id) => {
    const raiz = document.getElementById(id);
    if (!raiz) return;
    raiz.setAttribute('aria-hidden', 'true');
    raiz.querySelectorAll('button, input, textarea, select, audio, [tabindex]')
        .forEach((el) => el.setAttribute('tabindex', '-1'));
  });
  const protegerMarcas = () => {
    const f = campo('notas-alumno');
    if (!f) return false;
    if (f.dataset.protegido === '1') return true;
    f.dataset.protegido = '1';
    const RE = /\\[Diapositiva \\d+\\]/g;
    const VENTANA = 300;
    const rangos = (t) => {
      const r = []; let m; RE.lastIndex = 0;
      while ((m = RE.exec(t))) r.push([m.index, m.index + m[0].length]);
      return r;
    };
    const solapa = (a0, a1, b0, b1) => a0 < b1 && b0 < a1;
    const rangoBorrado = (tipo, ini, fin, largo) => {
      if (ini !== fin) return [ini, fin];
      if (tipo === 'deleteContentBackward') return [Math.max(0, ini - 1), ini];
      if (tipo === 'deleteContentForward') return [ini, Math.min(largo, ini + 1)];
      if (tipo && tipo.startsWith('delete')) {
        return tipo.toLowerCase().includes('forward')
          ? [ini, Math.min(largo, ini + VENTANA)]
          : [Math.max(0, ini - VENTANA), ini];
      }
      return null;
    };
    f.addEventListener('beforeinput', (ev) => {
      const ini = f.selectionStart, fin = f.selectionEnd;
      const marcas = rangos(f.value);
      if (!marcas.length) return;
      const r = rangoBorrado(ev.inputType, ini, fin, f.value.length);
      if (r) {
        if (marcas.some(([s, e]) => solapa(r[0], r[1], s, e))) {
          ev.preventDefault();
        }
        return;
      }
      if (ini === fin && marcas.some(([s, e]) => ini > s && ini < e)) {
        ev.preventDefault();
      }
    }, true);
    f.addEventListener('cut', (ev) => {
      const ini = f.selectionStart, fin = f.selectionEnd;
      if (ini === fin) return;
      if (rangos(f.value).some(([s, e]) => solapa(ini, fin, s, e))) {
        ev.preventDefault();
      }
    }, true);
    return true;
  };
  if (!protegerMarcas()) {
    setTimeout(protegerMarcas, 300);
    setTimeout(protegerMarcas, 1200);
  }
}
"""
class StudentUiAdapter:
    def __init__(
        self, container: Container, session_id: SessionId, *, follow_latest: bool = False
    ) -> None:
        self._container = container
        self._session_id = session_id
        self._follow_latest = follow_latest
        self._titulo_visto: str | None = None
        self._entregadas: set[tuple[str, str, str]] = set()
        self._peticiones: dict[str, str] = {}
        self._historial_enviado: dict[str, str] = {}
    def log_action(self, reporter: str, action: str, *, clarification_id: str | None = None,
                   detail: str = "", at: float | None = None) -> None:
        """Evidencia de lo que hace el alumno (pagina /revision). Nunca rompe la interfaz."""
        evidence = getattr(self._container, "evidence", None)
        if evidence is None:
            return
        from ...outbound.evidence import anonimo
        try:
            evidence.record(self._session_id.value, "alumno", action=action,
                            student=anonimo(reporter), clarification_id=clarification_id,
                            detail=detail, at=at)
        except Exception:
            logger.exception("No se pudo guardar la evidencia del alumno")
    def note_delivery(self, reporter: str, clarification_id: str) -> None:
        """Primera vez que una aclaracion llega a la pantalla de este alumno."""
        if not clarification_id:
            return
        clave = (self._session_id.value, reporter or "anonimo", clarification_id)
        if clave in self._entregadas:
            return
        self._entregadas.add(clave)
        self.log_action(reporter, "aclaracion_recibida", clarification_id=clarification_id)
    def latest_clarification_id(self) -> str | None:
        vista = self._container.get_latest_clarification.execute(self._session_id)
        return vista.clarification_id if vista and vista.is_available else None
    def follow_latest_session(self) -> bool:
        if not self._follow_latest:
            return False
        active = sorted(
            self._container.sessions.list_active(), key=lambda session: session.started_at
        )
        if not active or active[-1].session_id == self._session_id:
            return False
        previous = self._session_id
        self._session_id = active[-1].session_id
        self._titulo_visto = None
        logger.info(
            "Interfaz del alumno cambiada de la sesion %s a la sesion %s.",
            previous.value,
            self._session_id.value,
        )
        return True
    def slide_label(self) -> str:
        try:
            return self._container.get_current_slide.execute(self._session_id).label
        except DomainError:
            return "Sin PDF"
    def clarification_state(self) -> tuple[str, str]:
        vista = self._container.get_latest_clarification.execute(self._session_id)
        if not vista or not vista.is_available:
            return "", ""
        return vista.text, vista.clarification_id
    def clarification_text(self) -> str:
        return self.clarification_state()[0]
    def has_clarification(self) -> bool:
        vista = self._container.get_latest_clarification.execute(self._session_id)
        return bool(vista and vista.is_available)
    def session_title(self) -> str:
        sesion = self._container.sessions.get(self._session_id)
        titulo = sesion.title if sesion else ""
        self._titulo_visto = titulo
        return titulo
    def notes_text(self) -> str:
        return self._container.notes.get_or_create(self._session_id).render_raw()
    def drain_announcements(self) -> str:
        hub = getattr(self._container, "live_region", None)
        if hub is None:
            return ""
        return " ".join(n.message for n in hub.drain(self._session_id) if n.message)
    def reset_view_state(self) -> None:
        self.drain_announcements()
    _PAYLOAD_INTERNO = ("'_type': 'gradio.", '"_type": "gradio.', "gradio.FileData")
    def _es_payload_interno(self, texto: str) -> bool:
        return any(marca in (texto or "") for marca in self._PAYLOAD_INTERNO)
    def update_notes(self, texto: str, *, is_keystroke: bool = True):
        if self._es_payload_interno(texto):
            logger.error(
                "Se ha descartado un payload interno de Gradio que iba a guardarse "
                "como apuntes del alumno. Se restaura el contenido real."
            )
            return self.notes_text(), ""
        vista = self._container.update_notes.execute(
            UpdateNotesCommand(
                session_id=self._session_id, text=texto or "", is_keystroke=is_keystroke
            )
        )
        cambiado = bool(vista.restored_markers or vista.inserted_markers)
        return (vista.text if cambiado else None), vista.announcement
    def rename_session(self, titulo: str) -> str:
        limpio = (titulo or "").strip()[:200]
        sesion = self._container.sessions.get(self._session_id)
        if sesion is None or sesion.title == limpio:
            self._titulo_visto = limpio
            return limpio
        vista = self._container.rename_session.execute(
            RenameSessionCommand(session_id=self._session_id, title=limpio)
        )
        self._titulo_visto = vista.title
        return vista.title
    def sync_title(self, titulo: str) -> str | None:
        en_caja = (titulo or "").strip()[:200]
        sesion = self._container.sessions.get(self._session_id)
        almacenado = sesion.title if sesion else ""
        anterior, self._titulo_visto = self._titulo_visto, en_caja
        if almacenado == en_caja:
            return None
        if anterior is not None and en_caja != anterior:
            self.rename_session(en_caja)
            return None
        self._titulo_visto = almacenado
        return almacenado
    def insert_clarification(self):
        vista = self._container.insert_clarification.execute(
            InsertClarificationCommand(session_id=self._session_id, requested_by_student=True)
        )
        return vista.text, (vista.announcement or "No hay ninguna aclaracion que insertar.")
    # ------------------------------------------------------- aclaraciones anteriores
    def previous_clarifications(self) -> list[dict]:
        """Aclaraciones listas de la clase, la mas reciente primero, sin la que se muestra
        arriba (la ultima)."""
        repositorio = getattr(self._container, "clarifications", None)
        if repositorio is None:
            return []
        ultima = self.latest_clarification_id()
        notas = self._container.notes.get_or_create(self._session_id)
        listas = [
            c for c in repositorio.list_for_session(self._session_id, limit=1000)
            if c.is_available and c.text and c.clarification_id.value != ultima
        ]
        listas.sort(key=lambda c: c.requested_at.timestamp() if c.requested_at else 0.0,
                    reverse=True)
        salida = []
        for c in listas:
            salida.append({
                "id": c.clarification_id.value,
                "donde": _lugar_para_alumno(c),
                "hora": c.requested_at.astimezone().strftime("%H:%M") if c.requested_at else "",
                "texto": c.text,
                "en_apuntes": notas.has_clarification(c.clarification_id),
            })
        return salida
    def history_payload(self, reporter: str, *, force: bool = False) -> str | None:
        """JSON para el puente de la lista; None si este alumno ya tiene la version actual
        (asi no se reenvia cada segundo)."""
        import json
        try:
            datos = json.dumps(
                {"s": self._session_id.value, "items": self.previous_clarifications()},
                ensure_ascii=False, separators=(",", ":"),
            )
        except Exception:
            # La lista es un extra: si falla, la pagina del alumno sigue funcionando.
            logger.exception("No se pudo preparar la lista de aclaraciones anteriores")
            return None
        clave = reporter or "anonimo"
        if not force and self._historial_enviado.get(clave) == datos:
            return None
        self._historial_enviado[clave] = datos
        return datos
    def insert_previous_clarification(self, reporter: str, clarification_id: str
                                      ) -> tuple[str, str | None]:
        """Boton "Insertar en apuntes" de una aclaracion anterior: va a los apuntes de su
        diapositiva. Devuelve el aviso y los apuntes si han cambiado."""
        cid = (clarification_id or "").strip()
        aclaracion = None
        if cid and len(cid) <= 100:
            try:
                aclaracion = self._container.clarifications.get(ClarificationId(cid))
            except (DomainError, ValueError):
                aclaracion = None
        if (aclaracion is None or aclaracion.session_id != self._session_id
                or not aclaracion.is_available):
            return "Esa aclaración ya no está disponible.", None
        notas = self._container.notes.get_or_create(self._session_id)
        if notas.has_clarification(aclaracion.clarification_id):
            return "Esa aclaración ya está en tus apuntes.", None
        self._container.insert_clarification.execute(InsertClarificationCommand(
            session_id=self._session_id,
            clarification_id=aclaracion.clarification_id,
            requested_by_student=True,
            in_its_section=True,
        ))
        if not self._container.notes.get_or_create(self._session_id).has_clarification(
                aclaracion.clarification_id):
            return "No se pudo insertar la aclaración.", None
        self.log_action(reporter, "insertar_aclaracion_anterior", clarification_id=cid)
        if aclaracion.in_whiteboard_class:
            mensaje = "Aclaración de la pizarra insertada al final de tus apuntes."
        elif aclaracion.whiteboard_during_slides:
            mensaje = ("Aclaración de la pizarra insertada en tus apuntes de la diapositiva "
                       f"{aclaracion.slide.number}.")
        else:
            mensaje = ("Aclaración insertada en tus apuntes de la diapositiva "
                       f"{aclaracion.slide.number}.")
        return mensaje, self.notes_text()
    def _es_pregunta(self, clarification_id: str) -> bool:
        """La aclaracion es la respuesta a una pregunta escrita del alumno (privada)."""
        try:
            aclaracion = self._container.clarifications.get(ClarificationId(clarification_id))
        except Exception:
            return False
        return getattr(aclaracion, "is_student_question", False) is True
    def report_clarification(self, reporter: str) -> str:
        vista = self._container.get_latest_clarification.execute(self._session_id)
        tienda = getattr(self._container, "feedback", None)
        if tienda is None or not vista or not vista.is_available:
            return "No hay ninguna aclaración sobre la que avisar."
        if self._es_pregunta(vista.clarification_id):
            # Respuesta a su propia pregunta: queda en las evidencias, sin avisar al profesor.
            self.log_action(reporter, "no_entendi", clarification_id=vista.clarification_id)
            return "Anotado: no te ha quedado clara la respuesta. Puedes volver a preguntar."
        nuevo = tienda.record(
            session_id=self._session_id.value,
            clarification_id=vista.clarification_id,
            clarification_text=vista.text,
            slide_number=vista.slide_number,
            reporter=reporter or "anonimo",
        )
        self.log_action(reporter, "no_entendi" if nuevo else "no_entendi_repetido",
                        clarification_id=vista.clarification_id)
        if not nuevo:
            return "Ya habías avisado de esta aclaración."
        logger.info("Alumno marca 'No entendi' en la aclaracion %s.", vista.clarification_id)
        return "Aviso enviado: no entendiste la aclaración. Queda registrado."
    # Escala de la valoracion: clave interna -> como se dice al alumno.
    VALORACIONES = {"correcta": "correcta", "insuficiente": "insuficiente", "erronea": "errónea"}
    def rate_clarification(self, reporter: str, rating: str) -> str:
        """Valoracion "correcta"/"insuficiente"/"erronea" de la ultima aclaracion. Solo queda
        como evidencia (Revision y paquete .zip): no avisa al profesor. Vale la ultima de
        cada alumno sobre cada aclaracion."""
        assert rating in self.VALORACIONES
        vista = self._container.get_latest_clarification.execute(self._session_id)
        if not vista or not vista.is_available:
            return "No hay ninguna aclaración que valorar."
        evidence = getattr(self._container, "evidence", None)
        from ...outbound.evidence import anonimo
        alumno = anonimo(reporter or "anonimo")
        acciones = {f"valoracion_{v}" for v in self.VALORACIONES}
        anterior = None
        if evidence is not None:
            for r in evidence.records(self._session_id.value):
                if (r.get("kind") == "alumno" and r.get("student") == alumno
                        and r.get("clarification_id") == vista.clarification_id
                        and r.get("action") in acciones):
                    anterior = r["action"].removeprefix("valoracion_")
        nombre = self.VALORACIONES[rating]
        if anterior == rating:
            return f"Ya la habías valorado como {nombre}."
        self.log_action(reporter, f"valoracion_{rating}", clarification_id=vista.clarification_id)
        if anterior:
            return f"Valoración cambiada: ahora {nombre}."
        return f"Valoración guardada: {nombre}. Gracias."
    def mark_for_review(self, reporter: str) -> tuple[str, str | None]:
        """"Revisar luego": marca silenciosa (no avisa al profesor durante la clase).
        Anade a los apuntes una linea [Revisar ...] y queda en el resumen final del profesor.
        Devuelve el aviso para el alumno y el texto de los apuntes si ha cambiado."""
        vista = self._container.get_latest_clarification.execute(self._session_id)
        tienda = getattr(self._container, "review_marks", None)
        if tienda is None or not vista or not vista.is_available:
            return "No hay ninguna aclaración que marcar.", None
        aclaracion = self._container.clarifications.get(ClarificationId(vista.clarification_id))
        pregunta = getattr(aclaracion, "is_student_question", False) is True
        if pregunta:
            # Respuesta a su pregunta: va a sus apuntes, pero no al resumen del profesor.
            notas_actuales = self._container.notes.get_or_create(self._session_id)
            if notas_actuales.has_review(aclaracion.clarification_id):
                return "Ya la habías marcado para revisar.", None
        else:
            nuevo = tienda.record(
                session_id=self._session_id.value,
                clarification_id=vista.clarification_id,
                clarification_text=vista.text,
                slide_number=vista.slide_number,
                reporter=reporter or "anonimo",
            )
            if not nuevo:
                return "Ya la habías marcado para revisar.", None
        self.log_action(reporter, "revisar_luego", clarification_id=vista.clarification_id)
        if aclaracion is None:
            return "Marcada para revisar.", None
        texto = vista.text
        if pregunta:
            texto = f"{texto.rstrip('.')}. Tu pregunta: «{aclaracion.student_question}»"
        elif aclaracion.trigger_fragment:
            texto = f"{texto.rstrip('.')}. Lo que dijo el profesor: «{aclaracion.trigger_fragment}»"
        with self._container.notes.transaction(self._session_id) as notas:
            notas.insert_review(
                clarification_id=aclaracion.clarification_id,
                slide=aclaracion.slide,
                text=texto,
                at=self._container.clock.now(),
                whiteboard=aclaracion.in_whiteboard_class,
                whiteboard_during_slides=aclaracion.whiteboard_during_slides,
            )
        return "Marcada para revisar. La tienes en tus apuntes.", self.notes_text()
    def request_clarification(self, reporter: str) -> str:
        """Boton "Pedir aclaracion": lo atiende el proceso del profesor (gui.py), que es el
        unico que puede pedir la foto de la pizarra a la pagina /profesor."""
        import httpx
        base = os.environ.get("COGNITIVE_AGENT_TEACHER_BASE_URL", "http://127.0.0.1:7870").rstrip("/")
        ruta = f"{base}/api/student/sessions/{self._session_id.value}/clarification/request"
        pulsado = time.time()  # la latencia y las alertas cuentan desde la pulsacion
        try:
            respuesta = httpx.post(ruta, timeout=10.0, trust_env=False)
        except httpx.HTTPError:
            logger.exception("No se pudo pedir la aclaracion al profesor en %s", base)
            return "No se pudo contactar con el sistema del profesor. Inténtalo de nuevo."
        if respuesta.status_code != 200:
            try:
                detalle = respuesta.json().get("detail", "")
            except ValueError:
                detalle = ""
            return f"No se pudo pedir la aclaración. {detalle}".strip()
        datos = respuesta.json()
        if not datos.get("accepted"):
            if datos.get("reason") == "peticion repetida":
                return "Ya se está preparando una aclaración. Espera unos segundos."
            return "Ahora mismo no se puede pedir una aclaración: no hay ninguna clase en marcha."
        cid = datos["clarification_id"]
        self._peticiones[reporter or "anonimo"] = cid
        self.log_action(reporter, "pedir_aclaracion", clarification_id=cid, at=pulsado)
        logger.info("Alumno pide una aclaracion (%s).", cid)
        return "Aclaración pedida. Llegará en unos segundos."
    PREGUNTA_MAX = 300
    def ask_question(self, reporter: str, question: str) -> tuple[str, bool]:
        """Pregunta escrita ("detallame el automata de la izquierda"). La atiende el proceso
        del profesor, como "Pedir aclaracion", pero el profesor no la ve. Devuelve el aviso
        y si se ha enviado (para vaciar el campo)."""
        import httpx
        pregunta = " ".join((question or "").split())
        if not pregunta:
            return "Escribe tu pregunta antes de enviarla.", False
        if len(pregunta) > self.PREGUNTA_MAX:
            return (f"La pregunta es demasiado larga: como mucho {self.PREGUNTA_MAX} caracteres.",
                    False)
        base = os.environ.get("COGNITIVE_AGENT_TEACHER_BASE_URL", "http://127.0.0.1:7870").rstrip("/")
        ruta = f"{base}/api/student/sessions/{self._session_id.value}/clarification/question"
        pulsado = time.time()
        try:
            respuesta = httpx.post(ruta, json={"question": pregunta}, timeout=10.0, trust_env=False)
        except httpx.HTTPError:
            logger.exception("No se pudo enviar la pregunta al proceso del profesor en %s", base)
            return "No se pudo contactar con el sistema. Inténtalo de nuevo.", False
        if respuesta.status_code != 200:
            try:
                detalle = respuesta.json().get("detail", "")
            except ValueError:
                detalle = ""
            return f"No se pudo enviar la pregunta. {detalle if isinstance(detalle, str) else ''}".strip(), False
        datos = respuesta.json()
        if not datos.get("accepted"):
            if datos.get("reason") == "pregunta repetida":
                return "Espera unos segundos antes de hacer otra pregunta.", False
            return "Ahora mismo no se puede preguntar: no hay ninguna clase en marcha.", False
        cid = datos["clarification_id"]
        self._peticiones[reporter or "anonimo"] = cid
        self.log_action(reporter, "preguntar", clarification_id=cid, detail=pregunta, at=pulsado)
        return "Pregunta enviada. La respuesta llegará en unos segundos.", True
    def request_status(self, reporter: str) -> str | None:
        """Mensaje cuando termina la aclaracion pedida; None si no hay nada que decir."""
        cid = self._peticiones.get(reporter or "anonimo")
        if not cid:
            return None
        aclaracion = self._container.clarifications.get(ClarificationId(cid))
        if aclaracion is None or not aclaracion.status.is_terminal:
            return None
        del self._peticiones[reporter or "anonimo"]
        if aclaracion.status.value == "ready":
            return ""  # la aclaracion aparece sola, con su aviso sonoro
        if aclaracion.is_student_question:
            if "foto" in (aclaracion.error or "").lower():
                return ("No se pudo responder a tu pregunta: la cámara del profesor no está "
                        "activa.")
            return "No se pudo responder a tu pregunta. Inténtalo de nuevo."
        if "foto" in (aclaracion.error or "").lower():
            return ("No se pudo generar la aclaración que pediste: la cámara del profesor "
                    "no está activa.")
        return "No se pudo generar la aclaración que pediste. Inténtalo de nuevo."
    def listen_clarification(self):
        try:
            salida = self._container.listen_clarification.execute(self._session_id)
        except NoClarificationAvailable as exc:
            return "", str(exc)
        return salida.text, "Reproduciendo la aclaracion."
    def announce_slide(self) -> str:
        notas = self._container.notes.get_or_create(self._session_id)
        actual = notas.current_slide
        donde = (
            f" Estas escribiendo en la diapositiva {actual.number}."
            if actual is not None
            else " Todavia no has escrito nada."
        )
        return f"{self.slide_label()}.{donde}"
    def jump_to_slide(self) -> str:
        return self._container.jump_to_slide_notes.execute(self._session_id).announcement
    def export_url(self, *, processed: bool):
        import urllib.parse
        documento = self._container.export_notes.execute(
            ExportNotesCommand(session_id=self._session_id, fmt="text", processed=processed)
        )
        destino = Path(tempfile.gettempdir()) / documento.filename
        destino.write_bytes(documento.content)
        aviso = (
            f"Apuntes descargados. {documento.disclaimer}"
            if documento.processed
            else "Apuntes descargados tal y como los escribiste, sin procesar."
        )
        prefix = '/alumno' if os.environ.get('COGNITIVE_AGENT_REMOTE_CAPTURE') == '1' else ''
        url = prefix + "/gradio_api/file=" + urllib.parse.quote(str(destino).replace("\\", "/"))
        return f"{time.time_ns()}|{url}", aviso
def _lugar_para_alumno(aclaracion) -> str:
    """Cabecera en «Aclaraciones anteriores»: la pregunta del alumno o el lugar."""
    if getattr(aclaracion, "is_student_question", False) is True:
        pregunta = aclaracion.student_question
        if len(pregunta) > 60:
            pregunta = pregunta[:57].rstrip() + "…"
        return f"Respuesta a «{pregunta}»"
    return aclaracion.place_label
def _bridge_value(valor: str = "") -> str:
    return f'<span data-value="{html_lib.escape(valor or "", quote=True)}"></span>'
def build_student_app(
    container: Container, session_id: SessionId, *, follow_latest: bool = False
):
    import gradio as gr
    ui = StudentUiAdapter(container, session_id, follow_latest=follow_latest)
    atajos = container.settings.accessibility.shortcuts
    conflictos = shortcut_registry.conflicts(atajos)
    if conflictos:
        for enlace in conflictos:
            logger.warning(
                "El atajo %s puede no funcionar: %s Alternativa: %s",
                enlace.combo,
                enlace.conflict.detail,
                enlace.conflict.suggestion,
            )
    with gr.Blocks(title="Cognitive Agent") as demo:
        gr.HTML(
            """            <header class="student-header">
              <div class="student-header-row">
                <div class="student-brand">
                  <h1 class="student-title">Cognitive Agent</h1>
                </div>
                <div class="student-header-actions">
                  <div class="student-status-pill" aria-hidden="true">Sesión sincronizada</div>
                  <button
                    id="student-settings-btn"
                    class="student-settings-button"
                    type="button"
                    aria-label="Ajustes"
                    title="Ajustes"
                    aria-expanded="false"
                    aria-controls="student-settings-panel"
                  ><span aria-hidden="true">&#9881;</span></button>
                </div>
              </div>
            </header>
            <section
              id="student-settings-panel"
              class="student-settings-panel"
              aria-labelledby="student-settings-title"
              hidden
            >
              <h2 id="student-settings-title" class="student-settings-title">Ajustes</h2>
              <div class="student-setting">
                <label for="student-reading-rate">Velocidad de lectura</label>
                <select id="student-reading-rate">
                  <option value="1">x1</option>
                  <option value="1.5">x1,5</option>
                  <option value="2">x2</option>
                  <option value="3">x3</option>
                </select>
              </div>
              <div class="student-setting">
                <label class="student-setting-toggle" for="student-sound-enabled">
                  <input id="student-sound-enabled" type="checkbox" checked>
                  <span>Aviso sonoro</span>
                </label>
              </div>
            </section>
"""
        )
        gr.Textbox(
            label="Clave de sesión",
            type="password",
            elem_classes=["sr-focus"],
            visible=False,
            show_label=False,
        )
        gr.Button("Conectar", variant="primary", visible=False)
        with gr.Column(elem_classes=["student-shell"]):
            with gr.Column(elem_classes=["student-panel", "clarification-panel"]):
                btn_announce_slide = gr.Button(
                    "Leer diapositiva",
                    visible=True,
                    variant="secondary",
                    elem_id="announce-slide-btn",
                )
                btn_insert_aclaracion = gr.Button(
                    "Insertar aclaración",
                    visible=True,
                    variant="secondary",
                    elem_id="insert-clar-btn",
                )
                btn_jump_slide_notes = gr.Button(
                    "Ir a notas de esta diapositiva",
                    visible=True,
                    variant="secondary",
                    elem_id="jump-slide-notes-btn",
                )
                gr.HTML(
                    """                    <div class="panel-title-row">
                      <h2 class="field-heading">Aclaración</h2>
                    </div>
"""
                )
                output_respuesta = gr.Textbox(
                    label=None,
                    show_label=False,
                    interactive=False,
                    lines=6,
                    elem_id="respuesta-llm",
                    elem_classes=["sr-focus"],
                )
                btn_escuchar = gr.Button(
                    "ESCUCHAR ACLARACIÓN", visible=False, variant="stop", elem_id="escuchar-btn"
                )
                with gr.Row(elem_classes=["student-request-row"]):
                    btn_pedir = gr.Button(
                        "Pedir aclaración",
                        variant="secondary",
                        elem_id="pedir-aclaracion-btn",
                        elem_classes=["sr-focus"],
                    )
                    btn_no_entendi = gr.Button(
                        "No entendí",
                        visible=False,
                        variant="secondary",
                        elem_id="no-entendi-btn",
                        elem_classes=["sr-focus"],
                    )
                    btn_revisar = gr.Button(
                        "Revisar luego",
                        visible=False,
                        variant="secondary",
                        elem_id="revisar-luego-btn",
                        elem_classes=["sr-focus"],
                    )
                with gr.Row(elem_classes=["student-request-row"]):
                    btn_correcta = gr.Button(
                        "Correcta",
                        visible=False,
                        variant="secondary",
                        elem_id="valorar-correcta-btn",
                        elem_classes=["sr-focus"],
                    )
                    btn_insuficiente = gr.Button(
                        "Insuficiente",
                        visible=False,
                        variant="secondary",
                        elem_id="valorar-insuficiente-btn",
                        elem_classes=["sr-focus"],
                    )
                    btn_erronea = gr.Button(
                        "Errónea",
                        visible=False,
                        variant="secondary",
                        elem_id="valorar-erronea-btn",
                        elem_classes=["sr-focus"],
                    )
                estado_no_entendi = gr.HTML(
                    value='<p class="feedback-status" role="status" aria-live="polite"></p>',
                    elem_id="no-entendi-estado",
                )
                # Pregunta escrita al modelo ("detállame el autómata de la izquierda").
                # La respuesta llega como una aclaración más. El profesor no la ve.
                with gr.Row(elem_classes=["student-question-row"]):
                    campo_pregunta = gr.Textbox(
                        label="Pregunta sobre la clase",
                        placeholder="Por ejemplo: detállame el autómata de la izquierda",
                        lines=1,
                        max_lines=3,
                        max_length=StudentUiAdapter.PREGUNTA_MAX,
                        elem_id="pregunta-alumno",
                        elem_classes=["sr-focus"],
                        scale=4,
                    )
                    btn_preguntar = gr.Button(
                        "Preguntar",
                        variant="secondary",
                        elem_id="preguntar-btn",
                        elem_classes=["sr-focus"],
                        scale=1,
                    )
                # La lista la construye STUDENT_JS a partir de "historial-datos"; este
                # bloque no se actualiza nunca desde Python para no mover el foco.
                gr.HTML(
                    """                    <section class="history" aria-label="Historial de aclaraciones">
                      <button id="historial-toggle" class="history-toggle" type="button"
                        aria-expanded="false" aria-controls="historial-contenido"
                      >Aclaraciones anteriores (0)</button>
                      <div id="historial-contenido" class="history-body" hidden>
                        <p id="historial-vacio" class="history-empty" tabindex="-1"
                        >Todavía no hay aclaraciones anteriores.</p>
                        <ul id="historial-lista" class="history-list"
                          aria-label="Aclaraciones anteriores"></ul>
                      </div>
                    </section>
"""
                )
                historial_cid = gr.Textbox(
                    value="", show_label=False, container=False, elem_id="historial-cid"
                )
                btn_historial_insertar = gr.Button(
                    "Insertar aclaración anterior", elem_id="historial-insertar-btn"
                )
                output_session_title = gr.Textbox(
                    label="Título de la sesión",
                    interactive=True,
                    placeholder="Título de la sesión (lo pone el profesor o tú)...",
                    elem_id="titulo-sesion",
                    elem_classes=["sr-focus"],
                    visible=False,
                    show_label=False,
                )
            with gr.Column(elem_classes=["student-panel", "notes-panel"]):
                gr.HTML(
                    """                    <div class="panel-title-row">
                      <h2 class="field-heading">Notas</h2>
                    </div>
"""
                )
                output_notas_alumno = gr.Textbox(
                    label=None,
                    show_label=False,
                    interactive=True,
                    lines=16,
                    placeholder="Escribe aquí tus apuntes...",
                    elem_id="notas-alumno",
                    elem_classes=["sr-focus"],
                )
                with gr.Row(elem_classes=["student-actions"]):
                    btn_descargar_notas = gr.Button(
                        "Descargar notas",
                        variant="secondary",
                        elem_id="descargar-notas-btn",
                        elem_classes=["sr-focus"],
                    )
                    btn_descargar_notas_formateadas = gr.Button(
                        "Descargar notas formateadas",
                        variant="secondary",
                        elem_id="descargar-notas-formateadas-btn",
                        elem_classes=["sr-focus"],
                    )
                output_slide_text = gr.HTML(
                    value=_bridge_value("Sin PDF"),
                    elem_id="slide-sync",
                )
        beep_trigger = gr.HTML(value=_bridge_value(""), elem_id="beep-trigger")
        puente_locucion = gr.HTML(value=_bridge_value(""), elem_id="puente-locucion")
        descarga_url = gr.HTML(value=_bridge_value(""), elem_id="descarga-trigger")
        historial_datos = gr.HTML(value=_bridge_value(""), elem_id="historial-datos")
        tts_audio = gr.Audio(
            value=None,
            label="Audio asistente",
            autoplay=True,
            interactive=False,
            elem_id="tts-audio",
            show_label=False,
        )
        def _estado(mensaje: str) -> str:
            # La marca invisible obliga a releer el aviso aunque el texto se repita.
            marca = f'<span hidden>{time.time_ns()}</span>' if mensaje else ""
            return ('<p class="feedback-status" role="status" aria-live="polite">'
                    f'{html_lib.escape(mensaje)}{marca}</p>')
        def _quien(request) -> str:
            return getattr(request, "session_hash", None) or "anonimo"
        def _historial(request, *, force: bool = False):
            datos = ui.history_payload(_quien(request), force=force)
            return _bridge_value(datos) if datos is not None else gr.update()
        def on_tick(texto_notas: str, titulo: str, request=None):
            if ui.follow_latest_session():
                aclaracion, aclaracion_id = ui.clarification_state()
                if aclaracion:
                    ui.note_delivery(_quien(request), aclaracion_id)
                return (
                    _historial(request, force=True),
                    gr.update(value=ui.notes_text()),
                    _bridge_value(ui.slide_label()),
                    gr.update(value=aclaracion),
                    gr.update(visible=bool(aclaracion)),
                    gr.update(visible=bool(aclaracion)),
                    gr.update(visible=bool(aclaracion)),
                    gr.update(visible=bool(aclaracion)),
                    gr.update(visible=bool(aclaracion)),
                    gr.update(visible=bool(aclaracion)),
                    _bridge_value(aclaracion_id),
                    gr.update(value=ui.session_title()),
                    gr.update(),
                )
            titulo_nuevo = ui.sync_title(titulo)
            nuevo, _ = ui.update_notes(texto_notas, is_keystroke=False)
            ui.drain_announcements()
            aclaracion, aclaracion_id = ui.clarification_state()
            disponible = bool(aclaracion)
            if disponible:
                ui.note_delivery(_quien(request), aclaracion_id)
            estado_peticion = ui.request_status(_quien(request))
            return (
                _historial(request),
                gr.update(value=nuevo) if nuevo is not None else gr.update(),
                _bridge_value(ui.slide_label()),
                aclaracion or gr.update(),
                gr.update(visible=disponible),
                gr.update(visible=disponible),
                gr.update(visible=disponible),
                gr.update(visible=disponible),
                gr.update(visible=disponible),
                gr.update(visible=disponible),
                _bridge_value(aclaracion_id) if disponible else gr.update(),
                gr.update(value=titulo_nuevo) if titulo_nuevo is not None else gr.update(),
                _estado(estado_peticion) if estado_peticion is not None else gr.update(),
            )
        def on_notas(texto: str):
            nuevo, _ = ui.update_notes(texto, is_keystroke=True)
            return gr.update(value=nuevo) if nuevo is not None else gr.update()
        def on_titulo(titulo: str):
            ui.rename_session(titulo)
            return gr.update()
        def on_escuchar(request=None):
            import time
            texto, _ = ui.listen_clarification()
            if texto:
                ui.log_action(_quien(request), "escuchar",
                              clarification_id=ui.latest_clarification_id())
            return _bridge_value(f"{time.time_ns()}|{texto}") if texto else gr.update()
        def on_no_entendi(request=None):
            mensaje = ui.report_clarification(_quien(request))
            return _estado(mensaje)
        def on_correcta(request=None):
            return _estado(ui.rate_clarification(_quien(request), "correcta"))
        def on_insuficiente(request=None):
            return _estado(ui.rate_clarification(_quien(request), "insuficiente"))
        def on_erronea(request=None):
            return _estado(ui.rate_clarification(_quien(request), "erronea"))
        def on_revisar(request=None):
            mensaje, notas = ui.mark_for_review(_quien(request))
            return _estado(mensaje), (gr.update(value=notas) if notas is not None else gr.update())
        def on_pedir(request=None):
            return _estado(ui.request_clarification(_quien(request)))
        def on_preguntar(texto: str, request=None):
            mensaje, enviada = ui.ask_question(_quien(request), texto)
            return _estado(mensaje), (gr.update(value="") if enviada else gr.update())
        def on_insertar_anterior(cid: str, request=None):
            mensaje, notas = ui.insert_previous_clarification(_quien(request), cid)
            return (_estado(mensaje),
                    gr.update(value=notas) if notas is not None else gr.update(),
                    _historial(request))
        def on_insertar(request=None):
            texto, _ = ui.insert_clarification()
            ui.log_action(_quien(request), "insertar_aclaracion",
                          clarification_id=ui.latest_clarification_id())
            return gr.update(value=texto) if texto is not None else gr.update()
        def on_ir(request=None):
            ui.jump_to_slide()
            ui.log_action(_quien(request), "ir_a_notas")
        def on_descargar_bruto(texto_notas: str, request=None):
            ui.update_notes(texto_notas, is_keystroke=False)
            url, _ = ui.export_url(processed=False)
            ui.log_action(_quien(request), "descargar_notas")
            return _bridge_value(url)
        def on_descargar_procesado(texto_notas: str, request=None):
            ui.update_notes(texto_notas, is_keystroke=False)
            url, _ = ui.export_url(processed=True)
            ui.log_action(_quien(request), "descargar_notas_formateadas")
            return _bridge_value(url)
        def on_load(request=None):
            ui.reset_view_state()
            ui.log_action(_quien(request), "conectado")
            aclaracion, _ = ui.clarification_state()
            return (
                _historial(request, force=True),
                ui.notes_text(),
                ui.session_title(),
                _bridge_value(ui.slide_label()),
                aclaracion,
                gr.update(visible=bool(aclaracion)),
                gr.update(visible=bool(aclaracion)),
                gr.update(visible=bool(aclaracion)),
                gr.update(visible=bool(aclaracion)),
                gr.update(visible=bool(aclaracion)),
                gr.update(visible=bool(aclaracion)),
            )
        output_notas_alumno.input(
            on_notas, inputs=[output_notas_alumno], outputs=[output_notas_alumno]
        )
        output_session_title.change(
            on_titulo, inputs=[output_session_title], outputs=[output_session_title]
        )
        btn_escuchar.click(on_escuchar, outputs=[puente_locucion])
        btn_no_entendi.click(on_no_entendi, outputs=[estado_no_entendi])
        btn_pedir.click(on_pedir, outputs=[estado_no_entendi])
        btn_revisar.click(on_revisar, outputs=[estado_no_entendi, output_notas_alumno])
        btn_correcta.click(on_correcta, outputs=[estado_no_entendi])
        btn_insuficiente.click(on_insuficiente, outputs=[estado_no_entendi])
        btn_erronea.click(on_erronea, outputs=[estado_no_entendi])
        btn_insert_aclaracion.click(on_insertar, outputs=[output_notas_alumno])
        btn_preguntar.click(on_preguntar, inputs=[campo_pregunta],
                            outputs=[estado_no_entendi, campo_pregunta])
        campo_pregunta.submit(on_preguntar, inputs=[campo_pregunta],
                              outputs=[estado_no_entendi, campo_pregunta])
        btn_historial_insertar.click(
            on_insertar_anterior, inputs=[historial_cid],
            outputs=[estado_no_entendi, output_notas_alumno, historial_datos],
        )
        btn_jump_slide_notes.click(on_ir, outputs=[])
        btn_descargar_notas.click(
            on_descargar_bruto, inputs=[output_notas_alumno], outputs=[descarga_url]
        )
        btn_descargar_notas_formateadas.click(
            on_descargar_procesado, inputs=[output_notas_alumno], outputs=[descarga_url]
        )
        # Gradio inyecta la peticion segun la anotacion; con "from __future__ import
        # annotations" seria una cadena que no sabe resolver dentro de esta funcion.
        for manejador in (on_tick, on_escuchar, on_no_entendi, on_pedir, on_revisar, on_correcta, on_insuficiente, on_erronea,
                           on_insertar, on_insertar_anterior, on_preguntar, on_ir,
                           on_descargar_bruto, on_descargar_procesado, on_load):
            manejador.__annotations__ = {"request": gr.Request}
        demo.load(
            on_load,
            outputs=[
                historial_datos,
                output_notas_alumno,
                output_session_title,
                output_slide_text,
                output_respuesta,
                btn_escuchar,
                btn_no_entendi,
                btn_revisar,
                btn_correcta,
                btn_insuficiente,
                btn_erronea,
            ],
        )
        gr.Timer(1.0).tick(
            on_tick,
            inputs=[output_notas_alumno, output_session_title],
            outputs=[
                historial_datos,
                output_notas_alumno,
                output_slide_text,
                output_respuesta,
                btn_escuchar,
                btn_no_entendi,
                btn_revisar,
                btn_correcta,
                btn_insuficiente,
                btn_erronea,
                beep_trigger,
                output_session_title,
                estado_no_entendi,
            ],
        )
        demo.load(fn=None, js=STUDENT_JS)
    demo.cognitive_agent_launch_kwargs = {
        "theme": gr.themes.Soft(),
        "css": STUDENT_CSS,
        "footer_links": [],
        "allowed_paths": [tempfile.gettempdir()],
    }
    if os.environ.get('COGNITIVE_AGENT_REMOTE_CAPTURE') == '1':
        demo.cognitive_agent_launch_kwargs.update(
            root_path='/alumno',
            head="""<script src="/static/gradio-transport.js?v=original-1">
</script><script type="module" src="/static/presence.js">
</script>
""",
        )
    return demo
def launch_student_app(demo, **kwargs) -> None:
    opciones = dict(getattr(demo, "cognitive_agent_launch_kwargs", {}))
    opciones.update(kwargs)
    demo.launch(**opciones)
