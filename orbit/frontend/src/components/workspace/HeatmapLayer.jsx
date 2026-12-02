import { useEffect, useRef } from "react";
import { metricColor } from "../../lib/colormap.js";

/**
 * Paints an interpolated grid into a low-resolution canvas. The canvas is
 * stretched (with smoothing) over the floor-plan image inside the same
 * transformed stage, so it stays aligned at any zoom, pan or window size.
 */
export function HeatmapLayer({ grid, range, opacity }) {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current;
    if (!cv || !grid) return;
    cv.width = grid.cols;
    cv.height = grid.rows;
    const ctx = cv.getContext("2d");
    const img = ctx.createImageData(grid.cols, grid.rows);
    for (let i = 0; i < grid.values.length; i++) {
      const a = grid.alpha[i];
      const v = grid.values[i];
      if (!a || Number.isNaN(v)) continue;
      const [r, g, b] = metricColor(v, range);
      img.data[i * 4] = r;
      img.data[i * 4 + 1] = g;
      img.data[i * 4 + 2] = b;
      img.data[i * 4 + 3] = Math.round(a * opacity * 255);
    }
    ctx.putImageData(img, 0, 0);
  }, [grid, range, opacity]);

  if (!grid) return null;
  return <canvas ref={ref} className="pointer-events-none absolute inset-0 h-full w-full" style={{ imageRendering: "auto" }} aria-hidden />;
}
