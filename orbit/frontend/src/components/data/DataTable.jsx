import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { matchesApView, strongestLatest, summarize } from "../../lib/aggregate.js";
import { rgbCss, rssiColor } from "../../lib/colormap.js";
import { fmtTime } from "../../lib/format.js";
import { ProvisionalValue, SourceBadge } from "../ui/Badge.jsx";

const READING_COLS = [
  { key: "point_label", label: "Point" },
  { key: "timestamp", label: "Time" },
  { key: "ssid", label: "SSID" },
  { key: "bssid", label: "BSSID" },
  { key: "rssi_dbm", label: "RSSI", num: true },
  { key: "channel", label: "Ch", num: true },
  { key: "frequency_mhz", label: "MHz", num: true },
  { key: "band", label: "Band" },
  { key: "rssi_sample_count", label: "Samples", num: true },
  { key: "noise_dbm", label: "Noise", num: true },
  { key: "snr_db", label: "SNR", num: true },
  { key: "source", label: "Source" },
];

function compare(a, b, key) {
  const x = a[key];
  const y = b[key];
  if (x == null && y == null) return 0;
  if (x == null) return 1;
  if (y == null) return -1;
  if (typeof x === "number") return x - y;
  return String(x).localeCompare(String(y), undefined, { numeric: true });
}

