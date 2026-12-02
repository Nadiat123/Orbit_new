import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import { useElementSize } from "../../hooks/useElementSize.js";
import { rgbCss, metricColor } from "../../lib/colormap.js";
import { fmtDistance } from "../../lib/format.js";
import { DEFAULT_VIEW, clampZoom, imagePixelDistance, isInsideImage, layoutFor, normToScreen, screenToNorm, zoomAt } from "../../lib/viewport.js";
import { HeatmapLayer } from "./HeatmapLayer.jsx";

const DRAG_THRESHOLD = 4;

/**
 * The floor plan with pan/zoom, point markers, calibration and heatmap overlay.
 *
 * Coordinate model: the image and heatmap live in a "stage" div sized at the
 * image's natural pixel dimensions and CSS-transformed to screen space. Markers
 * are drawn in screen space from normalized coordinates, so they stay a constant
 * size while remaining exactly aligned with the stage.
 */
export const FloorPlanCanvas = forwardRef(function FloorPlanCanvas(
  {
    floorplan,
    points,
    valueByPoint,
    selectedId,
    tool,
    showMarkers,
    grid,
    range,
    metric,
    heatmapOpacity,
    calibration,
    onAddPoint,
    onSelect,
    onCalibrate,
    onLeaveImage,
  },
  ref,
) {
  const [boxRef, size] = useElementSize();
  const [view, setView] = useState(DEFAULT_VIEW);
  const [imgState, setImgState] = useState("loading");
  const [hover, setHover] = useState(null); // normalized cursor position
  const [calibA, setCalibA] = useState(null);
  const [ruler, setRuler] = useState(null);
  const drag = useRef(null);
  const image = useMemo(() => ({ w: floorplan.width_px, h: floorplan.height_px }), [floorplan]);
  const ready = size.w > 0 && size.h > 0;
  const L = ready ? layoutFor(size, image, view) : null;
  const measuring = tool === "measure" && calibration?.meters_per_pixel > 0;
  const distance = measuring && ruler?.b
    ? fmtDistance(imagePixelDistance(ruler.a, ruler.b, image) * calibration.meters_per_pixel, calibration.unit)
    : null;

  useImperativeHandle(ref, () => ({
    zoomBy: (f) => setView((v) => zoomAt(v, size, image, f, size.w / 2, size.h / 2)),
    fit: () => setView(DEFAULT_VIEW),
    zoom: view.zoom,
  }));

  useEffect(() => setCalibA(null), [tool]);
  useEffect(() => setRuler(null), [tool, floorplan.url]);
  useEffect(() => setImgState("loading"), [floorplan.url]);

  // Wheel zoom needs a non-passive listener to prevent page scroll.
  useEffect(() => {
    const el = boxRef.current;
    if (!el || !ready) return;
    const onWheel = (e) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      const factor = Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0018));
      setView((v) => zoomAt(v, size, image, factor, e.clientX - r.left, e.clientY - r.top));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [boxRef, ready, size, image]);

  const local = (e) => {
    const r = boxRef.current.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };

  const onPointerDown = (e) => {
    if (e.button !== 0 && e.button !== 1) return;
    boxRef.current.setPointerCapture(e.pointerId);
    const [sx, sy] = local(e);
    drag.current = { sx, sy, panX: view.panX, panY: view.panY, moved: false };
  };

  const onPointerMove = (e) => {
    if (!L) return;
    const [sx, sy] = local(e);
    const [nx, ny] = screenToNorm(sx, sy, L);
    setHover(isInsideImage(nx, ny) ? { x: nx, y: ny } : null);
    const d = drag.current;
    if (!d) return;
    const dx = sx - d.sx;
    const dy = sy - d.sy;
    if (!d.moved && Math.hypot(dx, dy) > DRAG_THRESHOLD) d.moved = true;
    if (d.moved) setView((v) => ({ ...v, panX: d.panX + dx, panY: d.panY + dy }));
  };

  const onPointerUp = (e) => {
    const d = drag.current;
    drag.current = null;
    if (!d || d.moved || !L) return;
    const [sx, sy] = local(e);
    const [nx, ny] = screenToNorm(sx, sy, L);
    const inside = isInsideImage(nx, ny);
    if (tool === "add") {
      if (inside) onAddPoint(nx, ny);
      else onLeaveImage?.();
    } else if (tool === "measure") {
      if (!inside || !measuring || e.button !== 0 || imgState !== "ok") return;
      const point = { x: nx, y: ny };
      setRuler((current) => current && !current.b ? { ...current, b: point } : { a: point });
    } else if (tool === "calibrate") {
      if (!inside) return;
      if (!calibA) setCalibA({ x: nx, y: ny });
      else {
        onCalibrate(calibA, { x: nx, y: ny });
        setCalibA(null);
      }
    } else {
      onSelect(null);
    }
  };

  const markerDown = useCallback(
    (e, id) => {
      if (tool === "calibrate" || tool === "measure") return; // let endpoint clicks land on the plan
      e.stopPropagation();
      onSelect(id);
    },
    [tool, onSelect],
  );

  const cursor = drag.current?.moved ? "grabbing" : tool === "select" ? "grab" : "crosshair";

  return (
    <div
      ref={boxRef}
      className="relative h-full w-full touch-none overflow-hidden bg-canvas select-none"
      style={{ cursor }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerLeave={() => setHover(null)}
      onDoubleClick={(e) => {
        if (tool !== "select" || !L) return;
        const [sx, sy] = local(e);
        setView((v) => zoomAt(v, size, image, 1.6, sx, sy));
      }}
    >
      {L && (
        <div
          className="absolute top-0 left-0 origin-top-left bg-white shadow-[0_1px_3px_rgba(23,50,77,0.18),0_8px_28px_-8px_rgba(23,50,77,0.25)]"
          style={{ width: image.w, height: image.h, transform: `translate(${L.ox}px, ${L.oy}px) scale(${L.scale})` }}
        >
          <img
            src={floorplan.url}
            alt="Floor plan"
            draggable={false}
            className="absolute inset-0 h-full w-full"
            onLoad={() => setImgState("ok")}
            onError={() => setImgState("error")}
          />
          <HeatmapLayer grid={grid} range={range} opacity={heatmapOpacity} />
        </div>
      )}

      {imgState === "error" && (
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="rounded-[var(--radius-panel)] border border-[#f5c6cc] bg-danger-soft px-4 py-3 text-[14px] text-danger">
            The floor-plan file couldn't be loaded from the backend. Re-import it from the survey panel.
          </div>
        </div>
      )}

      {L && calibration && tool === "calibrate" && !calibA && (
        <CalibrationLine L={L} a={{ x: calibration.x1, y: calibration.y1 }} b={{ x: calibration.x2, y: calibration.y2 }} saved />
      )}
      {L && calibA && <CalibrationLine L={L} a={calibA} b={hover || calibA} />}

      {L && showMarkers && (
        <div className="pointer-events-none absolute inset-0">
          <SurveyPath points={points} L={L} />
          {points.map((p) => {
            const [x, y] = normToScreen(p.x, p.y, L);
            return (
              <Marker
                key={p.id}
                p={p}
                x={x}
                y={y}
                value={valueByPoint?.get(p.id)}
                range={range}
                metric={metric}
                selected={p.id === selectedId}
                onDown={markerDown}
              />
            );
          })}
        </div>
      )}

      {tool === "add" && hover && L && <GhostMarker L={L} hover={hover} />}

      {L && measuring && ruler && <CalibrationLine L={L} a={ruler.a} b={ruler.b || hover || ruler.a} saved={!!ruler.b} />}
      {measuring && (
        <div role="status" className="pointer-events-none absolute top-3 left-3 rounded-[4px] bg-white/95 px-3 py-1.5 text-[13px] text-ink shadow-sm">
          {distance ? <><span className="num font-semibold">{distance}</span> {" "}Click to start a new measurement.</>
            : ruler ? "Click the end point." : "Click the start point."}
        </div>
      )}

      <div className="num pointer-events-none absolute top-3 right-3 rounded-[4px] bg-white/85 px-2 py-0.5 text-[12px] text-muted shadow-sm">
        {hover ? `x ${hover.x.toFixed(3)}  y ${hover.y.toFixed(3)}` : "x —  y —"} · {Math.round(clampZoom(view.zoom) * 100)}%
      </div>
    </div>
  );
});


