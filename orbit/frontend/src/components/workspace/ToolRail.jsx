import { Flame, Maximize, MapPin, MapPinPlus, MousePointer2, Ruler, RulerDimensionLine, ZoomIn, ZoomOut } from "lucide-react";
import { IconButton } from "../ui/Button.jsx";

export function ToolRail({ tool, setTool, canvasRef, showMarkers, setShowMarkers, heatmapOn, setHeatmapOn, disabled, canMeasure }) {
  return (
    <nav className="flex w-[52px] shrink-0 flex-col items-center gap-1 border-r border-line bg-surface py-2.5" aria-label="Map tools">
      <IconButton icon={MousePointer2} label="Select and pan (V)" active={tool === "select"} onClick={() => setTool("select")} disabled={disabled} />
      <IconButton icon={MapPinPlus} label="Add point (A)" active={tool === "add"} onClick={() => setTool("add")} disabled={disabled} />
      <IconButton icon={Ruler} label="Calibrate scale (C)" active={tool === "calibrate"} onClick={() => setTool("calibrate")} disabled={disabled} />
      <IconButton
        icon={RulerDimensionLine}
        label={canMeasure ? "Measure distance (M)" : "Measure distance (calibrate scale first)"}
        active={tool === "measure"}
        onClick={() => setTool("measure")}
        disabled={disabled || !canMeasure}
      />
      <div className="my-1.5 h-px w-7 bg-line" />
      <IconButton icon={ZoomIn} label="Zoom in (+)" onClick={() => canvasRef.current?.zoomBy(1.35)} disabled={disabled} />
      <IconButton icon={ZoomOut} label="Zoom out (−)" onClick={() => canvasRef.current?.zoomBy(1 / 1.35)} disabled={disabled} />
      <IconButton icon={Maximize} label="Fit to window (0)" onClick={() => canvasRef.current?.fit()} disabled={disabled} />
      <div className="my-1.5 h-px w-7 bg-line" />
      <IconButton icon={MapPin} label={showMarkers ? "Hide point markers" : "Show point markers"} active={showMarkers} onClick={() => setShowMarkers(!showMarkers)} disabled={disabled} />
      <IconButton icon={Flame} label={heatmapOn ? "Hide heatmap" : "Show heatmap"} active={heatmapOn} onClick={() => setHeatmapOn(!heatmapOn)} disabled={disabled} />
    </nav>
  );
}
