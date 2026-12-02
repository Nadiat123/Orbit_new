import { LockKeyhole, Radio } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { Button } from "../ui/Button.jsx";

const MODES = { active: "Active", passive: "Passive" };

export function SurveyModePanel({ session, unavailable, onSave }) {
  const locked = !!session.floorplan;
  const [mode, setMode] = useState(session.survey_mode || "");
  const [ssid, setSsid] = useState(session.survey_ssid || "");
  const [wifi, setWifi] = useState({ loading: false, networks: [], error: null });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (mode !== "active" || locked) return;
    let cancelled = false;
    setWifi({ loading: true, networks: [], error: null });
    api.savedWifi().then(
      (networks) => { if (!cancelled) setWifi({ loading: false, networks, error: null }); },
      (error) => { if (!cancelled) setWifi({ loading: false, networks: [], error: error.message }); },
    );
    return () => { cancelled = true; };
  }, [mode, locked]);

  const changed = mode !== session.survey_mode || (mode === "active" && ssid !== session.survey_ssid);
  const canSave = changed && (mode === "passive" || (mode === "active" && wifi.networks.includes(ssid)));

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    try {
      await onSave({ survey_mode: mode, survey_ssid: mode === "active" ? ssid : null });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="shrink-0 border-b border-line px-4 py-3.5" aria-labelledby="survey-mode-title">
      <h3 id="survey-mode-title" className="flex items-center gap-2 text-[13px] font-semibold text-ink">
        <Radio className="size-4 text-teal" /> Survey mode
      </h3>
      {locked ? (
        <>
          <div className="mt-2 flex items-center gap-2 text-[13px] font-medium text-text">
            {MODES[session.survey_mode] || "Legacy survey"}
            <LockKeyhole className="size-3.5 text-faint" aria-label="Mode locked" />
          </div>
          {session.survey_ssid && <p className="break-all text-[12px] text-muted">{session.survey_ssid}</p>}
          <p className="mt-1 text-[12px] text-muted">Start a new survey to change modes.</p>
        </>
      ) : (
        <form className="mt-2 space-y-2" onSubmit={save}>
          <select className="field w-full" aria-label="Survey mode" value={mode} onChange={(event) => setMode(event.target.value)} disabled={busy || unavailable}>
            <option value="" disabled>Choose a mode</option>
            <option value="active">Active</option>
            <option value="passive">Passive</option>
          </select>
          {mode === "active" && (
            <>
              <select className="field w-full" aria-label="Saved Wi-Fi network" value={ssid} onChange={(event) => setSsid(event.target.value)} disabled={wifi.loading || busy || unavailable}>
                <option value="">Choose saved Wi-Fi</option>
                {wifi.networks.map((network) => <option key={network} value={network}>{network}</option>)}
              </select>
              <p className="text-[12px] text-muted">Use the Wi-Fi network already set up on the ESP32. Active mode records that network’s RSSI and laptop API round-trip time.</p>
              {wifi.loading && <p role="status" className="text-[12px] text-muted">Reading saved networks…</p>}
              {wifi.error && <p role="alert" className="text-[12px] text-danger">{wifi.error}</p>}
              {!wifi.loading && !wifi.error && !wifi.networks.length && <p className="text-[12px] text-muted">No saved Wi-Fi networks found.</p>}
            </>
          )}
          {mode === "passive" && (
            <p className="text-[12px] text-muted">Discover nearby Wi-Fi and record RSSI. The ESP32 scan can transmit probe frames.</p>
          )}
          <Button type="submit" size="sm" variant="secondary" loading={busy} disabled={!canSave || busy || unavailable}>Save mode</Button>
          <p className="text-[12px] text-faint">{session.survey_mode ? `Saved as ${MODES[session.survey_mode]}. ` : ""}Importing a floor plan locks the saved mode.</p>
        </form>
      )}
    </section>
  );
}
