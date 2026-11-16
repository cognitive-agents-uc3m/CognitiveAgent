export class PlanarHomography {
  constructor() { this.dispose(); }
  compute(corners, width = 1, height = 1) {
    this.dispose();
    if (corners.length !== 4 || !corners.every(p => Number.isFinite(p.x) && Number.isFinite(p.y))
        || !(width > 0 && height > 0)) throw new Error('Cuatro esquinas válidas requeridas.');
    const crosses = corners.map((a, i) => {
      const b = corners[(i + 1) % 4], c = corners[(i + 2) % 4];
      return (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x);
    });
    if (crosses.some(c => c <= 1e-8)) {
      throw new Error('Selecciona las esquinas en orden: superior izquierda, superior derecha, inferior derecha e inferior izquierda.');
    }
    const sx = Math.max(...corners.map(p => Math.abs(p.x))), sy = Math.max(...corners.map(p => Math.abs(p.y)));
    const rows = [];
    const target = [[0, 0], [1, 0], [1, 1], [0, 1]];
    corners.forEach((p, i) => {
      const x = p.x / sx, y = p.y / sy, [u, v] = target[i];
      rows.push([x,y,1,0,0,0,-u*x,-u*y,u], [0,0,0,x,y,1,-v*x,-v*y,v]);
    });
    for (let col = 0; col < 8; col++) {
      let pivot = col;
      for (let row = col + 1; row < 8; row++) if (Math.abs(rows[row][col]) > Math.abs(rows[pivot][col])) pivot = row;
      if (Math.abs(rows[pivot][col]) < 1e-10) throw new Error('Calibración degenerada. Repite las cuatro esquinas.');
      [rows[col], rows[pivot]] = [rows[pivot], rows[col]];
      const divisor = rows[col][col];
      for (let j = col; j <= 8; j++) rows[col][j] /= divisor;
      for (let row = 0; row < 8; row++) {
        if (row === col) continue;
        const factor = rows[row][col];
        for (let j = col; j <= 8; j++) rows[row][j] -= factor * rows[col][j];
      }
    }
    this.H = rows.map(row => row[8]);
    this.sx = sx; this.sy = sy;
    this.rectWidth = width; this.rectHeight = height;
  }
  transformPoint(x, y) {
    if (!this.H) throw new Error('Pizarra sin calibrar.');
    x /= this.sx; y /= this.sy;
    const h = this.H, denominator = h[6]*x + h[7]*y + 1;
    if (Math.abs(denominator) < 1e-10) throw new Error('Punto fuera del plano calibrado.');
    return { x: (h[0]*x+h[1]*y+h[2])/denominator*this.rectWidth,
             y: (h[3]*x+h[4]*y+h[5])/denominator*this.rectHeight };
  }
  get isReady() { return this.H !== null; }
  dispose() { this.H = null; this.rectWidth = this.rectHeight = 0; }
}
