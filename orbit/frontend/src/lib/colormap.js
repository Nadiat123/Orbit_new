// RSSI colour scale. t = 0 is the weak end (legend minimum, e.g. −90 dBm),
// t = 1 the strong end (legend maximum, e.g. −30 dBm). Stronger (less negative)
// dBm always maps toward the green end.

export const STOPS = [
  { t: 0.0, rgb: [176, 38, 56] }, // weak
  { t: 0.25, rgb: [226, 104, 52] },
  { t: 0.5, rgb: [238, 190, 64] },
  { t: 0.75, rgb: [122, 190, 92] },
  { t: 1.0, rgb: [24, 136, 104] }, // strong
];

export const DEFAULT_RANGE = { min: -90, max: -30 };

export function rssiToT(v, min, max) {
  if (max <= min) return 0.5;
  return Math.min(1, Math.max(0, (v - min) / (max - min)));
}

export function rampColor(t) {
  for (let i = 1; i < STOPS.length; i++) {
    const a = STOPS[i - 1];
    const b = STOPS[i];
    if (t <= b.t) {
      const k = (t - a.t) / (b.t - a.t);
      return a.rgb.map((c, j) => Math.round(c + (b.rgb[j] - c) * k));
    }
  }
  return STOPS[STOPS.length - 1].rgb;
}

export function metricColor(v, range = DEFAULT_RANGE) {
  return rampColor(rssiToT(v, range.min, range.max));
}

export const rssiColor = metricColor;

export const rgbCss = ([r, g, b], a = 1) => (a === 1 ? `rgb(${r} ${g} ${b})` : `rgb(${r} ${g} ${b} / ${a})`);

export function cssGradient(direction = "to right") {
  return `linear-gradient(${direction}, ${STOPS.map((s) => `${rgbCss(s.rgb)} ${s.t * 100}%`).join(", ")})`;
}

/** Plain-language signal quality, used in legends and tooltips. */
export function qualityLabel(dbm) {
  if (dbm >= -50) return "Excellent";
  if (dbm >= -60) return "Good";
  if (dbm >= -70) return "Fair";
  if (dbm >= -80) return "Weak";
  return "Very weak";
}
