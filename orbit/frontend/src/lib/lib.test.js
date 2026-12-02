import { describe, expect, it } from "vitest";
import { buildSamples, powerMean, summarize } from "./aggregate.js";
import { rssiColor, rssiToT, STOPS } from "./colormap.js";
import { confidence, idwAt, interpolateGrid } from "./idw.js";
import { layoutFor, normToScreen, screenToNorm, zoomAt } from "./viewport.js";

describe("viewport", () => {
  const image = { w: 1600, h: 1000 };
  it("fits without distortion and round-trips coordinates", () => {
    for (const container of [{ w: 1366, h: 768 }, { w: 800, h: 900 }, { w: 1920, h: 1080 }]) {
      const L = layoutFor(container, image, { zoom: 1.7, panX: 33, panY: -12 });
      const [sx, sy] = normToScreen(0.37, 0.81, L);
      const [nx, ny] = screenToNorm(sx, sy, L);
      expect(nx).toBeCloseTo(0.37, 10);
      expect(ny).toBeCloseTo(0.81, 10);
      // uniform scale: drawn aspect equals image aspect
      expect((L.iw * L.scale) / (L.ih * L.scale)).toBeCloseTo(1.6, 10);
    }
  });
  it("zoomAt keeps the point under the cursor fixed", () => {
    const container = { w: 1200, h: 700 };
    const view = { zoom: 1, panX: 0, panY: 0 };
    const before = screenToNorm(400, 300, layoutFor(container, image, view));
    const v2 = zoomAt(view, container, image, 2.5, 400, 300);
    const after = screenToNorm(400, 300, layoutFor(container, image, v2));
    expect(after[0]).toBeCloseTo(before[0], 10);
    expect(after[1]).toBeCloseTo(before[1], 10);
  });
});

describe("idw", () => {
  const samples = [
    { x: 0, y: 0, v: -40 },
    { x: 100, y: 0, v: -80 },
  ];
  it("returns the sample value exactly at a sample", () => {
    expect(idwAt(samples, 0, 0, { radius: 500 }).value).toBe(-40);
  });
  it("midpoint of two equal-distance samples is their mean", () => {
    expect(idwAt(samples, 50, 0, { radius: 500 }).value).toBeCloseTo(-60, 10);
  });
  it("is bounded by sample min/max", () => {
    const r = idwAt(samples, 30, 40, { radius: 500 });
    expect(r.value).toBeGreaterThanOrEqual(-80);
    expect(r.value).toBeLessThanOrEqual(-40);
    expect(r.value).toBeGreaterThan(-60); // closer to the -40 sample
  });
  it("leaves cells beyond the influence radius empty", () => {
    const r = idwAt(samples, 1000, 1000, { radius: 200 });
    expect(r.value).toBeNull();
    expect(r.alpha).toBe(0);
  });
  it("confidence fades from 1 to 0", () => {
    expect(confidence(10, 100, 0.5)).toBe(1);
    expect(confidence(75, 100, 0.5)).toBeCloseTo(0.5);
    expect(confidence(100, 100, 0.5)).toBe(0);
  });
  it("grid has correct shape and masks unmeasured area", () => {
    const g = interpolateGrid([{ x: 10, y: 10, v: -50 }], { width: 200, height: 100, cols: 20, radius: 30 });
    expect(g.rows).toBe(10);
    expect(g.alpha[0]).toBe(1);
    expect(g.alpha[g.alpha.length - 1]).toBe(0);
    expect(Number.isNaN(g.values[g.values.length - 1])).toBe(true);
  });
});

describe("colormap", () => {
  it("stronger dBm maps to the strong end", () => {
    expect(rssiToT(-30, -90, -30)).toBe(1);
    expect(rssiToT(-90, -90, -30)).toBe(0);
    expect(rssiToT(-20, -90, -30)).toBe(1); // clamped
    expect(rssiColor(-30)).toEqual(STOPS.at(-1).rgb);
    expect(rssiColor(-95)).toEqual(STOPS[0].rgb);
  });
});

