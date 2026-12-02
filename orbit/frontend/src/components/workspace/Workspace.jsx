import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/client.js";
import { navigate } from "../../hooks/useHashRoute.js";
import { HEATMAP_DEFAULTS, useHeatmap } from "../../hooks/useHeatmap.js";
import { useSurvey } from "../../hooks/useSurvey.js";
import { DataTable } from "../data/DataTable.jsx";
import { ErrorState, Spinner } from "../ui/Feedback.jsx";
import { ConfirmDialog } from "../ui/Modal.jsx";
import { useToast } from "../ui/Toast.jsx";
import { CalibrationDialog } from "./CalibrationDialog.jsx";
import { FloorPlanCanvas } from "./FloorPlanCanvas.jsx";
import { FloorPlanDropzone, validateImageFile } from "./FloorPlanDropzone.jsx";
import { HeatmapLegend } from "./HeatmapLegend.jsx";
import { PointPanel } from "./PointPanel.jsx";
import { SurveyPanel } from "./SurveyPanel.jsx";
import { SurveyModePanel } from "./SurveyModePanel.jsx";
import { ToolRail } from "./ToolRail.jsx";
import { TopBar } from "./TopBar.jsx";

function loadSettings(id) {
  try {
    const s = JSON.parse(localStorage.getItem(`orbit.heatmap.${id}`) || "null");
    return s ? { ...HEATMAP_DEFAULTS, ...s, range: { ...HEATMAP_DEFAULTS.range, ...s.range } } : HEATMAP_DEFAULTS;
  } catch {
    return HEATMAP_DEFAULTS;
  }
}

