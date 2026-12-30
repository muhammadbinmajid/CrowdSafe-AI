import { CELL_COLORS } from './grid.js';

const MIN_CELL_PX = 6;
const MAX_CELL_PX = 28;

const MAJOR_EVERY = 5;

const AGENT_FILL = '#1a2530';
const AGENT_RING = 'rgba(255,255,255,0.85)';

const LINE_MINOR = '#e8ecee';
const LINE_MAJOR = '#c9d2d8';
const PREVIEW_OUTLINE = '#14202b';

export class GridCanvas {
  constructor(canvas) {
    this.canvas = canvas;
    this.context = canvas.getContext('2d');
    this.cellSize = 16;
    this.originX = 0;
    this.originY = 0;
  }

  fit(grid) {
    const box = this.canvas.parentElement.getBoundingClientRect();
    const available = {
      width: Math.max(box.width - 32, 120),
      height: Math.max(box.height - 32, 120),
    };

    const size = Math.floor(
      Math.min(available.width / grid.width, available.height / grid.height),
    );
    this.cellSize = Math.max(MIN_CELL_PX, Math.min(MAX_CELL_PX, size));

    const drawnWidth = this.cellSize * grid.width;
    const drawnHeight = this.cellSize * grid.height;
    this.originX = Math.floor((available.width - drawnWidth) / 2) + 16;
    this.originY = Math.floor((available.height - drawnHeight) / 2) + 16;

    const ratio = window.devicePixelRatio || 1;
    this.canvas.width = Math.floor(box.width * ratio);
    this.canvas.height = Math.floor(box.height * ratio);
    this.canvas.style.width = `${box.width}px`;
    this.canvas.style.height = `${box.height}px`;
    this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
  }

  cellAt(event, grid) {
    const box = this.canvas.getBoundingClientRect();
    const x = Math.floor((event.clientX - box.left - this.originX) / this.cellSize);
    const y = Math.floor((event.clientY - box.top - this.originY) / this.cellSize);
    return grid.contains(x, y) ? { x, y } : null;
  }

  render(grid, overlay = {}) {
    const ctx = this.context;
    const size = this.cellSize;
    ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    ctx.save();
    ctx.translate(this.originX, this.originY);

    for (let y = 0; y < grid.height; y += 1) {
      for (let x = 0; x < grid.width; x += 1) {
        ctx.fillStyle = CELL_COLORS[grid.get(x, y)] || CELL_COLORS['0'];
        ctx.fillRect(x * size, y * size, size, size);
      }
    }

    if (overlay.heat) {
      for (let i = 0; i < overlay.heat.length; i += 1) {
        const colour = overlay.heat[i];
        if (!colour) continue;
        ctx.fillStyle = colour;
        ctx.fillRect((i % grid.width) * size, Math.floor(i / grid.width) * size, size, size);
      }
    }

    this.#drawRules(grid);

    const preview = overlay.preview || [];
    if (preview.length) {
      ctx.globalAlpha = 0.55;
      ctx.fillStyle = overlay.previewColor || PREVIEW_OUTLINE;
      for (const [x, y] of preview) {
        if (grid.contains(x, y)) ctx.fillRect(x * size, y * size, size, size);
      }
      ctx.globalAlpha = 1;
    }

    if (overlay.agents && overlay.agents.length) {
      this.#drawAgents(overlay.agents);
    }

    if (overlay.highlight && overlay.highlight.size) {
      ctx.save();
      ctx.strokeStyle = PREVIEW_OUTLINE;
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 3]);
      for (const index of overlay.highlight) {
        const x = index % grid.width;
        const y = Math.floor(index / grid.width);
        ctx.strokeRect(x * size + 1, y * size + 1, size - 2, size - 2);
      }
      ctx.restore();
    }

    if (overlay.hover && grid.contains(overlay.hover.x, overlay.hover.y)) {
      ctx.strokeStyle = PREVIEW_OUTLINE;
      ctx.lineWidth = 2;
      ctx.strokeRect(
        overlay.hover.x * size + 1,
        overlay.hover.y * size + 1,
        size - 2,
        size - 2,
      );
    }

    ctx.strokeStyle = LINE_MAJOR;
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, grid.width * size - 1, grid.height * size - 1);

    ctx.restore();
  }

  #drawAgents(positions) {
    const ctx = this.context;
    const size = this.cellSize;

    if (size < 10) {
      const counts = new Map();
      for (let i = 0; i < positions.length; i += 2) {
        const key = `${positions[i]},${positions[i + 1]}`;
        counts.set(key, (counts.get(key) || 0) + 1);
      }
      ctx.fillStyle = AGENT_FILL;
      for (const [key, count] of counts) {
        const [x, y] = key.split(',').map(Number);
        ctx.globalAlpha = Math.min(1, 0.35 + count * 0.25);
        ctx.fillRect(x * size, y * size, size, size);
      }
      ctx.globalAlpha = 1;
      return;
    }

    const seen = new Map();
    const radius = Math.max(2, size * 0.22);
    const spread = size * 0.2;

    ctx.lineWidth = 1;
    ctx.strokeStyle = AGENT_RING;
    ctx.fillStyle = AGENT_FILL;

    for (let i = 0; i < positions.length; i += 2) {
      const x = positions[i];
      const y = positions[i + 1];
      const key = y * 4096 + x;
      const index = seen.get(key) || 0;
      seen.set(key, index + 1);

      const angle = (index * 2 * Math.PI) / 3 - Math.PI / 2;
      const cx = x * size + size / 2 + (index ? Math.cos(angle) * spread : 0);
      const cy = y * size + size / 2 + (index ? Math.sin(angle) * spread : 0);

      ctx.beginPath();
      ctx.arc(cx, cy, radius, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  }

  #drawRules(grid) {
    const ctx = this.context;
    const size = this.cellSize;
    const showMinor = size >= 10;

    ctx.lineWidth = 1;
    for (let x = 0; x <= grid.width; x += 1) {
      const major = x % MAJOR_EVERY === 0;
      if (!major && !showMinor) continue;
      ctx.strokeStyle = major ? LINE_MAJOR : LINE_MINOR;
      ctx.beginPath();
      ctx.moveTo(x * size + 0.5, 0);
      ctx.lineTo(x * size + 0.5, grid.height * size);
      ctx.stroke();
    }
    for (let y = 0; y <= grid.height; y += 1) {
      const major = y % MAJOR_EVERY === 0;
      if (!major && !showMinor) continue;
      ctx.strokeStyle = major ? LINE_MAJOR : LINE_MINOR;
      ctx.beginPath();
      ctx.moveTo(0, y * size + 0.5);
      ctx.lineTo(grid.width * size, y * size + 0.5);
      ctx.stroke();
    }
  }
}
