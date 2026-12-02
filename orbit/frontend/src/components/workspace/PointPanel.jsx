import { CircuitBoard, Trash2, X } from "lucide-react";
import { useMemo } from "react";
import { latest, matchesApView, strongestLatest, summarize } from "../../lib/aggregate.js";
import { rgbCss, rssiColor } from "../../lib/colormap.js";
import { fmtDbm, fmtDistance, fmtTime } from "../../lib/format.js";
import { SourceBadge } from "../ui/Badge.jsx";
import { Button } from "../ui/Button.jsx";

export function PointPanel({
  session,
  point,
  measurements,
  range,
  apView,
  sources,
  onDeletePoint,
  onDeleteMeasurement,
  onClose,
}) {
  const mine = useMemo(() => measurements.filter((m) => m.point_id === point.id), [measurements, point.id]);
  const active = session.survey_mode === "active";
  const latestLink = active
    ? latest(mine.filter((m) => m.ssid === session.survey_ssid && m.source === "device" && m.link_rtt_ms != null))
    : null;
  const networkReadings = mine.filter((m) => matchesApView(m, apView));
  const eligible = networkReadings.filter((m) => sources.includes(m.source));
  const bssid = apView.strongest ? strongestLatest(eligible)?.bssid : apView.bssid;
  const selectedReadings = eligible.filter((m) => m.bssid === bssid);
  const target = summarize(selectedReadings);
  const otherSourceCount = networkReadings.filter((m) => m.bssid === bssid && !sources.includes(m.source)).length;
  const lastSelected = latest(selectedReadings);
  const mpp = session.calibration?.meters_per_pixel;
  const unit = session.calibration?.unit || "m";
  const fp = session.floorplan;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-start justify-between border-b border-line px-4 pt-3.5 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[20px] font-semibold tracking-[-0.01em] text-ink">{point.label}</h2>
            <span className="text-[12.5px] text-faint">placed on {point.created_by === "device" ? "handheld" : "laptop"}</span>
          </div>
          <div className="num mt-0.5 text-[12.5px] text-muted">
            x {point.x.toFixed(4)} · y {point.y.toFixed(4)}
            {mpp && (
              <span className="text-faint">
                {"  "}({fmtDistance(point.x * fp.width_px * mpp, unit)}, {fmtDistance(point.y * fp.height_px * mpp, unit)} from top-left)
              </span>
            )}
          </div>
        </div>
        <button onClick={onClose} aria-label="Close point details" className="rounded p-1 text-faint hover:bg-panel hover:text-text">
          <X className="size-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto">
        <section className="border-b border-line px-4 py-3.5">
          <h3 className="text-[13px] font-semibold text-ink">{apView.strongest ? "Strongest access point at this location" : "Selected access point"}</h3>
          {apView.strongest && bssid && <p className="num mt-1 text-[12px] text-muted">{bssid}</p>}
          {!bssid ? (
            <p className="mt-1 text-[13px] text-muted">{apView.strongest ? "Capture this point to see its access point." : "Choose an access point in the top bar to see its summary here."}</p>
          ) : !target ? (
            <p className="mt-1 text-[13px] text-muted">
              No {otherSourceCount ? "readings from the sources used by the heatmap" : "readings"} for <span className="num">{bssid}</span> at this point.
              {otherSourceCount > 0 && " Change “Readings used” in Heatmap settings to include them."}
            </p>
          ) : (
            <div className="mt-2">
              <div className="flex items-end gap-3">
                <span className="mb-1.5 size-3 rounded-full" style={{ background: rgbCss(rssiColor(target.latest, range)) }} />
                <span className="num text-[28px] leading-none font-medium text-ink">{target.latest.toFixed(1)}</span>
                <span className="mb-0.5 text-[13px] text-muted">dBm latest</span>
              </div>
              <p className="mt-1.5 text-[12px] text-faint">
                From {sources.includes("demo") && sources.length === 1 ? "demo" : sources.includes("demo") ? "all" : "device"} readings
                {otherSourceCount > 0 && ` (${otherSourceCount} other ${otherSourceCount === 1 ? "reading" : "readings"} excluded)`}.
              </p>
              <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-[12.5px]">
                <Stat label="Power mean" value={fmtDbm(target.mean, 1)} hint="Average in milliwatts, weighted by sample count" />
                <Stat label="Range" value={`${target.min.toFixed(0)} to ${target.max.toFixed(0)} dBm`} />
                <Stat label="Readings" value={target.count} />
                <Stat label="Raw samples" value={target.samples} hint="Sum of rssi_sample_count across readings" />
                <Stat label="Noise floor (latest)" value={lastSelected?.noise_dbm == null ? "—" : fmtDbm(lastSelected.noise_dbm, 1)} />
                <Stat label="Estimated SNR (latest)" value={lastSelected?.snr_db == null ? "—" : `${lastSelected.snr_db.toFixed(1)} dB`} />
                <Stat label="Channel / band" value={lastSelected ? `${lastSelected.channel} · ${lastSelected.band}` : "—"} />
                <Stat label="Frequency" value={lastSelected ? `${lastSelected.frequency_mhz} MHz` : "—"} />
              </dl>
            </div>
          )}
        </section>

        {active && (
          <section className="border-b border-line px-4 py-3.5">
            <h3 className="text-[13px] font-semibold text-ink">Active link test</h3>
            <p className="mt-1 text-[12px] text-muted">Latest capture between the ESP32 and this laptop.</p>
            {latestLink && (
              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 text-[12.5px]">
                <Stat label="Download" value={linkValue(latestLink.download_mbps, "Mbps")} />
                <Stat label="Upload" value={linkValue(latestLink.upload_mbps, "Mbps")} />
                <Stat label={latestLink.packet_loss_pct == null ? "Latency (HTTP RTT)" : "Latency (UDP RTT)"} value={linkValue(latestLink.link_rtt_ms, "ms")} />
                <Stat label="Jitter" value={linkValue(latestLink.link_jitter_ms, "ms")} hint="Average change between successive UDP round trips" />
                <Stat label="Packet loss" value={linkValue(latestLink.packet_loss_pct, "%")} hint="UDP probes without a matching reply within 300 ms" />
              </dl>
            )}
          </section>
        )}

        <section className="px-4 py-3.5">
          <div className="mb-2 flex items-baseline justify-between">
            <h3 className="text-[13px] font-semibold text-ink">All readings</h3>
            <span className="text-[12px] text-faint">{mine.length} stored</span>
          </div>
          {mine.length === 0 ? (
            <p className="text-[13px] text-muted">Nothing recorded here yet.</p>
          ) : (
            <ul className="space-y-2">
              {mine.map((m) => (
                <ReadingCard key={m.measurement_id} m={m} highlight={m.bssid === bssid} range={range} onDelete={() => onDeleteMeasurement(m)} />
              ))}
            </ul>
          )}
        </section>
      </div>

      <div className="border-t border-line px-4 py-2.5">
        <Button variant="danger-ghost" size="sm" icon={Trash2} onClick={onDeletePoint}>
          Delete point
        </Button>
      </div>
    </div>
  );
}

