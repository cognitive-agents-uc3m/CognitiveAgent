// Página /revision: evidencias de cada clase (solo lectura). El micrófono está en /profesor.
import './presence.js';
const $ = id => document.getElementById(id);
let selected = '', chosenByUser = false, lastSignature = '', sessions = [];

async function api(path) {
  const r = await fetch(path, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
  if (!r.ok) throw Error(`Error del servidor (${r.status})`);
  return r.json();
}
const seg = ms => (ms === null || ms === undefined) ? '—' : (ms / 1000).toLocaleString('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const hora = ts => ts ? new Date(ts * 1000).toLocaleTimeString('es-ES') : '';
const fecha = iso => iso ? new Date(iso).toLocaleString('es-ES', { dateStyle: 'short', timeStyle: 'short' }) : '';
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') node.className = v; else if (k === 'text') node.textContent = v; else node.setAttribute(k, v);
  }
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
}

async function download(path, fallbackName) {
  const response = await fetch(path, { cache: 'no-store' });
  if (!response.ok) throw Error('No se pudo descargar.');
  const disposition = response.headers.get('Content-Disposition') || '';
  const name = (disposition.match(/filename="([^"]+)"/) || [])[1] || fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = el('a', { href: url, download: name }); document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
function action(button, fn) {
  button.onclick = async () => {
    button.disabled = true;
    try { await fn(); $('problem').textContent = ''; } catch (e) { $('problem').textContent = e.message; }
    finally { button.disabled = !selected; }
  };
}
action($('download-zip'), () => download(`/api/evidence/sessions/${selected}/export`, 'evidencias.zip'));
action($('download-conversation'), () => download(`/api/classroom/sessions/${selected}/conversation/export`, 'conversacion-profesor-ia.txt'));
$('refresh').onclick = () => { lastSignature = ''; refreshAll(); };
$('session-select').onchange = () => { selected = $('session-select').value; chosenByUser = true; lastSignature = ''; refreshSummary(); };

async function refreshSessions() {
  const data = await api('/api/evidence/sessions');
  sessions = data.sessions;
  if (!chosenByUser || !sessions.some(s => s.session_id === selected)) selected = sessions[0]?.session_id || '';
  const select = $('session-select');
  select.replaceChildren(...(sessions.length ? sessions.map(s => {
    const label = `${s.active ? '● En curso · ' : ''}${s.title || 'Clase sin título'} · ${fecha(s.started_at)} · ${s.session_id.slice(0, 8)}`;
    return new Option(label, s.session_id, false, s.session_id === selected);
  }) : [new Option('Todavía no hay clases', '')]));
  $('download-zip').disabled = $('download-conversation').disabled = !selected;
}

async function refreshStatus() {
  try {
    const status = await api('/api/classroom/status');
    const failures = Object.entries(status.health.checks || {}).filter(([, c]) => !c.ok).map(([n]) => n);
    $('status').textContent = `Servidor: conectado · Página del profesor: ${status.interfaces.profesor.connected ? 'abierta' : 'sin conexión reciente'} · Comprobaciones: ${status.health.ok ? 'correctas' : 'revisar ' + (failures.join(', ') || 'configuración')}`;
  } catch { $('status').textContent = 'No se puede comprobar el estado: conexión con el servidor interrumpida.'; }
}

function renderSummary(d) {
  const c = d.counts, s = d.session;
  const dur = s.duration_seconds ? `${Math.floor(s.duration_seconds / 60)} min ${s.duration_seconds % 60} s` : (s.active ? 'en curso' : '—');
  const cards = [
    [dur, 'Duración'], [s.mode === 'pizarra' ? 'Pizarra' : `PDF · ${s.slide_count} diap.`, 'Modo de la clase'],
    [c.frases, 'Frases del profesor'], [c.frases_con_deixis, 'Con expresión deíctica'],
    [c.descartadas_jev, 'Descartadas por JEV'],
    [`${c.aclaraciones_listas}/${c.aclaraciones}`, 'Aclaraciones generadas'],
    [c.aclaraciones_fallidas, 'Aclaraciones fallidas'],
    [`${c.aclaraciones_diapositiva} / ${c.aclaraciones_pizarra}`, 'Desde diapositiva / pizarra'],
    [c.entregadas_alumno, 'Recibidas por el alumno'], [c.alumnos, 'Alumnos conectados'],
    [c.peticiones_alumno, 'Pedidas por el alumno'],
    [c.preguntas_alumno ?? 0, 'Preguntas escritas por el alumno'],
    ...(() => {
      const ok = c.valoraciones_correctas ?? 0, poco = c.valoraciones_insuficientes ?? 0, mal = c.valoraciones_erroneas ?? 0;
      const total = ok + poco + mal;
      return [
        [total ? `${ok} / ${poco} / ${mal}` : '—', 'Valoraciones: correctas / insuficientes / erróneas'],
        [total ? `${Math.round(100 * ok / total)} %` : '—', 'Valoradas como correctas'],
      ];
    })(),
    [c.escuchas, 'Escuchas'], [c.no_entendi, '«No entendí»'], [c.para_revisar ?? 0, 'Para revisar luego'],
  ];
  $('summary').replaceChildren(...cards.map(([v, l]) => el('div', { class: 'card' }, el('b', { text: String(v) }), el('span', { text: l }))));
  const total = d.latency.total_ms;
  $('t-resumen').textContent = total.n ? `Resumen · latencia total mediana ${seg(total.mediana)} s` : 'Resumen';
}

function renderLatency(d) {
  $('latency').tBodies[0].replaceChildren(...Object.values(d.latency).map(v => el('tr', {},
    el('td', { text: v.label }), el('td', { class: 'num', text: String(v.n) }),
    ...['media', 'mediana', 'p90', 'min', 'max'].map(k => el('td', { class: 'num', text: v.n ? seg(v[k]) : '—' })))));
}

function renderClarifications(d) {
  const box = $('clarifications');
  const open = new Set([...box.querySelectorAll('details[open]')].map(x => x.dataset.id));
  if (!d.clarifications.length) { box.replaceChildren(el('p', { class: 'empty', text: 'Sin aclaraciones en esta clase.' })); return; }
  box.replaceChildren(...d.clarifications.map((f, i) => {
    const ok = f.status === 'ready';
    const where = f.mode === 'pizarra' ? 'Pizarra' : `Diapositiva ${f.slide_number ?? '?'}`;
    const summary = el('summary', {},
      el('strong', { text: `#${i + 1}` }), el('span', { text: hora(f.requested_at) }),
      el('span', { class: `tag ${f.mode === 'pizarra' ? 'pizarra' : ''}`, text: where }),
      f.origin === 'alumno' ? el('span', { class: 'tag', text: 'Pedida por el alumno' }) : null,
      f.origin === 'pregunta' ? el('span', { class: 'tag', text: 'Pregunta del alumno' }) : null,
      el('span', { class: `tag ${ok ? 'ok' : 'fail'}`, text: ok ? 'lista' : f.status }),
      el('span', { text: `total ${seg(f.total_ms)} s${f.total_hasta === 'servidor' ? ' (sin alumno)' : ''}` }),
      f.no_entendi ? el('span', { class: 'tag fail', text: `«No entendí» ×${f.no_entendi}` }) : null,
      f.rating_correct ? el('span', { class: 'tag ok', text: `Correcta ×${f.rating_correct}` }) : null,
      f.rating_insufficient ? el('span', { class: 'tag pizarra', text: `Insuficiente ×${f.rating_insufficient}` }) : null,
      f.rating_wrong ? el('span', { class: 'tag fail', text: `Errónea ×${f.rating_wrong}` }) : null,
      el('span', { class: 'empty', text: (f.trigger_fragment || '').slice(0, 90) }));
    const kv = el('dl', { class: 'kv' });
    const add = (k, v) => { if (v !== null && v !== undefined && v !== '') kv.append(el('dt', { text: k }), el('dd', { text: String(v) })); };
    add('Expresión', f.expression); add('Modelo', f.model);
    add('Tokens', f.input_tokens != null ? `${f.input_tokens} entrada · ${f.output_tokens ?? '?'} salida` : '');
    add('Confianza JEV', typeof f.jev_probability === 'number' ? `${Math.round(f.jev_probability * 100)} %` : '');
    add('Envío del audio', f.envio_audio_ms != null ? `${seg(f.envio_audio_ms)} s` : '');
    add('Transcripción y detección', f.transcripcion_deteccion_ms != null ? `${seg(f.transcripcion_deteccion_ms)} s` : '');
    add('Captura de la foto', f.captura_foto_ms != null ? `${seg(f.captura_foto_ms)} s` : '');
    add('Modelo (Gemini)', f.modelo_ms != null ? `${seg(f.modelo_ms)} s` : '');
    add('Generación completa', f.generacion_ms != null ? `${seg(f.generacion_ms)} s` : '');
    add('Entrega al alumno', f.entrega_alumno_ms != null ? `${seg(f.entrega_alumno_ms)} s` : 'no la recibió ningún alumno');
    add('Escuchada', f.listened ? 'sí' : 'no');
    const body = el('div', {},
      f.origin === 'pregunta' ? el('p', { text: 'Pregunta del alumno (no se muestra al profesor):' }) : null,
      f.origin === 'pregunta' ? el('div', { class: 'quote', text: f.student_question || '' }) : null,
      el('p', { text: f.origin !== 'profesor' ? 'Lo último que dijo el profesor:' : 'Profesor:' }), el('div', { class: 'quote', text: f.trigger_fragment || '' }),
      el('p', { text: ok ? 'Aclaración:' : 'Error:' }), el('div', { class: 'quote', text: ok ? f.text : (f.error || f.status) }), kv);
    if (f.photo) body.append(el('div', { class: 'photos' }, ...f.photo.images.map(name => {
      const href = `/api/pizarra/review/${f.photo.id}/${name}`;
      return el('a', { href, target: '_blank', rel: 'noopener' }, el('img', { src: href, loading: 'lazy', alt: name === 'original.jpg' ? 'Foto original de la cámara' : 'Imagen enviada a Gemini' }));
    })));
    if (f.prompt) body.append(el('details', {}, el('summary', { text: `Prompt enviado (${f.prompt_version || 'sin versión'})` }), el('pre', { text: f.prompt })));
    const item = el('details', { class: 'item' }, summary, body);
    item.dataset.id = f.clarification_id;
    if (open.has(f.clarification_id)) item.open = true;
    return item;
  }));
}

function renderStudent(d) {
  const counts = d.student_action_counts;
  const labels = { conectado: 'Conexiones', aclaracion_recibida: 'Aclaraciones recibidas', pedir_aclaracion: 'Aclaraciones pedidas', preguntar: 'Preguntas escritas',escuchar: 'Escuchas', no_entendi: '«No entendí»', revisar_luego: 'Para revisar luego', valoracion_correcta: 'Valoradas como correctas', valoracion_insuficiente: 'Valoradas como insuficientes', valoracion_erronea: 'Valoradas como erróneas', insertar_aclaracion: 'Insertadas en apuntes', insertar_aclaracion_anterior: 'Anteriores insertadas en apuntes',ir_a_notas: 'Ir a notas', descargar_notas: 'Descargas de apuntes', descargar_notas_formateadas: 'Descargas formateadas' };
  $('student-counts').replaceChildren(...Object.entries(labels).filter(([k]) => counts[k]).map(([k, l]) =>
    el('div', { class: 'card' }, el('b', { text: String(counts[k]) }), el('span', { text: l }))));
  const index = Object.fromEntries(d.clarifications.map((f, i) => [f.clarification_id, `#${i + 1}`]));
  const rows = d.student_actions.slice().reverse();
  $('student').tBodies[0].replaceChildren(...(rows.length ? rows.map(a => el('tr', {},
    el('td', { text: hora(a.at) }), el('td', { text: a.student }), el('td', { text: a.label }),
    el('td', { text: a.clarification_id ? (index[a.clarification_id] || a.clarification_id.slice(0, 8)) : '' })))
    : [el('tr', {}, el('td', { colspan: '4', class: 'empty', text: 'El alumno todavía no ha hecho nada en esta clase.' }))]));
}

function renderTeacher(d) {
  const rows = (d.teacher_actions || []).slice().reverse();
  $('teacher').tBodies[0].replaceChildren(...(rows.length ? rows.map(a => el('tr', {},
    el('td', { text: hora(a.at) }), el('td', { text: a.label }), el('td', { text: a.detail || '' })))
    : [el('tr', {}, el('td', { colspan: '3', class: 'empty', text: 'Sin acciones del profesor registradas.' }))]));
}

async function renderConversation() {
  try {
    const r = await fetch(`/api/classroom/sessions/${selected}/conversation/export`, { cache: 'no-store' });
    const text = r.ok ? await r.text() : '';
    const body = text.split('\n').slice(3).join('\n').trim();
    $('conversation').textContent = body || 'Sin conversación.';
    $('conversation').classList.toggle('empty', !body);
  } catch { /* se reintenta en la siguiente actualización */ }
}

async function refreshSummary() {
  if (!selected) return;
  try {
    const d = await api(`/api/evidence/sessions/${selected}`);
    const signature = JSON.stringify(d);
    if (signature === lastSignature) return;
    lastSignature = signature;
    renderSummary(d); renderLatency(d); renderClarifications(d); renderStudent(d); renderTeacher(d);
    await renderConversation();
    $('problem').textContent = '';
  } catch (e) { $('problem').textContent = e.message; }
}

async function refreshAll() {
  try { await refreshSessions(); } catch (e) { $('problem').textContent = e.message; }
  await Promise.all([refreshStatus(), refreshSummary()]);
}
async function loop() {
  await refreshAll();
  // Solo se refresca solo mientras la clase elegida sigue en curso.
  const active = sessions.find(s => s.session_id === selected)?.active;
  setTimeout(loop, active ? 3000 : 10000);
}
loop();
