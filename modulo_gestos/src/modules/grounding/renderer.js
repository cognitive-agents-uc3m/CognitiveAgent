export class GroundingRenderer {
  constructor() {
    this._trail = [];
    this._maxTrail = 40;
  }
  drawRayToBoard(ctx, origin, hitPx, canvasWidth, canvasHeight) {
    if (!origin || !hitPx) return;
    const ox = origin.x * canvasWidth;
    const oy = origin.y * canvasHeight;
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 215, 0, 0.80)';
    ctx.lineWidth   = 2;
    ctx.setLineDash([8, 5]);
    ctx.beginPath();
    ctx.moveTo(ox, oy);
    ctx.lineTo(hitPx.x, hitPx.y);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(hitPx.x, hitPx.y, 10, 0, Math.PI * 2);
    ctx.fillStyle   = 'rgba(255, 215, 0, 0.85)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.9)';
    ctx.lineWidth   = 2;
    ctx.stroke();
    ctx.strokeStyle = '#1a1a2e';
    ctx.lineWidth   = 1.5;
    const s = 5;
    ctx.beginPath();
    ctx.moveTo(hitPx.x - s, hitPx.y); ctx.lineTo(hitPx.x + s, hitPx.y);
    ctx.moveTo(hitPx.x, hitPx.y - s); ctx.lineTo(hitPx.x, hitPx.y + s);
    ctx.stroke();
    ctx.restore();
  }
  drawBoardImpact(ctx, result, coordSystem, boardWidth, boardHeight) {
    if (result) {
      const pt = { x: result.smoothed.x, y: result.smoothed.y };
      this._trail.push(pt);
      if (this._trail.length > this._maxTrail) this._trail.shift();
    }
    ctx.save();
    ctx.fillStyle = '#0d0d1a';
    ctx.fillRect(0, 0, boardWidth, boardHeight);
    if (result) {
      coordSystem.highlightRegion(ctx,
        result.region.col, result.region.row,
        boardWidth, boardHeight,
        'rgba(255, 215, 0, 0.15)');
    }
    coordSystem.drawGrid(ctx, boardWidth, boardHeight, {
      strokeStyle: 'rgba(255,255,255,0.18)',
      lineWidth:   1,
      showLabels:  true,
      labelColor:  'rgba(255,255,255,0.25)',
    });
    if (!result) { ctx.restore(); return; }
    for (let i = 0; i < this._trail.length - 1; i++) {
      const alpha = (i / this._trail.length) * 0.5;
      const px    = this._trail[i].x * boardWidth;
      const py    = this._trail[i].y * boardHeight;
      ctx.beginPath();
      ctx.arc(px, py, 3, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(255,215,0,${alpha})`;
      ctx.fill();
    }
    const rx = result.xn       * boardWidth;
    const ry = result.yn       * boardHeight;
    ctx.beginPath();
    ctx.arc(rx, ry, 5, 0, Math.PI * 2);
    ctx.fillStyle   = 'rgba(255,215,0,0.45)';
    ctx.fill();
    const sx = result.smoothed.x * boardWidth;
    const sy = result.smoothed.y * boardHeight;
    ctx.beginPath();
    ctx.arc(sx, sy, 11, 0, Math.PI * 2);
    ctx.fillStyle   = 'rgba(255, 215, 0, 0.90)';
    ctx.fill();
    ctx.strokeStyle = '#fff';
    ctx.lineWidth   = 2;
    ctx.stroke();
    ctx.strokeStyle = '#1a1a2e';
    ctx.lineWidth   = 2;
    const cs = 6;
    ctx.beginPath();
    ctx.moveTo(sx - cs, sy); ctx.lineTo(sx + cs, sy);
    ctx.moveTo(sx, sy - cs); ctx.lineTo(sx, sy + cs);
    ctx.stroke();
    ctx.restore();
  }
  drawStatusPanel(ctx, result, metrics, boardWidth) {
    const jColor = metrics.level === 'stable'   ? '#4DFF88'
                 : metrics.level === 'moderate' ? '#FFD700'
                 : '#FF4D4D';
    const lines = result ? [
      [`Región:`,  result.region.label,                   '#FFD700'],
      [`Coord:`,   `(${result.xn.toFixed(3)}, ${result.yn.toFixed(3)})`, '#c0c0d0'],
      [`Impacto:`, `${Math.round(result.t)} px del hombro`, '#888'],
      [`Jitter:`,  `${(metrics.jitter * 1000).toFixed(1)}`,  jColor],
    ] : [
      [`Estado:`,  'Sin impacto',  '#555'],
    ];
    const padX = 10, padY = 8, lineH = 19;
    const panelH = lines.length * lineH + padY * 2;
    ctx.save();
    ctx.fillStyle = 'rgba(0,0,0,0.55)';
    ctx.fillRect(0, 0, boardWidth, panelH);
    ctx.font = '12px monospace';
    lines.forEach(([label, value, color], i) => {
      const y = padY + i * lineH + 12;
      ctx.fillStyle = '#5060a0';
      ctx.fillText(label, padX, y);
      ctx.fillStyle = color;
      ctx.fillText(value, padX + 72, y);
    });
    ctx.restore();
  }
  clearTrail() {
    this._trail = [];
  }
}