export function DataTable({ apView, pointSources, points, measurements, networks, range, onOpenPoint }) {
  const [mode, setMode] = useState("readings");
  const [q, setQ] = useState("");
  const [pointId, setPointId] = useState("");
  const [bssid, setBssid] = useState("");
  const [source, setSource] = useState("");
  const [sort, setSort] = useState({ key: "timestamp", dir: -1 });

  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const filtered = measurements.filter(
      (m) =>
        (!pointId || m.point_id === pointId) &&
        (!bssid || m.bssid === bssid) &&
        (!source || m.source === source) &&
        (!needle || `${m.point_label} ${m.ssid} ${m.bssid} ${m.device_id ?? ""}`.toLowerCase().includes(needle)),
    );
    return filtered.sort((a, b) => compare(a, b, sort.key) * sort.dir);
  }, [measurements, q, pointId, bssid, source, sort]);

  const pointRows = useMemo(
    () =>
      points.map((p) => {
        const local = measurements.filter((m) => m.point_id === p.id && matchesApView(m, apView));
        if (!apView.strongest) return { ...p, target: summarize(local) };
        const readings = local.filter((m) => pointSources.includes(m.source));
        const ap = strongestLatest(readings)?.bssid;
        return { ...p, target: summarize(readings.filter((m) => m.bssid === ap)) };
      }),
    [points, measurements, apView, pointSources],
  );

  const toggleSort = (key) => setSort((s) => (s.key === key ? { key, dir: -s.dir } : { key, dir: key === "timestamp" ? -1 : 1 }));
  const sources = [...new Set(measurements.map((m) => m.source))];

  return (
    <div className="flex h-full flex-col bg-surface">
      <div className="flex flex-wrap items-center gap-2.5 border-b border-line px-5 py-3">
        <div className="flex rounded-[var(--radius-control)] bg-panel p-0.5">
          {[
            ["readings", `Readings (${measurements.length})`],
            ["points", `Points (${points.length})`],
          ].map(([k, label]) => (
            <button
              key={k}
              onClick={() => setMode(k)}
              className={`rounded-[5px] px-3 py-1 text-[13px] font-medium ${mode === k ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-text"}`}
            >
              {label}
            </button>
          ))}
        </div>
        {mode === "readings" && (
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute top-2 left-2.5 size-4 text-faint" />
              <input className="field h-8 w-56 pl-8 text-[13px]" placeholder="Search SSID, BSSID, point" value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
            <select className="field h-8 w-auto py-0 text-[13px]" value={pointId} onChange={(e) => setPointId(e.target.value)} aria-label="Filter by point">
              <option value="">All points</option>
              {points.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
            <select className="field h-8 w-auto py-0 text-[13px]" value={bssid} onChange={(e) => setBssid(e.target.value)} aria-label="Filter by access point">
              <option value="">All access points</option>
              {networks.map((n) => (
                <option key={n.bssid} value={n.bssid}>
                  {n.ssid || "Hidden"} · {n.bssid}
                </option>
              ))}
            </select>
            <select className="field h-8 w-auto py-0 text-[13px]" value={source} onChange={(e) => setSource(e.target.value)} aria-label="Filter by source">
              <option value="">All sources</option>
              {sources.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            <span className="ml-auto text-[12.5px] text-faint">{rows.length} shown</span>
          </>
        )}
      </div>

      <div className="flex-1 overflow-auto">
        {mode === "readings" ? (
          measurements.length === 0 ? (
            <Empty text="No readings stored yet. Record one from the map view." />
          ) : (
            <table className="w-full border-collapse text-[13px]">
              <thead className="sticky top-0 z-10 bg-panel">
                <tr>
                  {READING_COLS.map((c) => (
                    <th
                      key={c.key}
                      aria-sort={sort.key === c.key ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
                      className={`border-b border-line px-3 py-2 font-medium whitespace-nowrap text-muted ${c.num ? "text-right" : "text-left"}`}
                    >
                      <button onClick={() => toggleSort(c.key)} className="inline-flex items-center gap-1 hover:text-text">
                        {c.label}
                        {sort.key === c.key && (sort.dir === 1 ? <ArrowUp className="size-3.5" /> : <ArrowDown className="size-3.5" />)}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.measurement_id} className="border-b border-line hover:bg-[#fafbfc]">
                    <td className="px-3 py-1.5">
                      <button onClick={() => onOpenPoint(m.point_id)} className="font-medium text-teal-strong hover:underline">
                        {m.point_label}
                      </button>
                    </td>
                    <td className="px-3 py-1.5 whitespace-nowrap text-muted" title={m.timestamp_source === "server" ? "Receipt time on laptop" : "Device clock"}>
                      {fmtTime(m.timestamp)}
                    </td>
                    <td className="max-w-[180px] truncate px-3 py-1.5">{m.ssid || <span className="text-faint italic">hidden</span>}</td>
                    <td className="num px-3 py-1.5 text-[12px] text-muted">{m.bssid}</td>
                    <td className="num px-3 py-1.5 text-right whitespace-nowrap">
                      <span className="mr-1.5 inline-block size-2 rounded-full" style={{ background: rgbCss(rssiColor(m.rssi_dbm, range)) }} />
                      {m.rssi_dbm.toFixed(1)}
                    </td>
                    <td className="num px-3 py-1.5 text-right">{m.channel}</td>
                    <td className="num px-3 py-1.5 text-right">{m.frequency_mhz}</td>
                    <td className="px-3 py-1.5">{m.band}</td>
                    <td className="num px-3 py-1.5 text-right">{m.rssi_sample_count}</td>
                    <td className="px-3 py-1.5 text-right text-[12px]">
                      <ProvisionalValue value={m.noise_dbm} unit="dBm" validated={m.noise_validated} />
                    </td>
                    <td className="px-3 py-1.5 text-right text-[12px]">
                      <ProvisionalValue value={m.snr_db} unit="dB" validated={m.noise_validated} />
                    </td>
                    <td className="px-3 py-1.5">
                      <SourceBadge source={m.source} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        ) : points.length === 0 ? (
          <Empty text="No points placed yet." />
        ) : (
          <table className="w-full border-collapse text-[13px]">
            <thead className="sticky top-0 bg-panel">
              <tr className="text-muted">
                {["Point", "x (0–1)", "y (0–1)", "Placed on", "Readings", "Selected AP latest", "Selected AP power mean", "Sources"].map((h, i) => (
                  <th key={h} className={`border-b border-line px-3 py-2 font-medium ${i > 0 && i < 3 || i > 3 && i < 7 ? "text-right" : "text-left"}`}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pointRows.map((p) => (
                <tr key={p.id} className="border-b border-line hover:bg-[#fafbfc]">
                  <td className="px-3 py-1.5">
                    <button onClick={() => onOpenPoint(p.id)} className="font-medium text-teal-strong hover:underline">
                      {p.label}
                    </button>
                  </td>
                  <td className="num px-3 py-1.5 text-right">{p.x.toFixed(4)}</td>
                  <td className="num px-3 py-1.5 text-right">{p.y.toFixed(4)}</td>
                  <td className="px-3 py-1.5">{p.created_by}</td>
                  <td className="num px-3 py-1.5 text-right">{p.measurement_count}</td>
                  <td className="num px-3 py-1.5 text-right">{p.target ? `${p.target.latest.toFixed(1)} dBm` : "—"}</td>
                  <td className="num px-3 py-1.5 text-right">{p.target ? `${p.target.mean.toFixed(1)} dBm` : "—"}</td>
                  <td className="px-3 py-1.5">
                    <span className="flex gap-1">{p.target?.sources.map((s) => <SourceBadge key={s} source={s} />) ?? <span className="text-faint">—</span>}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function Empty({ text }) {
  return <div className="px-5 py-10 text-[14px] text-muted">{text}</div>;
}