/** Survey sequence is the order of retained P labels; only measured points form the path.
 * The arrow is drawn at 75% of each segment so the destination point stays legible.
 * Existing point colors and heatmap styling are unchanged.
 */
function SurveyPath({ points, L }) {
  const measured = points
    .filter((p) => p.measurement_count > 0)
    .slice()
    .sort((a, b) => Number(a.label?.match(/\d+$/)?.[0] ?? 0) - Number(b.label?.match(/\d+$/)?.[0] ?? 0));
  if (measured.length < 2) return null;
  const segments = measured.slice(1).map((p, i) => {
    const [x1, y1] = normToScreen(measured[i].x, measured[i].y, L);
    const [x2, y2] = normToScreen(p.x, p.y, L);
    const dx = x2 - x1, dy = y2 - y1;
    const len = Math.hypot(dx, dy);
    if (len < 18) return null;
    const ux = dx / len, uy = dy / len;
    const tipX = x1 + dx * 0.72, tipY = y1 + dy * 0.72;
    const head = `${tipX},${tipY} ${tipX - ux * 11 - uy * 5},${tipY - uy * 11 + ux * 5} ${tipX - ux * 11 + uy * 5},${tipY - uy * 11 - ux * 5}`;
    return (
      <g key={`${measured[i].id}-${p.id}`}>
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="white" strokeWidth="5" opacity="0.9" />
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#2563eb" strokeWidth="2.4" />
        <polygon points={head} fill="#2563eb" stroke="white" strokeWidth="1" />
      </g>
    );
  });
  return <svg className="pointer-events-none absolute inset-0 h-full w-full overflow-visible" aria-hidden="true">{segments}</svg>;
}

