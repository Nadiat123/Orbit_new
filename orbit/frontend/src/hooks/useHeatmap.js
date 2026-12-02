import { useMemo } from "react";
import { buildSamples, matchesApView } from "../lib/aggregate.js";
import { MIN_SAMPLES_FOR_INTERPOLATION, interpolateGrid } from "../lib/idw.js";

export const HEATMAP_METRICS = {
  rssi: { label: "RSSI (signal)", unit: "dBm", field: "rssi_dbm", digits: 0, range: { min: -90, max: -30 }, limits: [-120, 0] },
  snr: { label: "Estimated SNR", unit: "dB", field: "snr_db", digits: 1, range: { min: 0, max: 50 }, limits: [-20, 100] },
  download: { label: "Download", unit: "Mbps", field: "download_mbps", digits: 2, range: { min: 0, max: 10 }, limits: [0, 10_000], activeOnly: true },
  upload: { label: "Upload", unit: "Mbps", field: "upload_mbps", digits: 2, range: { min: 0, max: 10 }, limits: [0, 10_000], activeOnly: true },
};

export const HEATMAP_DEFAULTS = {
  enabled: true,
  range: HEATMAP_METRICS.rssi.range,
  metricRanges: {},
  passiveApView: "strongest",
  opacity: 0.62,
  radiusM: 8, // used when the map is calibrated
  radiusPct: 20, // % of the floor-plan diagonal when uncalibrated
  power: 2,
  aggregation: "latest",
  sourceFilter: "auto", // auto | device | demo | all
};

export function resolveSources(filter, available) {
  if (filter === "all") return ["demo", "device", "manual"];
  if (filter === "device") return ["device", "manual"];
  if (filter === "demo") return ["demo"];
  // auto: prefer real data; fall back to demo only when no real data exists
  return available.some((s) => s !== "demo") ? ["device", "manual"] : ["demo"];
}

/** Everything the map needs to draw the heatmap, plus an honest status. */
export function useHeatmap({ session, points, measurements, settings, metricKey = "rssi" }) {
  const active = session?.survey_mode === "active";
  const activeSsid = active ? session.survey_ssid : null;
  const strongest = active || (session?.survey_mode === "passive" &&
    (settings.passiveApView !== "single" || !session.target_bssid));
  const bssid = strongest ? null : session?.target_bssid || null;
  const metric = HEATMAP_METRICS[metricKey];
  const range = metricKey === "rssi" ? settings.range : settings.metricRanges?.[metricKey] ?? metric.range;
  const fp = session?.floorplan;
  const metersPerPixel = session?.calibration?.meters_per_pixel;

  return useMemo(() => {
    const apView = { bssid, strongest, activeSsid };
    const available = [...new Set(measurements.filter((m) => matchesApView(m, apView)).map((m) => m.source))];
    const sources = resolveSources(settings.sourceFilter, available);
    const samples = buildSamples(points, measurements, {
      ...apView, sources, aggregation: settings.aggregation, field: metric.field,
    });
    const valueByPoint = new Map(samples.map((s) => [s.pointId, s.v]));

    const diag = fp ? Math.hypot(fp.width_px, fp.height_px) : 1;
    const radiusPx = metersPerPixel ? settings.radiusM / metersPerPixel : (settings.radiusPct / 100) * diag;

    let status;
    let grid = null;
    if (!fp) status = { kind: "none", text: "Import a floor plan to start." };
    else if (!strongest && !bssid) status = { kind: "none", text: "Choose an access point to map its readings." };
    else if (samples.length === 0) status = { kind: "none", text: `No ${metric.label.toLowerCase()} readings available for the current selection.` };
    else if (samples.length < MIN_SAMPLES_FOR_INTERPOLATION)
      status = {
        kind: "insufficient",
        text: `${samples.length} of ${MIN_SAMPLES_FOR_INTERPOLATION} points measured. Markers show their values; coverage is drawn once ${MIN_SAMPLES_FOR_INTERPOLATION} points have readings.`,
      };
    else {
      const px = samples.map((s) => ({ x: s.x * fp.width_px, y: s.y * fp.height_px, v: s.v }));
      const cols = Math.min(240, Math.max(60, Math.round(fp.width_px / 6)));
      grid = settings.enabled
        ? interpolateGrid(px, { width: fp.width_px, height: fp.height_px, cols, power: settings.power, radius: radiusPx })
        : null;
      status = { kind: "ok", text: `Interpolated from ${samples.length} points.` };
    }
    return { samples, valueByPoint, grid, status, sources, available, radiusPx, metric, metricKey, range, active, apView };
  }, [bssid, activeSsid, active, strongest, fp, points, measurements, settings, metersPerPixel, metric, metricKey, range]);
}
