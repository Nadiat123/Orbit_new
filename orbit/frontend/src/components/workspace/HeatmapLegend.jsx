import { Info, SlidersHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AGGREGATIONS } from "../../lib/aggregate.js";
import { HEATMAP_METRICS } from "../../hooks/useHeatmap.js";
import { cssGradient, qualityLabel } from "../../lib/colormap.js";

const SOURCE_OPTIONS = [
  ["auto", "Auto"],
  ["device", "Device"],
  ["demo", "Demo"],
  ["all", "All"],
];

/** Docked strip under the map: legend, honest status, and heatmap settings. */
export function HeatmapLegend({ settings, onChange, onMetricChange, heat, calibrated }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const { metric, metricKey, range } = heat;
  const { min, max } = range;
  const isSignal = metricKey === "rssi";
  const [lowerLimit, upperLimit] = metric.limits;
  const ticks = Array.from({ length: 5 }, (_, i) => min + (max - min) * i / 4);
  const set = (patch) => onChange({ ...settings, ...patch });
  const rangePatch = (range) => isSignal ? { range } : { metricRanges: { ...settings.metricRanges, [metricKey]: range } };
  const usingDemo = heat.sources.length === 1 && heat.sources[0] === "demo" && heat.samples.length > 0;
  const mixing = settings.sourceFilter === "all" && heat.available.includes("demo") && heat.available.some((s) => s !== "demo");

  useEffect(() => {
    if (!open) return;
    const close = (e) => !box.current?.contains(e.target) && setOpen(false);
    const esc = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", close);
    window.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("pointerdown", close);
      window.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <div className="flex min-h-[64px] shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-line bg-surface px-4 py-2">
      <select
        aria-label="Heatmap metric"
        className="field w-40 shrink-0 py-1 text-[13px]"
        value={metricKey}
        onChange={(e) => onMetricChange(e.target.value)}
      >
        {Object.entries(HEATMAP_METRICS).map(([key, option]) => (
          <option key={key} value={key} disabled={option.activeOnly && !heat.active}>
            {option.label}{option.activeOnly && !heat.active ? " (Active only)" : ""}
          </option>
        ))}
      </select>
      <div className="w-[220px] shrink-0">
        <div className="flex items-baseline justify-between text-[12px]">
          <span className="font-semibold text-ink">{metric.unit}</span>
          <span className="text-faint">
            {isSignal ? `${qualityLabel(min)} → ${qualityLabel(max)}` : "Low → High"}
          </span>
        </div>
        <div className="mt-1 h-2.5 rounded-[3px]" style={{ background: cssGradient() }} aria-hidden />
        <div className="relative mt-0.5 h-3.5">
          {ticks.map((v) => (
            <span key={v} className="num absolute -translate-x-1/2 text-[10.5px] text-muted" style={{ left: `${((v - min) / (max - min)) * 100}%` }}>
              {Number(v.toFixed(2))}
            </span>
          ))}
        </div>
      </div>

      <p className={`flex min-w-0 flex-1 gap-1.5 text-[12.5px] leading-snug ${heat.status.kind === "ok" ? "text-muted" : "text-ink"}`} role="status">
        <Info className="mt-0.5 size-3.5 shrink-0 text-faint" />
        <span className="line-clamp-2">
          {heat.status.text}
          {heat.status.kind === "ok" &&
            ` IDW, power ${settings.power}. Areas more than ${calibrated ? `${settings.radiusM} m` : `${settings.radiusPct}% of the plan`} from a measurement are left blank.`}
        </span>
      </p>

      {usingDemo && <span className="shrink-0 rounded-[4px] bg-demo-soft px-2 py-1 text-[12px] font-medium text-demo">Synthetic demo data</span>}
      {mixing && <span className="shrink-0 rounded-[4px] bg-demo-soft px-2 py-1 text-[12px] font-medium text-demo">Mixing demo + device</span>}

      <div ref={box} className="relative shrink-0">
        <button
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className={`inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-control)] border px-2.5 text-[13px] font-medium ${
            open ? "border-ink bg-ink text-white" : "border-line-strong text-text hover:bg-panel"
          }`}
        >
          <SlidersHorizontal className="size-4" /> Heatmap settings
        </button>
        {open && (
          <div className="absolute right-0 bottom-11 z-30 w-[320px] space-y-3 rounded-[var(--radius-panel)] border border-line bg-surface px-4 py-3.5 text-[12.5px] shadow-[0_14px_40px_-12px_rgba(23,50,77,0.35)]">
            <div>
              <span className="label">Readings used</span>
              <div className="grid grid-cols-4 overflow-hidden rounded-[var(--radius-control)] border border-line-strong">
                {SOURCE_OPTIONS.map(([k, label]) => (
                  <button
                    key={k}
                    onClick={() => set({ sourceFilter: k })}
                    aria-pressed={settings.sourceFilter === k}
                    className={`py-1 text-[12.5px] ${settings.sourceFilter === k ? "bg-ink text-white" : "bg-surface text-muted hover:bg-panel"}`}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <p className="mt-1 text-[11.5px] text-faint">Auto uses device readings when any exist, otherwise demo.</p>
            </div>

            {isSignal && (
            <div>
              <label className="label" htmlFor="hm-agg">
                Value per point
              </label>
              <select id="hm-agg" className="field py-1 text-[13px]" value={settings.aggregation} onChange={(e) => set({ aggregation: e.target.value })}>
                {Object.entries(AGGREGATIONS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <NumberField id="hm-min" label={`Low end (${metric.unit})`} value={min} onCommit={(v) => v < max && v >= lowerLimit && set(rangePatch({ min: v, max }))} />
              <NumberField id="hm-max" label={`High end (${metric.unit})`} value={max} onCommit={(v) => v > min && v <= upperLimit && set(rangePatch({ min, max: v }))} />
            </div>

            <Slider
              label="Influence radius"
              value={calibrated ? settings.radiusM : settings.radiusPct}
              min={calibrated ? 2 : 5}
              max={calibrated ? 25 : 50}
              unit={calibrated ? "m" : "% of plan"}
              onChange={(v) => set(calibrated ? { radiusM: v } : { radiusPct: v })}
            />
            <Slider label="Opacity" value={Math.round(settings.opacity * 100)} min={20} max={90} unit="%" onChange={(v) => set({ opacity: v / 100 })} />

            <p className="text-[11.5px] leading-snug text-faint">
              Inverse-distance weighting: each cell is the average of measured points within the radius, weighted by 1/distance². Coverage fades out toward the radius edge and needs at least 3 measured points.
              {!calibrated && " Calibrate the map to set the radius in metres."}
            </p>
            <button onClick={() => set({ ...rangePatch(metric.range), opacity: 0.62, radiusM: 8, radiusPct: 20 })} className="text-[12px] font-medium text-teal-strong hover:underline">
              Reset to defaults
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function NumberField({ id, label, value, onCommit }) {
  const [v, setV] = useState(String(value));
  useEffect(() => setV(String(value)), [value]);
  const commit = () => {
    const n = Number(v);
    if (Number.isFinite(n)) onCommit(n);
    setV(String(value));
  };
  return (
    <div>
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <input id={id} type="number" step="any" className="field num py-1" value={v} onChange={(e) => setV(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && commit()} />
    </div>
  );
}

function Slider({ label, value, min, max, unit, onChange }) {
  return (
    <div>
      <div className="mb-1 flex justify-between">
        <span className="font-medium text-muted">{label}</span>
        <span className="num text-text">
          {value} {unit}
        </span>
      </div>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[#0f7d86]" aria-label={label} />
    </div>
  );
}
