# ORBIT — Wi-Fi survey & heatmap (laptop app)

Laptop application for the ORBIT capstone: import a floor plan, place survey
points, record RSSI readings, and view per-access-point signal coverage.

- **Frontend:** React 18 + Vite + Tailwind CSS 4 (`frontend/`)
- **Backend:** Python FastAPI + SQLite via SQLModel (`backend/`)
- **Device link:** HTTP/JSON contract for the ESP32 handheld — implemented and
  tested with simulated requests, **not yet tested with hardware**.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and
[`docs/INGESTION_CONTRACT.md`](docs/INGESTION_CONTRACT.md).

---

## What works today vs. what's waiting

| Area | Status |
|---|---|
| Survey library: create, open, rename, delete; persisted in SQLite | ✅ Working |
| Floor-plan import (PNG/JPG, validated server-side), stored on disk, survives reload/restart | ✅ Working |
| Point placement, stable labels (P01…), normalized 0–1 coords, select/delete with confirm | ✅ Working |
| Pan (drag), zoom (wheel / buttons / keys), fit; markers stay aligned on resize & zoom | ✅ Working (browser-verified) |
| Two-click map calibration (m / ft), stored per survey, optional | ✅ Working |
| **Demo readings** (synthetic path-loss model, labelled *Demo* everywhere) | ✅ Working — **mock data** |
| IDW heatmap per BSSID, limited radius + fade, legend, adjustable range/radius/opacity | ✅ Working |
| Data table (readings + points), sort/filter; CSV export | ✅ Working |
| `POST /api/measurements` with validation, idempotent retries, atomic batches | ✅ Working (tested with simulated requests) |
| "Wait for device reading" capture contract (arm → device answers → fulfilled/expired) | ✅ Working (tested with simulated requests) |
| ESP32 actually sending over Wi-Fi | ⏳ Not built / not tested |
| Nextion touch point selection (`assignment: {x, y}` is ready on the API) | ⏳ Waiting for hardware |
| Noise floor / SNR | ⚠️ Stored if sent, always shown as **Provisional**; never computed or used in the heatmap |
| 5 GHz, RX/TX rate, throughput, channel width | ❌ Not implemented on purpose (Pi-only / pending confirmation). Unknown fields are rejected. |

---

## Prerequisites (Windows)

- **Python 3.10+** — `py --version`
- **Node.js 22 LTS** (Vite 8 needs Node 20.19+ or 22.12+) — `node --version`
- Chrome or Edge

## First-time setup (PowerShell)

```powershell
# from the repo root
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
cd ..\frontend
npm install
```

## Run (two PowerShell windows)

**Window 1 — backend**

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```

API docs: <http://127.0.0.1:8000/docs>. The database is created automatically at
`backend\data\orbit.db`; floor plans go in `backend\data\floorplans\`.

**Window 2 — frontend**

```powershell
cd frontend
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to port 8000.

### Optional: load a sample survey (opt-in)

```powershell
cd backend
python -m app.seed_demo                                         # adds "[DEMO] Engineering Block · Level 2"
python -m app.seed_demo --floorplan-only ..\examples\sample_floorplan.png   # just the sample image
```

