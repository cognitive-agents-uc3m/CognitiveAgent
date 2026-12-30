// Señalar a distancia: elige la caja de la diapositiva por la que pasa la línea del brazo.
//
// La cámara da la dirección del brazo, no a qué distancia se señala. La línea se lleva a
// la diapositiva con la calibración y, de las cajas que atraviesa, gana la que cruza más
// cerca de su centro (en proporción al tamaño de la caja); si empatan, la más próxima a
// la mano. Todo en coordenadas 0-1 de la diapositiva.

// Las cajas «inherited» copian la de otro elemento y suelen estar mal situadas; «page» es
// la diapositiva entera.
const RANGO = { 'model-id': 0, text: 0, 'visual-order': 0, 'text-union': 1, children: 1, 'visual-region': 2 };
const GRUPOS = new Set(['section', 'article', 'aside', 'div', 'header', 'footer', 'nav', 'ul', 'ol', 'dl', 'li', 'dd']);
// Se señalan como un todo: lo que llevan dentro no compite por separado.
const ENTEROS = 'figure, table, pre';
const AREA_MAXIMA = 0.9;
const EMPATE = 0.1;
const CAMBIO_MS = 300;    // tiempo que otra caja debe ganar para quitarle el sitio a la actual
const PERDIDA_MS = 500;   // tiempo sin cruzar ninguna caja antes de soltar la actual

const area = b => (b.x1 - b.x0) * (b.y1 - b.y0);
const clave = b => [b.x0, b.y0, b.x1, b.y1].join(',');
const centro = b => ({ x: (b.x0 + b.x1) / 2, y: (b.y0 + b.y1) / 2 });
const contiene = (b, p) => p.x >= b.x0 && p.x <= b.x1 && p.y >= b.y0 && p.y <= b.y1;

function leerCaja(elemento) {
  const n = (elemento.getAttribute('data-bbox') || '').split(',').map(Number);
  if (n.length !== 4 || !n.every(Number.isFinite)) return null;
  const caja = { x0: n[0], y0: n[1], x1: n[2], y1: n[3] };
  return area(caja) > 0 ? caja : null;
}

// Devuelve { todas, candidatas }: «todas» son las que usa el servidor para saber qué hay en
// un punto; «candidatas», los elementos concretos que se pueden elegir señalando.
export function leerCajas(descripcion) {
  const elementos = [...descripcion.querySelectorAll('[data-bbox]')];
  const todas = elementos.map(leerCaja).filter(Boolean);
  const porSitio = new Map();
  for (const elemento of elementos) {
    const rango = RANGO[elemento.getAttribute('data-bbox-source')];
    const caja = leerCaja(elemento);
    if (rango === undefined || !caja || area(caja) >= AREA_MAXIMA) continue;
    if (elemento.parentElement?.closest(ENTEROS)) continue;
    if (GRUPOS.has(elemento.tagName.toLowerCase()) && agrupaOtras(elemento, caja)) continue;
    const previa = porSitio.get(clave(caja));
    if (!previa || rango < previa.rango) porSitio.set(clave(caja), { ...caja, rango });
  }
  return { todas, candidatas: [...porSitio.values()] };
}
// Solo agrupa si su caja cubre la de otro elemento bien situado que lleva dentro. Una
// viñeta con sublista tiene su propia caja, que no cubre la de las subviñetas.
function agrupaOtras(elemento, caja) {
  return [...elemento.querySelectorAll('[data-bbox]')].some(hijo => {
    const rango = RANGO[hijo.getAttribute('data-bbox-source')];
    const otra = rango !== undefined && leerCaja(hijo);
    return otra && clave(otra) !== clave(caja) && contiene(caja, centro(otra));
  });
}

// Tramo de la línea del brazo que cae sobre la diapositiva, de la mano hacia fuera.
export function tramoEnDiapositiva(origen, direccion, esquinas, homografia) {
  let entrada = 0, salida = Infinity;
  for (let i = 0; i < 4; i++) {   // recorte de la semirrecta contra cada lado del cuadrilátero
    const a = esquinas[i], b = esquinas[(i + 1) % 4];
    const nx = -(b.y - a.y), ny = b.x - a.x;   // normal hacia dentro (esquinas en sentido horario)
    const dentro = nx * (origen.x - a.x) + ny * (origen.y - a.y);
    const avance = nx * direccion.x + ny * direccion.y;
    if (Math.abs(avance) < 1e-9) { if (dentro < 0) return null; continue; }
    const t = -dentro / avance;
    if (avance > 0) entrada = Math.max(entrada, t); else salida = Math.min(salida, t);
  }
  if (!Number.isFinite(salida) || salida - entrada < 1e-6) return null;
  const punto = t => homografia.transformPoint(origen.x + t * direccion.x, origen.y + t * direccion.y);
  return { desde: punto(entrada), hasta: punto(salida) };
}

