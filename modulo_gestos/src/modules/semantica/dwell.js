export class DwellConfirmer {
  constructor(dwellFrames = 60) {
    this.dwellFrames = dwellFrames;
    this._count      = 0;
    this._confirmed  = false;
  }
  update(isGesture) {
    if (isGesture) {
      const limit     = Math.max(1, this.dwellFrames);
      this._count     = Math.min(this._count + 1, limit);
      if (this.dwellFrames === 0 || this._count >= this.dwellFrames) {
        this._confirmed = true;
      }
    } else {
      this._count     = 0;
      this._confirmed = false;
    }
    const progress = this.dwellFrames > 0
      ? this._count / this.dwellFrames
      : (isGesture ? 1 : 0);
    return { isConfirmed: this._confirmed, progress, count: this._count };
  }
  setDwellFrames(n) {
    this.dwellFrames = Math.max(0, Math.round(n));
    if (this._count > 0 && (this.dwellFrames === 0 || this._count >= this.dwellFrames)) {
      this._confirmed = true;
    } else if (this.dwellFrames > 0 && this._count < this.dwellFrames) {
      this._confirmed = false;
    }
  }
  reset() {
    this._count     = 0;
    this._confirmed = false;
  }
}
