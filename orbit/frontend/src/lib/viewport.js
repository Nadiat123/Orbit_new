// Pure geometry for the floor-plan canvas.
//
// Points are stored as normalized coordinates (0–1 of image width/height), so
// they are independent of window size, zoom and pan. Everything on screen is
// derived from three things: the container size, the image's natural size and
// the view state { zoom, panX, panY }.

export const MIN_ZOOM = 0.5;
export const MAX_ZOOM = 8;

export const DEFAULT_VIEW = { zoom: 1, panX: 0, panY: 0 };

/** Scale at which the whole image fits the container without distortion. */
export function fitScale(container, image, padding = 24) {
  const w = Math.max(container.w - padding * 2, 1);
  const h = Math.max(container.h - padding * 2, 1);
  return Math.min(w / image.w, h / image.h);
}

/** Screen-space layout of the image: top-left offset and pixels-per-image-pixel. */
export function layoutFor(container, image, view = DEFAULT_VIEW, padding = 24) {
  const scale = fitScale(container, image, padding) * view.zoom;
  const ox = (container.w - image.w * scale) / 2 + view.panX;
  const oy = (container.h - image.h * scale) / 2 + view.panY;
  return { scale, ox, oy, iw: image.w, ih: image.h, cw: container.w, ch: container.h };
}

export function normToScreen(nx, ny, L) {
  return [L.ox + nx * L.iw * L.scale, L.oy + ny * L.ih * L.scale];
}

export function screenToNorm(sx, sy, L) {
  return [(sx - L.ox) / (L.iw * L.scale), (sy - L.oy) / (L.ih * L.scale)];
}

export function isInsideImage(nx, ny) {
  return nx >= 0 && nx <= 1 && ny >= 0 && ny <= 1;
}

export const clampZoom = (z) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z));

/** Zoom by `factor` keeping the image point under (sx, sy) fixed on screen. */
export function zoomAt(view, container, image, factor, sx, sy, padding = 24) {
  const L = layoutFor(container, image, view, padding);
  const [nx, ny] = screenToNorm(sx, sy, L);
  const zoom = clampZoom(view.zoom * factor);
  const scale = fitScale(container, image, padding) * zoom;
  const ox = sx - nx * image.w * scale;
  const oy = sy - ny * image.h * scale;
  return {
    zoom,
    panX: ox - (container.w - image.w * scale) / 2,
    panY: oy - (container.h - image.h * scale) / 2,
  };
}

/** Distance between two normalized points, in image pixels. */
export function imagePixelDistance(a, b, image) {
  return Math.hypot((b.x - a.x) * image.w, (b.y - a.y) * image.h);
}
