// How a point's value for one access point is computed from its readings.
//
// A point can be measured several times. Two aggregations are offered:
//
//   latest – the most recent reading (by timestamp).
//   mean   – power-domain mean: each reading's dBm is converted to milliwatts,
//            weighted by its rssi_sample_count, averaged, and converted back.
//            Averaging in mW rather than dBm avoids a bias toward weak readings
//            (dBm is logarithmic).

export const AGGREGATIONS = {
  latest: "Latest reading",
  mean: "Power mean (sample-weighted)",
};

const toMw = (dbm) => Math.pow(10, dbm / 10);
const toDbm = (mw) => 10 * Math.log10(mw);

export function powerMean(readings) {
  let num = 0;
  let den = 0;
  for (const r of readings) {
    const w = Math.max(1, r.rssi_sample_count || 1);
    num += toMw(r.rssi_dbm) * w;
    den += w;
  }
  return den ? toDbm(num / den) : null;
}

export function latest(readings) {
  if (!readings.length) return null;
  return readings.reduce((a, b) => (new Date(b.timestamp) > new Date(a.timestamp) ? b : a));
}

export function summarize(readings) {
  if (!readings.length) return null;
  const l = latest(readings);
  return {
    count: readings.length,
    samples: readings.reduce((s, r) => s + (r.rssi_sample_count || 1), 0),
    latest: l.rssi_dbm,
    latestAt: l.timestamp,
    mean: powerMean(readings),
    min: Math.min(...readings.map((r) => r.rssi_dbm)),
    max: Math.max(...readings.map((r) => r.rssi_dbm)),
    sources: [...new Set(readings.map((r) => r.source))].sort(),
  };
}

export function aggregateValue(readings, mode) {
  if (!readings.length) return null;
  return mode === "mean" ? powerMean(readings) : latest(readings).rssi_dbm;
}

export function strongestLatest(readings) {
  let best = null;
  let bestTime = -Infinity;
  for (const reading of readings) {
    if (!Number.isFinite(reading.rssi_dbm)) continue;
    const time = Date.parse(reading.timestamp);
    if (!best || time > bestTime ||
      (reading.timestamp === best.timestamp && (reading.rssi_dbm > best.rssi_dbm ||
        (reading.rssi_dbm === best.rssi_dbm && reading.bssid < best.bssid)))) {
      best = reading;
      bestTime = time;
    }
  }
  return best;
}

export function matchesApView(reading, { bssid, strongest, activeSsid }) {
  return activeSsid ? reading.ssid === activeSsid : strongest || reading.bssid === bssid;
}

/** Build one sample per point for the active survey network or AP view. */
export function buildSamples(points, measurements, {
  bssid, activeSsid, strongest = !!activeSsid, sources, aggregation = "latest", field = "rssi_dbm",
}) {
  if (!strongest && !bssid) return [];
  const view = { bssid, activeSsid, strongest };
  const byPoint = new Map();
  for (const m of measurements) {
    if (!matchesApView(m, view)) continue;
    if (sources && !sources.includes(m.source)) continue;
    if (!Number.isFinite(m.rssi_dbm)) continue;
    if (!byPoint.has(m.point_id)) byPoint.set(m.point_id, []);
    byPoint.get(m.point_id).push(m);
  }
  const out = [];
  for (const p of points) {
    const rs = byPoint.get(p.id);
    if (!rs) continue;
    const reading = strongest ? strongestLatest(rs) : latest(rs);
    const fromAp = strongest ? rs.filter((r) => r.bssid === reading.bssid) : rs;
    const v = field === "rssi_dbm" && aggregation === "mean" ? aggregateValue(fromAp, aggregation) : reading[field];
    if (Number.isFinite(v)) out.push({ pointId: p.id, label: p.label, x: p.x, y: p.y, v, n: fromAp.length });
  }
  return out;
}
