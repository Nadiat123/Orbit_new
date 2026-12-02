// Inverse-distance-weighted (IDW) interpolation with a limited influence radius.
//
//   value(c) = Σ wᵢ·vᵢ / Σ wᵢ,   wᵢ = 1 / dᵢ^p   for every sample with dᵢ ≤ R
//
// * Distances are in image pixels so x and y are treated equally (an unequal
//   aspect ratio would otherwise stretch the influence of each sample).
// * Only samples within R contribute. Cells with no sample within R are left
//   empty (alpha 0) — we don't paint coverage we never measured.
// * Confidence alpha fades from 1 (nearest sample closer than fadeStart·R) to
//   0 (nearest sample at R), so the map visibly thins out away from data.
// * Values are interpolated in dBm, which is the common convention in site
//   survey tools; this is a visual estimate, not an RF propagation model.

export const MIN_SAMPLES_FOR_INTERPOLATION = 3;

/**
 * @param {{x:number,y:number,v:number}[]} samples  positions in image pixels
 * @param {number} px  query x (image pixels)
 * @param {number} py  query y (image pixels)
 * @param {{power?:number, radius:number, fadeStart?:number}} opts
 * @returns {{value:number|null, alpha:number, nearest:number}}
 */
export function idwAt(samples, px, py, { power = 2, radius, fadeStart = 0.45 }) {
  let num = 0;
  let den = 0;
  let nearest = Infinity;
  for (const s of samples) {
    const d = Math.hypot(s.x - px, s.y - py);
    if (d < nearest) nearest = d;
    if (d > radius) continue;
    if (d < 1e-6) return { value: s.v, alpha: 1, nearest: 0 };
    const w = 1 / Math.pow(d, power);
    num += w * s.v;
    den += w;
  }
  if (den === 0) return { value: null, alpha: 0, nearest };
  return { value: num / den, alpha: confidence(nearest, radius, fadeStart), nearest };
}

export function confidence(nearest, radius, fadeStart = 0.45) {
  const start = radius * fadeStart;
  if (nearest <= start) return 1;
  if (nearest >= radius) return 0;
  return 1 - (nearest - start) / (radius - start);
}

/**
 * Interpolate on a regular grid covering the image.
 * @returns {{cols:number, rows:number, values:Float32Array, alpha:Float32Array}}
 */
export function interpolateGrid(samples, { width, height, cols, power = 2, radius, fadeStart = 0.45 }) {
  const rows = Math.max(1, Math.round((cols * height) / width));
  const values = new Float32Array(cols * rows);
  const alpha = new Float32Array(cols * rows);
  const cw = width / cols;
  const ch = height / rows;
  for (let r = 0; r < rows; r++) {
    const py = (r + 0.5) * ch;
    for (let c = 0; c < cols; c++) {
      const px = (c + 0.5) * cw;
      const { value, alpha: a } = idwAt(samples, px, py, { power, radius, fadeStart });
      const i = r * cols + c;
      values[i] = value ?? NaN;
      alpha[i] = a;
    }
  }
  return { cols, rows, values, alpha };
}
