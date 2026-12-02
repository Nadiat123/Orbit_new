import { Check, ChevronDown, Wifi } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { SourceBadge } from "../ui/Badge.jsx";

export function AccessPointPicker({ session, networks, strongest, onPick }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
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

  const allowStrongest = session.survey_mode === "passive";
  const selectedBssid = strongest ? null : session.target_bssid;
  const current = networks.find((n) => n.bssid === selectedBssid);
  const sameSsid = current ? networks.filter((n) => n.ssid === current.ssid).length : 0;

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className={`flex h-9 min-w-[230px] items-center gap-2 rounded-[var(--radius-control)] border px-2.5 text-left hover:border-faint ${
          selectedBssid ? "border-line-strong bg-surface" : "border-teal bg-teal-soft"
        }`}
      >
        <Wifi className="size-4 shrink-0 text-teal" />
        {strongest ? (
          <span className="flex-1 text-[13px] font-medium text-teal-strong">Strongest AP per point</span>
        ) : selectedBssid ? (
          <span className="min-w-0 flex-1 leading-tight">
            <span className="block truncate text-[13px] font-medium text-text">{session.target_ssid || current?.ssid || "Access point"}</span>
            <span className="num block text-[11px] text-muted">
              {selectedBssid}
              {current && ` · ch ${current.channel}`}
            </span>
          </span>
        ) : (
          <span className="flex-1 text-[13px] font-medium text-teal-strong">
            {networks.length ? "Choose access point" : session.target_ssid ? `Target: ${session.target_ssid}` : "No access points yet"}
          </span>
        )}
        <ChevronDown className="size-4 text-faint" />
      </button>

      {open && (
        <div className="absolute top-11 right-0 z-30 w-[380px] overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface shadow-[0_14px_40px_-12px_rgba(23,50,77,0.35)]" role="listbox">
          <div className="border-b border-line px-3.5 py-2.5 text-[12.5px] text-muted">
            {allowStrongest
              ? "Map the strongest AP at each point, or choose one BSSID for the whole map."
              : "The map shows one BSSID at a time. Networks with the same name are listed separately."}
          </div>
          {allowStrongest && (
            <button
              role="option"
              aria-selected={strongest}
              onClick={() => {
                onPick(null);
                setOpen(false);
              }}
              className={`flex w-full items-center gap-2.5 border-b border-line px-3.5 py-2.5 text-left text-[13.5px] font-medium hover:bg-panel ${strongest ? "bg-teal-soft/60 text-teal-strong" : "text-text"}`}
            >
              <Check className={`size-4 shrink-0 ${strongest ? "text-teal" : "text-transparent"}`} />
              Strongest AP per point
            </button>
          )}
          {networks.length === 0 ? (
            <p className="px-3.5 py-4 text-[13px] text-muted">Access points appear here after the first reading is recorded.</p>
          ) : (
            <ul className="max-h-[340px] overflow-y-auto py-1">
              {networks.map((n) => {
                const active = n.bssid === selectedBssid;
                return (
                  <li key={`${n.bssid}-${n.ssid}`}>
                    <button
                      role="option"
                      aria-selected={active}
                      onClick={() => {
                        onPick(n);
                        setOpen(false);
                      }}
                      className={`flex w-full items-start gap-2.5 px-3.5 py-2 text-left hover:bg-panel ${active ? "bg-teal-soft/60" : ""}`}
                    >
                      <Check className={`mt-0.5 size-4 shrink-0 ${active ? "text-teal" : "text-transparent"}`} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13.5px] font-medium text-text">{n.ssid || "Hidden network"}</span>
                        <span className="num block text-[11.5px] text-muted">
                          {n.bssid} · {n.band} · ch {n.channel}
                        </span>
                        <span className="mt-0.5 block text-[11.5px] text-faint">
                          seen at {n.point_count} {n.point_count === 1 ? "point" : "points"} · best {n.best_rssi_dbm.toFixed(0)} dBm
                        </span>
                      </span>
                      <span className="flex gap-1">
                        {n.sources.map((s) => (
                          <SourceBadge key={s} source={s} />
                        ))}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
      {sameSsid > 1 && (
        <span className="sr-only">{sameSsid} access points share this network name; only the selected one is mapped.</span>
      )}
    </div>
  );
}
