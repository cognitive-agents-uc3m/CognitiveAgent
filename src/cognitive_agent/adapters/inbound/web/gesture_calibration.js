// Calibración cámara → diapositiva para el detector de apuntado.
//
// PlanarHomography ofrece la misma interfaz que HomographyModule del módulo de
// gestos (compute, transformPoint, isReady, rectWidth, rectHeight, dispose),
// de modo que BoardGrounding la usa sin cambios, pero sin depender de OpenCV.js.

export const CORNER_LABELS = [
  'superior izquierda',
  'superior derecha',
  'inferior derecha',
  'inferior izquierda',
];

// Resuelve A·x = b por eliminación gaussiana con pivoteo parcial.
function solve(matrix, vector) {
  const n = vector.length;
  const a = matrix.map((row, i) => [...row, vector[i]]);
  for (let col = 0; col < n; col++) {
    let pivot = col;
    for (let row = col + 1; row < n; row++) {
      if (Math.abs(a[row][col]) > Math.abs(a[pivot][col])) pivot = row;
    }
    if (Math.abs(a[pivot][col]) < 1e-12) throw new Error('Las esquinas no definen una homografía.');
    [a[col], a[pivot]] = [a[pivot], a[col]];
    for (let row = 0; row < n; row++) {
      if (row === col) continue;
      const factor = a[row][col] / a[col][col];
      for (let k = col; k <= n; k++) a[row][k] -= factor * a[col][k];
    }
  }
  return a.map((row, i) => row[n] / row[i]);
}

export class PlanarHomography {
  constructor() {
    this.H = null;
    this.rectWidth = 0;
    this.rectHeight = 0;
  }

  // srcCorners en orden ↖ ↗ ↘ ↙ (píxeles de cámara) → rectángulo [0,W]×[0,H].
  compute(srcCorners, dstWidth, dstHeight) {
    if (!srcCorners || srcCorners.length !== 4) {
      throw new Error('Se requieren exactamente 4 esquinas');
    }
    const dst = [[0, 0], [dstWidth, 0], [dstWidth, dstHeight], [0, dstHeight]];
    const rows = [];
    const values = [];
    srcCorners.forEach(({ x, y }, i) => {
      const [u, v] = dst[i];
      rows.push([x, y, 1, 0, 0, 0, -x * u, -y * u]);
      values.push(u);
      rows.push([0, 0, 0, x, y, 1, -x * v, -y * v]);
      values.push(v);
    });
    this.H = [...solve(rows, values), 1];
    this.rectWidth = dstWidth;
    this.rectHeight = dstHeight;
  }

  transformPoint(x, y) {
    if (!this.H) throw new Error('Homografía no calculada');
    const h = this.H;
    const w = h[6] * x + h[7] * y + h[8];
    return { x: (h[0] * x + h[1] * y + h[2]) / w, y: (h[3] * x + h[4] * y + h[5]) / w };
  }

  get isReady() {
    return this.H !== null;
  }

  dispose() {
    this.H = null;
  }
}

// Comprueba que las esquinas forman un cuadrilátero convexo en sentido horario
// (en coordenadas de pantalla, con y hacia abajo) y con un área mínima.
export function validateCorners(corners, minArea = 400) {
  if (!corners || corners.length !== 4) return 'Faltan esquinas.';
  let area = 0;
  for (let i = 0; i < 4; i++) {
    const a = corners[i];
    const b = corners[(i + 1) % 4];
    const c = corners[(i + 2) % 4];
    const cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x);
    if (cross <= 0) {
      return 'Las esquinas no siguen el orden indicado o no forman un cuadrilátero convexo.';
    }
    area += a.x * b.y - b.x * a.y;
  }
  if (Math.abs(area) / 2 < minArea) return 'La zona marcada es demasiado pequeña.';
  return null;
}

// Convierte un clic sobre un canvas mostrado con object-fit: contain a píxeles
// del propio canvas. Devuelve null si el clic cae en las bandas vacías.
export function eventToCanvasPoint(event, canvas) {
  const rect = canvas.getBoundingClientRect();
  const scale = Math.min(rect.width / canvas.width, rect.height / canvas.height);
  if (!scale) return null;
  const offsetX = (rect.width - canvas.width * scale) / 2;
  const offsetY = (rect.height - canvas.height * scale) / 2;
  const x = (event.clientX - rect.left - offsetX) / scale;
  const y = (event.clientY - rect.top - offsetY) / scale;
  if (x < 0 || y < 0 || x > canvas.width || y > canvas.height) return null;
  return { x, y };
}
