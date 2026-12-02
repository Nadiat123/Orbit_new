import { ArrowLeft, Download, FlaskConical, Map, Table2 } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { Badge } from "../ui/Badge.jsx";
import { Logo } from "../ui/Feedback.jsx";
import { AccessPointPicker } from "./AccessPointPicker.jsx";

export function TopBar({ session, networks, strongestAp, tab, onRename, onPickNetwork, onSendToDevice, sendingToDevice }) {
  return (
    <header className="flex h-[58px] shrink-0 items-center gap-3 border-b border-line bg-surface px-3">
      <a href="#/" className="flex items-center gap-2 rounded-[var(--radius-control)] py-1 pr-2 pl-1 text-muted hover:bg-panel hover:text-text" title="All surveys">
        <ArrowLeft className="size-4" />
        <Logo compact />
      </a>
      <div className="h-7 w-px bg-line" />
      <SurveyName session={session} onRename={onRename} />

      <nav className="ml-2 flex rounded-[var(--radius-control)] bg-panel p-0.5" aria-label="Views">
        <Tab href={`#/survey/${session.id}`} active={tab === "map"} icon={Map}>
          Map
        </Tab>
        <Tab href={`#/survey/${session.id}/data`} active={tab === "data"} icon={Table2}>
          Data
        </Tab>
      </nav>

      <div className="ml-auto flex items-center gap-2.5">
        <button type="button" onClick={onSendToDevice} disabled={!session.floorplan || sendingToDevice} className="inline-flex h-9 items-center rounded-[var(--radius-control)] border border-line-strong px-2.5 text-[13px] font-medium hover:bg-panel disabled:opacity-45" title="Send this survey floorplan to the handheld">{sendingToDevice ? "Sending..." : "Send to device"}</button>
        <Provenance sources={session.sources} />
        {session.survey_mode === "active" ? (
          <div className="max-w-56 rounded-[var(--radius-control)] border border-line bg-panel px-2.5 py-1 text-[12px]">
            <p className="truncate font-medium text-text">{session.survey_ssid}</p>
            <p className="num truncate text-faint">Strongest AP per point</p>
          </div>
        ) : (
          <>
            <SurveyNetworkSelector />
            <AccessPointPicker session={session} networks={networks} strongest={strongestAp} onPick={onPickNetwork} />
          </>
        )}
        <a
          href={api.exportCsvUrl(session.id)}
          className={`inline-flex h-9 items-center gap-1.5 rounded-[var(--radius-control)] border border-line-strong px-2.5 text-[13px] font-medium text-text hover:bg-panel ${
            session.measurement_count ? "" : "pointer-events-none opacity-45"
          }`}
          aria-disabled={!session.measurement_count}
          title="Download every reading as CSV"
        >
          <Download className="size-4" /> CSV
        </a>
      </div>
    </header>
  );
}

function Tab({ href, active, icon: Icon, children }) {
  return (
    <a
      href={href}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-1.5 rounded-[5px] px-3 py-1 text-[13px] font-medium ${active ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-text"}`}
    >
      <Icon className="size-4" />
      {children}
    </a>
  );
}

function Provenance({ sources }) {
  if (!sources.length) return <Badge>No readings yet</Badge>;
  if (sources.length === 1 && sources[0] === "demo")
    return (
      <Badge tone="demo" icon={FlaskConical} title="Every reading in this survey is synthetic">
        Demo data only
      </Badge>
    );
  if (sources.includes("demo")) return <Badge tone="demo" title="This survey contains both demo and device/manual readings">Demo + device data</Badge>;
  return <Badge tone="device">Device data</Badge>;
}

function SurveyName({ session, onRename }) {
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState(session.name);
  useEffect(() => setValue(session.name), [session.name]);
  const commit = () => {
    setEditing(false);
    const v = value.trim();
    if (v && v !== session.name) onRename(v);
    else setValue(session.name);
  };
  if (editing)
    return (
      <input
        autoFocus
        className="field h-8 w-72 text-[15px] font-semibold"
        value={value}
        maxLength={120}
        onChange={(e) => setValue(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") commit();
          if (e.key === "Escape") {
            setValue(session.name);
            setEditing(false);
          }
        }}
      />
    );
  return (
    <button onClick={() => setEditing(true)} className="min-w-0 rounded px-1.5 py-0.5 text-left hover:bg-panel" title="Rename survey">
      <div className="max-w-[280px] truncate text-[15px] leading-tight font-semibold text-ink">{session.name}</div>
      <div className="max-w-[280px] truncate text-[12px] text-faint">{session.site || "No location set"}</div>
    </button>
  );
}

function SurveyNetworkSelector() {
  const [profile, setProfile] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadProfile() {
      try {
        const res = await fetch("/api/device/network");
        if (!res.ok) throw new Error("Unable to load network");
        const data = await res.json();

        if (active) setProfile(data.profile);
      } catch {
        if (active) setError("Network API unavailable");
      }
    }

    loadProfile();
    const timer = setInterval(loadProfile, 5000);

    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  async function changeProfile(nextProfile) {
    const previous = profile;

    setBusy(true);
    setError("");

    try {
      const res = await fetch("/api/device/network", {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          profile: nextProfile,
        }),
      });

      if (!res.ok) throw new Error("Network change failed");

      const data = await res.json();
      setProfile(data.profile);
    } catch {
      setProfile(previous);
      setError("Could not change network");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex items-center gap-2">
      <label
        htmlFor="orbit-survey-network"
        className="text-xs font-medium text-muted"
      >
        Survey Wi-Fi
      </label>

      <select
        id="orbit-survey-network"
        className="field h-9 min-w-[110px] text-[13px]"
        value={profile}
        disabled={busy || !profile}
        onChange={(e) => changeProfile(e.target.value)}
        title="Select the network measured by ESP32-C5"
      >
        {!profile && <option value="">Loading...</option>}
        <option value="2.4GHz">2.4 GHz</option>
        <option value="5GHz">5 GHz</option>
      </select>

      {busy && (
        <span className="text-xs text-muted">
          Saving...
        </span>
      )}

      {error && (
        <span
          className="text-xs text-red-600"
          title={error}
        >
          {error}
        </span>
      )}
    </div>
  );
}