export function Workspace({ sessionId, tab }) {
  const toast = useToast();
  const survey = useSurvey(sessionId);
  const { session, setSession, points, setPoints, measurements, networks, refreshData } = survey;

  const [tool, setTool] = useState("select");
  const [selectedId, setSelectedId] = useState(null);
  const [showMarkers, setShowMarkers] = useState(true);
  const [metricKey, setMetricKey] = useState("rssi");
  const [settings, setSettingsState] = useState(() => loadSettings(sessionId));
  const [sendingToDevice, setSendingToDevice] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [calibSegment, setCalibSegment] = useState(null);
  const [calibState, setCalibState] = useState({ busy: false, error: null });
  const [upload, setUpload] = useState({ busy: false, error: null });
  const canvasRef = useRef(null);

  const setSettings = (s) => {
    setSettingsState(s);
    try {
      localStorage.setItem(`orbit.heatmap.${sessionId}`, JSON.stringify(s));
    } catch {
      /* storage unavailable: settings just won't persist */
    }
  };

  const fail = useCallback((e) => toast(e.message || String(e), "error"), [toast]);

  const heat = useHeatmap({ session, points, measurements, settings, metricKey });
  const selected = points.find((p) => p.id === selectedId) || null;
  const canMeasure = session?.calibration?.meters_per_pixel > 0;
  const mapTool = tool === "measure" && !canMeasure ? "select" : tool;

  useEffect(() => {
    if (tool === "measure" && !canMeasure) setTool("select");
  }, [tool, canMeasure]);

  // Handheld-created points/readings arrive without a laptop capture arm.
  // Refresh while this session is active on the handheld so heatmap updates.
  useEffect(() => {
    let cancelled = false;
    let timer;
    const tick = async () => {
      try {
        const current = await api.handheldStatus();
        if (!cancelled && current.session_id === sessionId) {
          await refreshData();
          await survey.refreshSession();
        }
      } catch { /* offline: retry */ }
    };
    tick();
    timer = window.setInterval(tick, 4000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [sessionId]);

  const sendToDevice = async () => {
    setSendingToDevice(true);
    try {
      await api.activateHandheldSurvey(sessionId);
      toast("Survey sent. If the handheld is starting up, wait for “Send survey from laptop” and send again.");
    } catch (e) { fail(e); }
    finally { setSendingToDevice(false); }
  };

  // --------------------------------------------------------------- actions

  const addPoint = async (x, y) => {
    try {
      const p = await api.addPoint(sessionId, x, y);
      setPoints((ps) => [...ps, p]);
      setSelectedId(p.id);
      survey.refreshSession().catch(() => {});
    } catch (e) {
      fail(e);
    }
  };

  const askDeletePoint = (p) =>
    setConfirm({
      title: `Delete ${p.label}?`,
      body: `${p.label} and its ${p.measurement_count} ${p.measurement_count === 1 ? "reading" : "readings"} will be removed. Its label won't be reused.`,
      label: "Delete point",
      run: async () => {
        await api.deletePoint(sessionId, p.id);
        setSelectedId(null);
        await refreshData();
        toast(`Deleted ${p.label}`);
      },
    });

  const askDeleteMeasurement = (m) =>
    setConfirm({
      title: "Delete reading?",
      body: `The ${m.rssi_dbm.toFixed(1)} dBm reading of ${m.ssid || m.bssid} at ${m.point_label} will be removed.`,
      label: "Delete reading",
      run: async () => {
        await api.deleteMeasurement(sessionId, m.measurement_id);
        await refreshData();
        toast("Reading deleted");
      },
    });

  const runConfirm = async () => {
    setConfirm((c) => ({ ...c, busy: true }));
    try {
      await confirm.run();
      setConfirm(null);
    } catch (e) {
      fail(e);
      setConfirm((c) => c && { ...c, busy: false });
    }
  };

  const uploadFloorplan = async (file, confirmReplace = false) => {
    if (!session.floorplan && !session.survey_mode) return;
    const err = validateImageFile(file);
    if (err) {
      setUpload({ busy: false, error: err });
      if (session.floorplan) toast(err, "error");
      return;
    }
    setUpload({ busy: true, error: null });
    try {
      setSession(await api.uploadFloorplan(sessionId, file, confirmReplace));
      setUpload({ busy: false, error: null });
      canvasRef.current?.fit();
      toast(session.floorplan ? "Floor plan replaced. Map scale was cleared." : "Floor plan imported");
    } catch (e) {
      setUpload({ busy: false, error: e.message });
      if (e.code === "floorplan_has_points") {
        setConfirm({
          title: "Replace floor plan?",
          body: `${points.length} points are positioned on the current plan. They keep their relative positions (0–1), so they'll only line up if the new image shows the same area with the same framing. The map scale will be cleared.`,
          label: "Replace image",
          danger: false,
          run: () => uploadFloorplan(file, true),
        });
      } else if (session.floorplan) fail(e);
    }
  };

  const saveCalibration = async ({ distance, unit }) => {
    setCalibState({ busy: true, error: null });
    try {
      const { a, b } = calibSegment;
      setSession(await api.setCalibration(sessionId, { x1: a.x, y1: a.y, x2: b.x, y2: b.y, distance, unit }));
      setCalibSegment(null);
      setCalibState({ busy: false, error: null });
      setTool("select");
      toast("Map scale saved");
    } catch (e) {
      setCalibState({ busy: false, error: e.message });
    }
  };

  const pickNetwork = async (n) => {
    const passive = session.survey_mode === "passive";
    if (passive && !n) {
      setSettings({ ...settings, passiveApView: "strongest" });
      return;
    }
    try {
      setSession(await api.updateSession(sessionId, { target_ssid: n.ssid, target_bssid: n.bssid }));
      if (passive) setSettings({ ...settings, passiveApView: "single" });
    } catch (e) {
      fail(e);
    }
  };

  const rename = async (name) => {
    try {
      setSession(await api.updateSession(sessionId, { name }));
    } catch (e) {
      fail(e);
    }
  };

  // --------------------------------------------------------------- keyboard

  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest("input, textarea, select, [role=dialog]") || e.metaKey || e.ctrlKey || e.altKey) return;
      if (tab !== "map" || !session?.floorplan) return;
      const k = e.key.toLowerCase();
      if (k === "v") setTool("select");
      else if (k === "a") setTool("add");
      else if (k === "c") setTool("calibrate");
      else if (k === "m" && canMeasure) setTool("measure");
      else if (k === "escape") {
        if (tool !== "select") setTool("select");
        else setSelectedId(null);
      } else if ((k === "delete" || k === "backspace") && selected) askDeletePoint(selected);
      else if (k === "+" || k === "=") canvasRef.current?.zoomBy(1.35);
      else if (k === "-") canvasRef.current?.zoomBy(1 / 1.35);
      else if (k === "0") canvasRef.current?.fit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // --------------------------------------------------------------- render

  if (survey.loading && !session)
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner label="Opening survey…" />
      </div>
    );
  if (survey.error && !session)
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4">
        <ErrorState error={survey.error} onRetry={survey.load} />
        <a href="#/" className="text-[13.5px] text-teal-strong hover:underline">
          Back to surveys
        </a>
      </div>
    );

  const fp = session.floorplan;
  const modePanel = <SurveyModePanel session={session} unavailable={upload.busy} onSave={async (data) => {
    try {
      setSession(await api.setSurveyMode(sessionId, data));
    } catch (error) {
      fail(error);
    }
  }} />;

  return (
    <div className="flex h-full flex-col">
      <TopBar session={session} networks={networks} strongestAp={heat.apView.strongest} tab={tab} onRename={rename} onPickNetwork={pickNetwork} onSendToDevice={sendToDevice} sendingToDevice={sendingToDevice} />

      {tab === "data" ? (
        <div className="min-h-0 flex-1">
          <DataTable
            apView={heat.apView}
            pointSources={heat.sources}
            points={points}
            measurements={measurements}
            networks={networks}
            range={settings.range}
            onOpenPoint={(id) => {
              setSelectedId(id);
              navigate(`/survey/${sessionId}`);
            }}
          />
        </div>
      ) : !fp ? (
        <div className="flex min-h-0 flex-1">
          <div className="min-w-0 flex-1">
            <FloorPlanDropzone onFile={(f) => uploadFloorplan(f)} busy={upload.busy} error={upload.error} disabled={!session.survey_mode} />
          </div>
          <aside className="w-[340px] shrink-0 overflow-y-auto border-l border-line bg-surface">{modePanel}</aside>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1">
          <ToolRail
            tool={mapTool}
            setTool={setTool}
            canMeasure={canMeasure}
            canvasRef={canvasRef}
            showMarkers={showMarkers}
            setShowMarkers={setShowMarkers}
            heatmapOn={settings.enabled}
            setHeatmapOn={(v) => setSettings({ ...settings, enabled: v })}
          />
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="relative min-h-0 flex-1">
            <FloorPlanCanvas
              ref={canvasRef}
              floorplan={fp}
              points={points}
              valueByPoint={heat.valueByPoint}
              selectedId={selectedId}
              tool={mapTool}
              showMarkers={showMarkers}
              grid={settings.enabled ? heat.grid : null}
              range={heat.range}
              metric={heat.metric}
              heatmapOpacity={settings.opacity}
              calibration={session.calibration}
              onAddPoint={addPoint}
              onSelect={setSelectedId}
              onCalibrate={(a, b) => setCalibSegment({ a, b })}
            />
            </div>
            {settings.enabled && <HeatmapLegend settings={settings} onChange={setSettings} onMetricChange={setMetricKey} heat={heat} calibrated={!!session.calibration} />}
          </div>
          <aside className="flex w-[340px] shrink-0 flex-col border-l border-line bg-surface">
            {modePanel}
            <div className="min-h-0 flex-1">
            {selected ? (
              <PointPanel
                session={session}
                point={selected}
                measurements={measurements}
                range={settings.range}
                apView={heat.apView}
                sources={heat.sources}
                onDeletePoint={() => askDeletePoint(selected)}
                onDeleteMeasurement={askDeleteMeasurement}
                onClose={() => setSelectedId(null)}
              />
            ) : (
              <SurveyPanel
                session={session}
                points={points}
                valueByPoint={heat.valueByPoint}
                range={heat.range}
                metric={heat.metric}
                tool={mapTool}
                onSelect={setSelectedId}
                onStartCalibrate={() => setTool("calibrate")}
                onClearCalibration={async () => {
                  try {
                    setSession(await api.clearCalibration(sessionId));
                  } catch (e) {
                    fail(e);
                  }
                }}
                onReplaceFloorplan={(f) => uploadFloorplan(f)}
              />
            )}
            </div>
          </aside>
        </div>
      )}

      <CalibrationDialog
        segment={calibSegment}
        image={fp ? { w: fp.width_px, h: fp.height_px } : { w: 1, h: 1 }}
        busy={calibState.busy}
        error={calibState.error}
        onSave={saveCalibration}
        onCancel={() => {
          setCalibSegment(null);
          setCalibState({ busy: false, error: null });
        }}
      />
      <ConfirmDialog
        open={!!confirm}
        title={confirm?.title}
        body={confirm?.body}
        confirmLabel={confirm?.label}
        danger={confirm?.danger !== false}
        busy={confirm?.busy}
        onConfirm={runConfirm}
        onCancel={() => setConfirm(null)}
      />
    </div>
  );
}