function Marker({ p, x, y, value, range, metric, selected, onDown }) {
  const has = value != null;
  const fill = has ? rgbCss(metricColor(value, range)) : "#ffffff";
  const display = has ? value.toFixed(metric.digits) : null;
  const description = has ? `${display} ${metric.unit}` : `no ${metric.label.toLowerCase()} reading`;
  return (
    <div className="absolute" style={{ left: x, top: y }}>
      <button
        className={`pointer-events-auto absolute -top-[11px] -left-[11px] size-[22px] rounded-full border-2 transition-shadow ${
          selected ? "border-teal ring-4 ring-teal/30" : "border-ink"
        } shadow-[0_1px_3px_rgba(0,0,0,0.35)]`}
        style={{ background: fill }}
        onPointerDown={(e) => onDown(e, p.id)}
        aria-label={`Point ${p.label}, ${description}`}
        title={`${p.label} - ${description}`}
      >
        {!has && <span className="absolute inset-[5px] rounded-full bg-ink/15" />}
      </button>
      <div
        className={`pointer-events-none absolute top-[-9px] left-[15px] flex items-center gap-1 rounded-[4px] px-1.5 py-px text-[11.5px] leading-[16px] font-medium whitespace-nowrap shadow-[0_1px_2px_rgba(0,0,0,0.25)] ${
          selected ? "bg-teal text-white" : "bg-ink text-white"
        }`}
      >
        {p.label}
        {has && <span className="num font-normal opacity-85">{display}</span>}
      </div>
    </div>
  );
}

function GhostMarker({ L, hover }) {
  const [x, y] = normToScreen(hover.x, hover.y, L);
  return (
    <div className="pointer-events-none absolute" style={{ left: x, top: y }}>
      <span className="absolute -top-[11px] -left-[11px] size-[22px] rounded-full border-2 border-dashed border-teal bg-teal/15" />
    </div>
  );
}

function CalibrationLine({ L, a, b, saved }) {
  const [x1, y1] = normToScreen(a.x, a.y, L);
  const [x2, y2] = normToScreen(b.x, b.y, L);
  const stroke = saved ? "#3d48b8" : "#0f7d86";
  return (
    <svg className="pointer-events-none absolute inset-0 h-full w-full">
      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="white" strokeWidth="5" strokeLinecap="round" />
      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={stroke} strokeWidth="2" strokeDasharray={saved ? "0" : "6 4"} />
      {[
        [x1, y1],
        [x2, y2],
      ].map(([x, y], i) => (
        <circle key={i} cx={x} cy={y} r="5" fill="white" stroke={stroke} strokeWidth="2" />
      ))}
    </svg>
  );
}
