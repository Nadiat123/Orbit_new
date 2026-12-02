import { ImageUp, MapPinPlus, MousePointer2, Ruler, RulerDimensionLine } from "lucide-react";
import { useRef } from "react";
import { rgbCss, metricColor } from "../../lib/colormap.js";
import { Button } from "../ui/Button.jsx";

const TOOL_HINT = {
  select: { icon: MousePointer2, text: "Click a point to inspect it. Drag to pan, scroll to zoom." },
  add: { icon: MapPinPlus, text: "Click the plan where you're standing to add a point." },
  calibrate: { icon: Ruler, text: "Click both ends of something whose real length you know." },
  measure: { icon: RulerDimensionLine, text: "Drag to pan or scroll to zoom while measuring." },
};

export function SurveyPanel({ session, points, valueByPoint, range, metric, tool, onSelect, onStartCalibrate, onClearCalibration, onReplaceFloorplan }) {
  const fileRef = useRef(null);
  const hint = TOOL_HINT[tool];
  const cal = session.calibration;
  const fp = session.floorplan;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-start gap-2.5 border-b border-line bg-panel/60 px-4 py-3 text-[13px] text-muted">
        <hint.icon className="mt-0.5 size-4 shrink-0 text-teal" />
        {hint.text}
      </div>

      <div className="flex-1 overflow-y-auto">
        <section className="border-b border-line px-4 py-3.5">
          <div className="mb-2 flex items-baseline justify-between">
            <h3 className="text-[13px] font-semibold text-ink">Points</h3>
            <span className="text-[12px] text-faint">{points.length} placed</span>
          </div>
          {points.length === 0 ? (
            <p className="text-[13px] text-muted">No points yet. Pick the add-point tool (A) and click the plan.</p>
          ) : (
            <ul className="-mx-1.5">
              {points.map((p) => {
                const v = valueByPoint.get(p.id);
                return (
                  <li key={p.id}>
                    <button onClick={() => onSelect(p.id)} className="flex w-full items-center gap-2.5 rounded-[5px] px-1.5 py-1.5 text-left hover:bg-panel">
                      <span
                        className="size-3 shrink-0 rounded-full border border-ink/60"
                        style={{ background: v != null ? rgbCss(metricColor(v, range)) : "white" }}
                      />
                      <span className="w-10 text-[13.5px] font-medium text-text">{p.label}</span>
                      <span className="flex-1 text-[12.5px] text-faint">
                        {p.measurement_count} {p.measurement_count === 1 ? "reading" : "readings"}
                      </span>
                      <span className="num text-[12.5px] text-text">{v != null ? `${v.toFixed(metric.digits)} ${metric.unit}` : "—"}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="border-b border-line px-4 py-3.5">
          <h3 className="text-[13px] font-semibold text-ink">Map scale</h3>
          {cal ? (
            <>
              <p className="mt-1 text-[13px] text-muted">
                {cal.distance} {cal.unit} reference line · <span className="num text-text">{(cal.meters_per_pixel * 100).toFixed(2)} cm</span> per pixel
              </p>
              <p className="num mt-0.5 text-[12px] text-faint">
                Plan is {(fp.width_px * cal.meters_per_pixel).toFixed(1)} × {(fp.height_px * cal.meters_per_pixel).toFixed(1)} m
              </p>
              <div className="mt-2 flex gap-2">
                <Button size="sm" icon={Ruler} onClick={onStartCalibrate}>
                  Recalibrate
                </Button>
                <Button size="sm" variant="ghost" onClick={onClearCalibration}>
                  Clear
                </Button>
              </div>
            </>
          ) : (
            <>
              <p className="mt-1 text-[13px] text-muted">Optional. Calibrating lets you set the heatmap radius in metres and see point positions in real units.</p>
              <Button size="sm" icon={Ruler} className="mt-2" onClick={onStartCalibrate}>
                Calibrate
              </Button>
            </>
          )}
        </section>

        <section className="border-b border-line px-4 py-3.5">
          <h3 className="text-[13px] font-semibold text-ink">Floor plan</h3>
          <p className="mt-1 truncate text-[13px] text-muted" title={fp.original_name}>
            {fp.original_name}
          </p>
          <p className="num text-[12px] text-faint">
            {fp.width_px} × {fp.height_px} px
          </p>
          <Button size="sm" icon={ImageUp} className="mt-2" onClick={() => fileRef.current?.click()}>
            Replace image
          </Button>
          <input
            ref={fileRef}
            type="file"
            hidden
            accept=".png,.jpg,.jpeg,image/png,image/jpeg"
            onChange={(e) => {
              onReplaceFloorplan(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </section>

      </div>
    </div>
  );
}