Seeded readings are synthetic (`source=demo`, `DEMO-` SSIDs, `02:0D:E0:…` BSSIDs).
Nothing is ever seeded automatically. To start over, stop the backend and delete
`backend\data\`.

### Tests

```powershell
cd backend;  python -m pytest -q      # 24 API/ingestion tests
cd frontend; npm test                 # viewport, IDW, colour scale, aggregation
```

---

## Using the app

| Key | Action |
|---|---|
| `V` | Select / pan tool |
| `A` | Add-point tool (click the plan) |
| `C` | Calibrate tool (click two ends of a known length) |
| `+` / `-` / `0` | Zoom in / out / fit |
| `Delete` | Delete selected point (asks first) |
| `Esc` | Back to select, then deselect |

Drag anywhere to pan; scroll to zoom around the cursor; double-click to zoom in.

**Heatmap rules** (see *Heatmap settings* under the map):

- Drawn for **one BSSID** (choose it in the top-right menu). Two APs sharing an
  SSID are never mixed.
- *Readings used* — **Auto** uses device readings if this AP has any, otherwise
  demo. Mixing both requires choosing **All** and shows a warning.
- *Value per point* — **Latest reading**, or **Power mean**: dBm → mW, weighted
  by `rssi_sample_count`, averaged, back to dBm.
- Inverse-distance weighting (power 2) inside an influence radius (8 m if
  calibrated, else 20 % of the plan diagonal), fading to transparent at the
  edge. Nothing is drawn beyond the radius, and nothing is interpolated until
  **3 points** have readings — with 1–2 points, only the markers show values.

---

## 2–3 minute demo script

1. **Library (15 s).** Open <http://localhost:5173>. "Surveys are stored locally in SQLite." Click **New survey**, name it *Room 2.01 walk*, **Create survey**.
2. **Floor plan (15 s).** Drop `examples\sample_floorplan.png`. Press **F5** — the plan is still there.
3. **Points + demo readings (45 s).** Press **A**, click the plan at P01. In the panel, click **Record demo reading** (point out the amber *Demo* label). Add P02 → the strip says *2 of 3 points measured* and no coverage is drawn. Add 4–6 more points with demo readings; the heatmap appears.
4. **Heatmap honesty (30 s).** Open **Heatmap settings**: change the radius and the weak/strong ends; note blank areas far from points. Open the access-point menu: two APs share `DEMO-ORBIT-Lab`, and switching BSSID redraws a different map.
5. **Calibration (15 s).** Press **C**, click both ends of the 5 m scale bar, enter `5` m. The radius is now in metres and the point panel shows real positions.
6. **Device path (40 s).** Select a point → **Wait for device reading**. In a third PowerShell window: `.\examples\send_test_reading.ps1 -Rssi -58`. The app shows *Device reading received*; the reading is badged *Device*, provisional SNR (if sent) is flagged. Run the script with a stale capture or after **Stop waiting** to show the 409 rejection. Say clearly: "this simulates the ESP32 over HTTP; the real Wi-Fi link is our next task."
7. **Data (15 s).** Open **Data**: sort by RSSI, filter by point/AP/source, **CSV** export.
8. **Persistence (10 s).** Stop and restart uvicorn, reopen the survey — map, points and readings are intact.

---

## Simulating the device (PowerShell)

```powershell
# 1. In the app: select a point, click "Wait for device reading"
# 2. Then:
.\examples\send_test_reading.ps1
# or send to a specific point without arming:
.\examples\send_test_reading.ps1 -SessionId ses_xxxxxxxx -PointLabel P03 -Rssi -67
```

Raw request (PowerShell):

```powershell
$body = Get-Content .\examples\esp32_payload_example.json -Raw
$body = $body -replace 'REPLACE_WITH_SESSION_ID','ses_xxxx' -replace 'REPLACE_WITH_CAPTURE_ID','cap_xxxx'
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/measurements -ContentType application/json -Body $body
```

For hardware later: run the backend with `--host 0.0.0.0`, allow Python through
the Windows firewall, and put both devices on a network that permits
client-to-client traffic (a phone hotspot is the easiest). See
`examples/esp32_http_post_sketch.ino` for an **untested** firmware reference.

---

## Project layout

```
backend/
  app/main.py              FastAPI app, CORS (local dev origins only)
  app/models.py            SurveySession, SurveyPoint, Measurement, CaptureRequest
  app/schemas.py           request/response validation (incl. device payload)
  app/routers/             sessions (+floor plan, calibration, networks, CSV), points, measurements, captures
  app/services/ingest.py   the single ingestion path (device, manual, demo)
  app/services/demo.py     synthetic demo reading generator
  app/seed_demo.py         opt-in sample survey
  tests/                   pytest suite
frontend/
  src/lib/                 viewport maths, IDW, colour scale, aggregation (+ tests)
  src/api/client.js        all HTTP calls
  src/hooks/               survey data, heatmap, capture polling, routing
  src/components/          library/, workspace/, data/, ui/
docs/                      architecture, ingestion contract
examples/                  sample floor plan, payloads, PowerShell/curl scripts, ESP32 sketch
```

## Notes & known limits

- **CORS** allows only the local Vite origins (`ORBIT_CORS_ORIGINS` to change). There is no authentication: run it on a trusted network only.
- **Schema changes:** tables are created with `create_all`; adding a column to an existing database needs an `ALTER TABLE` or deleting `backend\data\orbit.db`.
- Replacing a floor plan keeps points' 0–1 positions (they line up only if the new image has the same framing) and clears calibration. The app asks before doing it.
- A point with readings can't be moved via the API (its readings were taken at that spot).
- Tested in headless Chromium on Linux; Windows-specific commands above are written for PowerShell but were not executed on a Windows machine.
