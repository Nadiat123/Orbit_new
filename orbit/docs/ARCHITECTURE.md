# ORBIT architecture

```
┌──────────────────────────── Laptop (Windows) ────────────────────────────┐
│                                                                          │
│  Browser (Chrome / Edge)                FastAPI  :8000                   │
│  ┌───────────────────────┐   /api/*    ┌──────────────────────────────┐  │
│  │ React + Vite  :5173   │ ──proxy───► │ routers/  sessions, points,  │  │
│  │                       │             │           measurements,      │  │
│  │ Library · Workspace   │ ◄── JSON ── │           captures           │  │
│  │ Map canvas (pan/zoom) │             │ services/ ingest (one path   │  │
│  │ IDW heatmap (canvas)  │             │           for device, demo,  │  │
│  │ Data table · CSV      │             │           manual), demo gen  │  │
│  └───────────────────────┘             └──────────┬───────────────────┘  │
│                                                   │ SQLModel             │
│                                        ┌──────────▼───────────┐          │
│                                        │ SQLite  data/orbit.db │          │
│                                        │ data/floorplans/*.png │          │
│                                        └──────────────────────┘          │
└───────────────────────────────▲──────────────────────────────────────────┘
                                │  HTTP/JSON over Wi-Fi  (NOT YET BUILT/TESTED)
                                │  GET  /api/device/pending-capture
                                │  POST /api/measurements
                     ┌──────────┴───────────┐
                     │ ESP32 handheld        │  2.4 GHz scan, RSSI averaging
                     │ + Nextion 320×240     │  (touch / UART not working yet)
                     └──────────────────────┘
```

## Data model

```
survey_session 1───* survey_point 1───* measurement
      │                    │
      └──────* capture_request *──┘      ("point awaiting measurement")
```

| Table | Owns |
|---|---|
| `survey_session` | name, target SSID/BSSID, floor-plan file + pixel size, calibration (two normalized points, real distance, metres/pixel), next point number |
| `survey_point` | stable label (P01…, never reused), **normalized x/y (0–1)**, created_by (laptop/device) |
| `measurement` | `measurement_id` (PK + idempotency key), session/point FKs, timestamp + source of the timestamp, `source` (demo/device/manual), RF fields, provisional noise/SNR, payload fingerprint |
| `capture_request` | pending/fulfilled/cancelled/expired state for one point |

Coordinates live only on the point; measurements never duplicate them. The API
returns a flattened measurement (with `point_label`, `x_coordinate`,
`y_coordinate`) for convenience. Foreign keys are enforced (`PRAGMA
foreign_keys=ON`) and deletes cascade.

## Key decisions

- **One ingestion path.** Demo readings go through the same `ingest()` as device
  readings, so the demo exercises the real validation and storage. Demo rows are
  marked `source="demo"`, use `DEMO-` SSIDs and locally-administered BSSIDs
  (`02:0D:E0:…`), and never get noise/SNR values.
- **No guessing.** The server never picks a point for a reading. Readings must
  name a capture, a point, or coordinates; anything inconsistent is rejected.
- **Normalized coordinates + one transform.** The floor plan and heatmap canvas
  share a CSS-transformed "stage" at the image's native pixel size; markers are
  positioned from the same layout maths (`lib/viewport.js`). Verified in a
  browser to stay within 0.02 px of their true position across zoom, pan and
  window resize.
- **Heatmap per BSSID.** An SSID can be served by several APs; mixing them would
  produce a misleading map. The heatmap only uses readings for the selected BSSID,
  and by default only real readings if any exist ("Auto"), otherwise demo.
- **Honest interpolation.** IDW (power 2) in image-pixel space with a limited
  radius and a confidence fade; nothing is drawn beyond the radius, and nothing
  is interpolated with fewer than 3 measured points (`lib/idw.js`, unit-tested).
- **Aggregation.** A point's value is either its latest reading or a power-domain
  mean (dBm → mW, weighted by `rssi_sample_count`, → dBm). See `lib/aggregate.js`.

## Where to change things

| Task | File |
|---|---|
| Add a confirmed RF field (e.g. `channel_width_mhz`) | `backend/app/models.py` (column), `schemas.py` (`Reading`, `MeasurementOut`), `services/ingest.py` (copy + fingerprint), `routers/sessions.py` (CSV), UI `PointPanel.jsx` / `DataTable.jsx`. SQLite won't add columns to an existing DB automatically — delete `data/orbit.db` or add an `ALTER TABLE`. |
| Change heatmap maths | `frontend/src/lib/idw.js` (+ `lib.test.js`) |
| Change colour scale | `frontend/src/lib/colormap.js` |
| Firmware payload rules | `docs/INGESTION_CONTRACT.md`, `backend/app/schemas.py` |