function linkValue(value, unit) {
  return value == null ? "Unavailable" : `${value.toFixed(2)} ${unit}`;
}

function Stat({ label, value, hint }) {
  return (
    <div title={hint}>
      <dt className="text-faint">{label}</dt>
      <dd className="num text-text">{value}</dd>
    </div>
  );
}

function ReadingCard({ m, highlight, range, onDelete }) {
  return (
    <li className={`group rounded-[6px] border px-3 py-2.5 ${highlight ? "border-teal/40 bg-teal-soft/50" : "border-line bg-surface"}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-[13.5px] font-medium text-text">{m.ssid || <span className="text-faint italic">hidden network</span>}</div>
          <div className="num text-[11.5px] text-muted">{m.bssid}</div>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-full" style={{ background: rgbCss(rssiColor(m.rssi_dbm, range)) }} />
          <span className="num text-[15px] font-medium text-ink">{m.rssi_dbm.toFixed(1)}</span>
          <span className="text-[11.5px] text-faint">dBm</span>
        </div>
      </div>
      <dl className="mt-2 grid grid-cols-3 gap-x-3 gap-y-1 text-[11.5px]">
        <Field k="Channel" v={m.channel} />
        <Field k="Frequency" v={`${m.frequency_mhz} MHz`} />
        <Field k="Band" v={m.band} />
        <Field k="Samples" v={m.rssi_sample_count} />
        {m.link_rtt_ms != null && <Field k={m.packet_loss_pct == null ? "HTTP RTT" : "UDP RTT"} v={`${m.link_rtt_ms.toFixed(1)} ms`} />}
        <Field k="Noise floor" v={m.noise_dbm == null ? "—" : `${m.noise_dbm.toFixed(1)} dBm`} />
        <Field k="Estimated SNR" v={m.snr_db == null ? "—" : `${m.snr_db.toFixed(1)} dB`} />
      </dl>
      <div className="mt-2 flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-[11.5px] text-faint">
          <SourceBadge source={m.source} />
          <span title={m.timestamp_source === "server" ? "Time the laptop received it (device clock not used)" : "Device clock"}>{fmtTime(m.timestamp)}</span>
          {m.device_id && (
            <span className="inline-flex items-center gap-1">
              <CircuitBoard className="size-3" />
              {m.device_id}
            </span>
          )}
        </div>
        <button onClick={onDelete} aria-label="Delete reading" className="rounded p-1 text-faint opacity-0 group-hover:opacity-100 hover:text-danger focus-visible:opacity-100">
          <Trash2 className="size-3.5" />
        </button>
      </div>
    </li>
  );
}

function Field({ k, v }) {
  return (
    <div>
      <dt className="text-faint">{k}</dt>
      <dd className="num text-text">{v}</dd>
    </div>
  );
}
