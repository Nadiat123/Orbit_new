import { CircuitBoard, FileImage, Map, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client.js";
import { navigate } from "../../hooks/useHashRoute.js";
import { fmtRelative } from "../../lib/format.js";
import { Badge, SourceBadge } from "../ui/Badge.jsx";
import { Button } from "../ui/Button.jsx";
import { ErrorState, Logo, Spinner } from "../ui/Feedback.jsx";
import { ConfirmDialog } from "../ui/Modal.jsx";
import { useToast } from "../ui/Toast.jsx";
import { CreateSurveyDialog } from "./CreateSurveyDialog.jsx";

export function LibraryView() {
  const [sessions, setSessions] = useState(null);
  const [error, setError] = useState(null);
  const [creating, setCreating] = useState(false);
  const [toDelete, setToDelete] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const load = useCallback(async () => {
    setError(null);
    try {
      setSessions(await api.listSessions());
    } catch (e) {
      setError(e);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async () => {
    setBusy(true);
    try {
      await api.deleteSession(toDelete.id);
      toast(`Deleted “${toDelete.name}”`);
      setToDelete(null);
      load();
    } catch (e) {
      toast(e.message, "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-full bg-panel">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Logo />
          <span className="text-[13px] text-faint">Wi-Fi survey workspace · stored locally on this laptop</span>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        <div className="mb-5 flex items-end justify-between">
          <div>
            <h1 className="text-[24px] font-semibold tracking-[-0.01em] text-ink">Surveys</h1>
            <p className="mt-0.5 text-[14px] text-muted">Each survey holds one floor plan, its measurement points and their readings.</p>
          </div>
          {sessions?.length > 0 && (
            <Button variant="primary" icon={Plus} onClick={() => setCreating(true)}>
              New survey
            </Button>
          )}
        </div>

        {error && <ErrorState error={error} onRetry={load} />}
        {!error && sessions === null && <Spinner label="Loading surveys…" />}
        {sessions?.length === 0 && <EmptyLibrary onCreate={() => setCreating(true)} />}
        {sessions?.length > 0 && (
          <ul className="overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface">
            {sessions.map((s) => (
              <SurveyRow key={s.id} s={s} onDelete={() => setToDelete(s)} />
            ))}
          </ul>
        )}
      </main>

      <CreateSurveyDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(s) => {
          setCreating(false);
          navigate(`/survey/${s.id}`);
        }}
      />
      <ConfirmDialog
        open={!!toDelete}
        title="Delete survey?"
        body={
          <>
            “{toDelete?.name}” and its floor plan, {toDelete?.point_count} points and {toDelete?.measurement_count} readings will be permanently removed from this laptop.
          </>
        }
        confirmLabel="Delete survey"
        busy={busy}
        onConfirm={remove}
        onCancel={() => setToDelete(null)}
      />
    </div>
  );
}

function SurveyRow({ s, onDelete }) {
  return (
    <li className="group flex items-center gap-4 border-b border-line px-4 py-3 last:border-b-0 hover:bg-[#fafbfc]">
      <a href={`#/survey/${s.id}`} className="flex min-w-0 flex-1 items-center gap-4 outline-offset-4">
        <div className="flex h-14 w-20 shrink-0 items-center justify-center overflow-hidden rounded-[5px] border border-line bg-canvas">
          {s.floorplan ? (
            <img src={s.floorplan.url} alt="" className="h-full w-full object-contain" loading="lazy" />
          ) : (
            <FileImage className="size-5 text-faint" strokeWidth={1.6} />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-[15px] font-medium text-ink group-hover:underline group-hover:decoration-line-strong group-hover:underline-offset-4">
            {s.name}
          </div>
          <div className="mt-0.5 truncate text-[13px] text-muted">
            {s.site || "No location set"}
            {s.target_ssid && <span className="text-faint"> · surveying {s.target_ssid}</span>}
          </div>
        </div>
        <div className="hidden w-40 shrink-0 text-[13px] text-muted md:block">
          <span className="num text-text">{s.point_count}</span> points · <span className="num text-text">{s.measurement_count}</span> readings
        </div>
        <div className="hidden w-36 shrink-0 gap-1 lg:flex">
          {s.sources.length === 0 ? <Badge>No readings</Badge> : s.sources.map((src) => <SourceBadge key={src} source={src} />)}
        </div>
        <div className="w-24 shrink-0 text-right text-[13px] text-faint">{fmtRelative(s.updated_at)}</div>
      </a>
      <button
        onClick={onDelete}
        aria-label={`Delete ${s.name}`}
        className="rounded p-1.5 text-faint opacity-0 transition-opacity group-hover:opacity-100 hover:bg-danger-soft hover:text-danger focus-visible:opacity-100"
      >
        <Trash2 className="size-4" />
      </button>
    </li>
  );
}

function EmptyLibrary({ onCreate }) {
  const steps = [
    { icon: Plus, title: "Create a survey", text: "Name it after the space you're measuring." },
    { icon: Map, title: "Import the floor plan", text: "A PNG or JPG of the room or corridor." },
    { icon: CircuitBoard, title: "Place points and measure", text: "Click the plan where you stand, then record a reading." },
  ];
  return (
    <div className="rounded-[var(--radius-panel)] border border-dashed border-line-strong bg-surface px-8 py-10">
      <h2 className="text-[17px] font-semibold text-ink">No surveys yet</h2>
      <p className="mt-1 max-w-xl text-[14px] text-muted">Start your first survey. Until the ESP32 link is ready you can record clearly labelled demo readings to try the whole workflow.</p>
      <ol className="mt-6 grid max-w-3xl gap-5 sm:grid-cols-3">
        {steps.map((st, i) => (
          <li key={st.title} className="flex gap-3">
            <span className="num flex size-6 shrink-0 items-center justify-center rounded-full bg-teal-soft text-[12px] font-medium text-teal-strong">{i + 1}</span>
            <div>
              <div className="text-[14px] font-medium text-text">{st.title}</div>
              <div className="text-[13px] text-muted">{st.text}</div>
            </div>
          </li>
        ))}
      </ol>
      <div className="mt-7 flex items-center gap-4">
        <Button variant="primary" icon={Plus} onClick={onCreate}>
          New survey
        </Button>
        <span className="text-[13px] text-faint">
          Or load a sample survey: <code className="num rounded bg-panel px-1.5 py-0.5 text-[12px] text-muted">python -m app.seed_demo</code>
        </span>
      </div>
    </div>
  );
}
