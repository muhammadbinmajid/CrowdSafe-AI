const SECONDS_PER_TICK = 0.7;

export class Player {
  constructor(trace, onFrame) {
    this.trace = trace;
    this.onFrame = onFrame;
    this.tick = 0;
    this.rate = 4;
    this.playing = false;
    this._accumulator = 0;
    this._lastFrame = 0;
    this._frameHandle = null;
  }

  get lastTick() {
    return Math.max(0, this.trace.length - 1);
  }

  get atEnd() {
    return this.tick >= this.lastTick;
  }

  get seconds() {
    return this.tick * SECONDS_PER_TICK;
  }

  get remaining() {
    return (this.trace[this.tick] || []).length / 2;
  }

  frame() {
    return this.trace[this.tick] || [];
  }

  play() {
    if (this.playing || !this.trace.length) return;
    if (this.atEnd) this.tick = 0;
    this.playing = true;
    this._accumulator = 0;
    this._lastFrame = performance.now();
    this._frameHandle = requestAnimationFrame(this.#advance);
  }

  pause() {
    this.playing = false;
    if (this._frameHandle) cancelAnimationFrame(this._frameHandle);
    this._frameHandle = null;
  }

  toggle() {
    this.playing ? this.pause() : this.play();
  }

  seek(tick) {
    const clamped = Math.max(0, Math.min(this.lastTick, Math.round(tick)));
    if (clamped === this.tick) return;
    this.tick = clamped;
    this.onFrame(this.tick);
  }

  step(delta) {
    this.pause();
    this.seek(this.tick + delta);
  }

  setRate(rate) {
    this.rate = rate;
    this._accumulator = 0;
  }

  destroy() {
    this.pause();
  }

  #advance = (now) => {
    if (!this.playing) return;

    const elapsed = (now - this._lastFrame) / 1000;
    this._lastFrame = now;

    this._accumulator += Math.min(elapsed, 0.25);

    const secondsPerFrame = SECONDS_PER_TICK / this.rate;
    let moved = false;
    while (this._accumulator >= secondsPerFrame) {
      this._accumulator -= secondsPerFrame;
      if (this.atEnd) {
        this.pause();
        this.onFrame(this.tick);
        return;
      }
      this.tick += 1;
      moved = true;
    }

    if (moved) this.onFrame(this.tick);
    this._frameHandle = requestAnimationFrame(this.#advance);
  };
}
