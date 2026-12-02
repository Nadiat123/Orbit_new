export const fmtDbm = (v, digits = 0) => (v == null || Number.isNaN(v) ? "—" : `${v.toFixed(digits)} dBm`);

export const fmtNum = (v, digits = 3) => (v == null ? "—" : Number(v).toFixed(digits));

export function fmtTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function fmtRelative(iso) {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 45) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.round(s / 86400)} d ago`;
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function fmtDistance(meters, unit = "m") {
  if (meters == null) return "—";
  if (unit === "ft") return `${(meters / 0.3048).toFixed(1)} ft`;
  return `${meters.toFixed(1)} m`;
}

export const SOURCE_LABEL = { demo: "Demo", device: "Device", manual: "Manual" };