// null si el tramo no toca la caja; si la toca, a qué distancia pasa del centro (0 = por el
// centro, 1 = por el borde) y cuánto recorre antes de entrar en ella.
export function cruce(caja, { desde, hasta }) {
  const dx = hasta.x - desde.x, dy = hasta.y - desde.y;
  let entra = 0, sale = 1;
  for (const [p, d, min, max] of [[desde.x, dx, caja.x0, caja.x1], [desde.y, dy, caja.y0, caja.y1]]) {
    if (Math.abs(d) < 1e-9) { if (p < min || p > max) return null; continue; }
    const t1 = (min - p) / d, t2 = (max - p) / d;
    entra = Math.max(entra, Math.min(t1, t2));
    sale = Math.min(sale, Math.max(t1, t2));
  }
  if (entra > sale) return null;
  // Se mide con la caja llevada a un cuadrado de lado 2: así es justo entre grandes y pequeñas.
  const c = centro(caja), mx = (caja.x1 - caja.x0) / 2, my = (caja.y1 - caja.y0) / 2;
  const ox = (desde.x - c.x) / mx, oy = (desde.y - c.y) / my, vx = dx / mx, vy = dy / my;
  const largo = vx * vx + vy * vy;
  const t = largo ? Math.max(0, Math.min(1, -(ox * vx + oy * vy) / largo)) : 0;
  return { distancia: Math.hypot(ox + t * vx, oy + t * vy), entra };
}

export function elegirCaja(candidatas, tramo) {
  const cruzadas = [];
  for (const caja of candidatas) {
    const c = cruce(caja, tramo);
    if (c) cruzadas.push({ caja, ...c });
  }
  if (!cruzadas.length) return null;
  const mejor = Math.min(...cruzadas.map(c => c.distancia));
  return cruzadas.filter(c => c.distancia <= mejor + EMPATE)
    .reduce((a, b) => (b.entra < a.entra ? b : a)).caja;
}

// El servidor toma la caja más pequeña que contiene el punto. Si en el centro de la elegida
// hay otra menor, se busca el punto más céntrico que le corresponda solo a ella.
export function puntoEnCaja(caja, todas) {
  const menores = todas.filter(b => area(b) < area(caja) - 1e-6);
  const c = centro(caja);
  const libre = p => !menores.some(b => contiene(b, p));
  if (libre(c)) return c;
  let mejor = null;
  for (let i = 1; i < 10; i++) for (let j = 1; j < 10; j++) {
    const u = i / 10, v = j / 10;
    const p = { x: caja.x0 + u * (caja.x1 - caja.x0), y: caja.y0 + v * (caja.y1 - caja.y0) };
    const d = Math.hypot(u - 0.5, v - 0.5);
    if ((!mejor || d < mejor.d) && libre(p)) mejor = { p, d };
  }
  return mejor ? mejor.p : c;
}

// Mantiene la caja elegida aunque el brazo tiemble o falle algún fotograma.
export class SelectorDeCaja {
  constructor() { this.reset(); }
  reset() { this.actual = null; this.aspirante = null; this.desde = 0; }
  actualizar(candidatas, tramo, ahora) {
    // La descripción ha cambiado y la caja ya no existe.
    if (this.actual && !candidatas.some(b => clave(b) === clave(this.actual))) this.reset();
    const nueva = tramo ? elegirCaja(candidatas, tramo) : null;
    if (!this.actual) { this.actual = nueva; this.aspirante = null; return this.actual; }
    if (nueva && clave(nueva) === clave(this.actual)) { this.aspirante = null; return this.actual; }
    const id = nueva ? clave(nueva) : 'ninguna';
    if (this.aspirante !== id) { this.aspirante = id; this.desde = ahora; }
    if (ahora - this.desde >= (nueva ? CAMBIO_MS : PERDIDA_MS)) { this.actual = nueva; this.aspirante = null; }
    return this.actual;
  }
}

// Punto de la diapositiva (0-1) → píxel de la cámara, para dibujarlo sobre el vídeo.
export function aCamara({ H: h, sx, sy }, { x: u, y: v }) {
  const a = h[0] - u * h[6], b = h[1] - u * h[7], c = u - h[2];
  const d = h[3] - v * h[6], e = h[4] - v * h[7], f = v - h[5];
  const det = a * e - b * d;
  if (Math.abs(det) < 1e-12) return null;
  return { x: (c * e - b * f) / det * sx, y: (a * f - c * d) / det * sy };
}
