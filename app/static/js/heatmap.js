const RAMP = [
  [0.00, 255, 245, 200],
  [0.35, 253, 208, 122],
  [0.60, 244, 146, 62],
  [0.80, 214, 78, 42],
  [1.00, 150, 25, 35],
];

export const MODES = {
  peak: {
    label: 'Worst crowding',
    legend: 'people per m² at the tightest moment',
    array: 'peak_density',
    unit: 'people/m²',
    floor: (density) => density.threshold / 2,
    marker: (density) => density.threshold,
    scale: (density) => density.capacity,
    format: (value) => value.toFixed(2),
  },
  duration: {
    label: 'Time spent crowded',
    legend: 'ticks above the crowding threshold',
    array: 'ticks_above_threshold',
    unit: 'ticks',
    floor: () => 1,
    scale: (density) => Math.max(1, ...density.ticks_above_threshold),
    format: (value) => String(Math.round(value)),
  },
  traffic: {
    label: 'Busiest routes',
    legend: 'person-ticks spent in each cell',
    array: 'visits',
    unit: 'person-ticks',
    floor: (density) => Math.max(1, ...density.visits) / 20,
    scale: (density) => Math.max(1, ...density.visits),
    format: (value) => String(Math.round(value)),
  },
};

function rampColour(fraction, alpha) {
  const t = Math.max(0, Math.min(1, fraction));
  let low = RAMP[0];
  let high = RAMP[RAMP.length - 1];
  for (let i = 0; i < RAMP.length - 1; i += 1) {
    if (t >= RAMP[i][0] && t <= RAMP[i + 1][0]) {
      low = RAMP[i];
      high = RAMP[i + 1];
      break;
    }
  }
  const span = high[0] - low[0] || 1;
  const k = (t - low[0]) / span;
  const channel = (i) => Math.round(low[i] + (high[i] - low[i]) * k);
  return `rgba(${channel(1)},${channel(2)},${channel(3)},${alpha})`;
}

export function heatColours(density, mode) {
  const spec = MODES[mode];
  if (!spec || !density) return null;

  const values = density[spec.array];
  const max = spec.scale(density);
  const floor = spec.floor(density);
  const span = Math.max(max - floor, 1e-6);
  const colours = new Array(values.length).fill(null);

  for (let i = 0; i < values.length; i += 1) {
    const value = values[i];
    if (!value || value < floor) continue;
    const fraction = (value - floor) / span;
    colours[i] = rampColour(fraction, 0.3 + 0.6 * Math.min(1, fraction));
  }
  return colours;
}

export function legendStops(density, mode, count = 5) {
  const spec = MODES[mode];
  const max = spec.scale(density);
  const floor = spec.floor(density);
  const marker = spec.marker ? spec.marker(density) : null;

  return Array.from({ length: count }, (_, i) => {
    const fraction = i / (count - 1);
    const value = floor + fraction * (max - floor);
    const next = floor + ((i + 1) / (count - 1)) * (max - floor);
    return {
      colour: rampColour(fraction, 0.3 + 0.6 * fraction),
      label: spec.format(value),
      isThreshold: marker !== null && value <= marker && marker < next,
    };
  });
}

export function legendFloorNote(density, mode) {
  const spec = MODES[mode];
  return `below ${spec.format(spec.floor(density))} ${spec.unit} not shown`;
}