describe("aggregation", () => {
  const m = (point_id, bssid, rssi_dbm, timestamp, source = "demo", rssi_sample_count = 1) => ({
    point_id, bssid, rssi_dbm, timestamp, source, rssi_sample_count,
  });
  it("power mean is computed in milliwatts", () => {
    // -30 dBm = 1 µW, -40 dBm = 0.1 µW → mean 0.55 µW = -32.6 dBm (not -35)
    expect(powerMean([m("p", "b", -30), m("p", "b", -40)])).toBeCloseTo(-32.596, 2);
  });
  it("summary reports latest by timestamp", () => {
    const s = summarize([m("p", "b", -50, "2026-10-01T10:00:00Z"), m("p", "b", -70, "2026-10-02T10:00:00Z")]);
    expect(s.latest).toBe(-70);
    expect(s.count).toBe(2);
  });
  it("buildSamples never mixes BSSIDs and respects source filter", () => {
    const points = [{ id: "p1", label: "P01", x: 0.1, y: 0.1 }, { id: "p2", label: "P02", x: 0.9, y: 0.9 }];
    const ms = [
      m("p1", "AA", -40, "2026-10-01T10:00:00Z"),
      m("p1", "BB", -90, "2026-10-01T10:00:00Z"),
      m("p2", "BB", -60, "2026-10-01T10:00:00Z"),
      m("p2", "AA", -55, "2026-10-01T10:00:00Z", "device"),
    ];
    expect(buildSamples(points, ms, { bssid: "AA", sources: ["demo"] })).toEqual([
      { pointId: "p1", label: "P01", x: 0.1, y: 0.1, v: -40, n: 1 },
    ]);
    expect(buildSamples(points, ms, { bssid: null })).toEqual([]);
  });

  it("keeps the strongest AP at a point when other locations add weaker-coverage APs", () => {
    const points = [{ id: "p1" }, { id: "p2" }];
    const reading = (point, ap, rssi, time) => ({
      ...m(point, ap, rssi, time, "device"), ssid: "Campus",
    });
    const t1 = "2026-11-25T10:00:00Z";
    const t2 = "2026-11-25T10:00:00.500Z";
    const original = [
      reading("p1", "OLD", -20, t1),
      reading("p1", "LOCAL", -44.7, t2),
      reading("p1", "WIDER", -73.3, t2),
      { ...reading("p1", "OTHER", -10, t2), ssid: "Other" },
    ];
    const options = { activeSsid: "Campus", bssid: "WIDER", sources: ["device"] };
    const [before] = buildSamples(points, original, options);
    const after = buildSamples(points, [...original, reading("p2", "WIDER", -51, t2)], options);
    expect(before.v).toBe(-44.7);
    expect(after[0]).toEqual(before);
    expect(after[1].v).toBe(-51);
  });

  it("maps measured SNR and throughput without substituting missing values", () => {
    const points = [{ id: "p1" }, { id: "p2" }];
    const t = "2026-11-25T10:00:00Z";
    const ms = [
      { ...m("p1", "A", -42, t, "device"), ssid: "Campus", snr_db: 51, download_mbps: 8.09, upload_mbps: 0 },
      { ...m("p1", "B", -73, t, "device"), ssid: "Campus", snr_db: 24, download_mbps: 8.09, upload_mbps: 0 },
      { ...m("p2", "A", -55, t, "device"), ssid: "Campus", snr_db: null, download_mbps: null, upload_mbps: null },
    ];
    const options = { activeSsid: "Campus", sources: ["device"], aggregation: "mean" };
    for (const [field, value] of [["snr_db", 51], ["download_mbps", 8.09], ["upload_mbps", 0]]) {
      const samples = buildSamples(points, ms, { ...options, field });
      expect(samples.map(({ pointId, v }) => [pointId, v])).toEqual([["p1", value]]);
    }
    expect(buildSamples(points, ms, { bssid: "B", field: "snr_db" })[0].v).toBe(24);
  });

  it("defaults Passive coverage to the strongest captured AP while allowing one BSSID to be mapped", () => {
    const points = [{ id: "p1" }, { id: "p2" }];
    const time = "2026-11-25T15:33:33Z";
    const readings = [
      { ...m("p1", "CAMPUS", -75.3, time, "device"), ssid: "Campus", snr_db: 22 },
      { ...m("p1", "NEARBY", -41, time, "device"), ssid: "Nearby", snr_db: 58.5 },
      { ...m("p2", "CAMPUS", -45, time, "device"), ssid: "Campus", snr_db: 50 },
    ];
    const automatic = { strongest: true, sources: ["device"] };
    expect(buildSamples(points, readings, automatic).map((s) => s.v)).toEqual([-41, -45]);
    expect(buildSamples(points, readings, { ...automatic, field: "snr_db" }).map((s) => s.v)).toEqual([58.5, 50]);
    expect(buildSamples(points, readings, { bssid: "CAMPUS", sources: ["device"] }).map((s) => s.v)).toEqual([-75.3, -45]);
  });
});
