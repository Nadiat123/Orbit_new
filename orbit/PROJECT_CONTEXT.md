# ORBIT project context

ORBIT is a university capstone for indoor Wi-Fi surveying and RSSI heatmap visualization. The handheld prototype submission is November 26, 2026.

## Current setup

| Component | Source and operation |
| --- | --- |
| Browser | React + Vite in `frontend/`. Run `npm run dev` there and open `http://localhost:5173`. Vite proxies `/api` to `http://127.0.0.1:8001` by default. |
| Backend | FastAPI + SQLModel + SQLite in `backend/`. From that directory, run `python -m uvicorn app.main:app --host 0.0.0.0 --port 8001` for the handheld workflow. The handheld reaches the laptop API on the local network. |
| Handheld | ESP32-C5 with ILI9488 480 × 320 TFT and XPT2046 touch controller. From `firmware/`, run `python -m mpremote connect COM10 run main.py`. The directory also contains `main_WORKING_RF.py`. |
| Storage | Backend defaults to `backend/data/orbit.db` and stores uploaded images under `backend/data/floorplans/`. `ORBIT_DATA_DIR` and `ORBIT_DB_PATH` can override the defaults. |

The existing README and backend docs include older port 8000 examples. Use port 8001 for the current prototype.

## Survey flow and source map

1. **Prepare the survey.** The browser workspace in `frontend/src/components/workspace/` imports the floor plan, sets scale from two marked locations and a known distance, and activates the survey for the handheld. `backend/app/routers/sessions.py` stores the floor plan and derives meters per image pixel. Survey points use normalized floor-plan coordinates.
2. **Sync and display.** `backend/app/routers/handheld.py` serves active survey metadata, points, and the little-endian 480 x 280 RGB565 map at `GET /api/device/survey/floorplan.compact.rgb565`. The original endpoint still serves 480 x 300 maps. `firmware/main.py` caches the compact map in RAM and places it below a 20-pixel survey header and above a 20-pixel status bar. After each handheld startup, wait for **Send survey from laptop**, then click **Send to device** in the browser. Once a survey is loaded, a Wi-Fi reconnect reuses the background while the session and floor-plan revision match. A failed map transfer leaves the previous map intact. Unsent captures can retry from RAM until the device restarts. The touchscreen selects locations, and the device draws numbered point labels and arrows between measured points.
3. **Capture and save.** The firmware runs three real Wi-Fi scan passes across 2.4 GHz and 5 GHz and averages observed RSSI values per BSSID. It sends each BSSID's sample count with the reading. `POST /api/measurements` accepts schema version 1 and either an existing point ID or normalized coordinates that create a point. `backend/app/services/ingest.py` resolves the assignment, handles repeat measurement IDs, and persists readings to SQLite.
4. **Visualize.** The browser refreshes survey data while the workspace's survey is active on the handheld. `frontend/src/hooks/useHeatmap.js` and `frontend/src/lib/` map RSSI by default and let the user switch to estimated SNR, download, or upload. Passive RF maps default to the strongest AP at each point and can be switched to one selected BSSID. Active throughput maps use captured link-test values for each point. Inverse-distance weighting draws an overlay once at least three points have a value for the selected metric. The default uses the latest reading at each point. An optional sample-weighted power mean aggregates repeated readings at a point.

## Survey modes

For a new laptop survey, save its mode in the right sidebar before importing the floor plan. Importing locks the mode and any selected SSID. Existing surveys retain their legacy capture behavior.

- Active lists the laptop's saved Windows Wi-Fi names. Choose the network already configured on the ESP32. The handheld records scan RSSI for that SSID. For Active RSSI and SNR, the dashboard uses the strongest AP observed in each point's latest capture on the survey SSID. Adding points elsewhere leaves those choices unaffected. Active link measurements between the ESP32 and laptop include 128 KiB HTTP download and upload throughput, UDP round-trip latency, RTT variation, and missing UDP replies on port 8002. If UDP returns no replies, ORBIT uses HTTP round-trip latency and leaves UDP-only metrics unavailable. The metrics describe the capture's connected link and appear in point details and CSV.
- Passive records discovery RSSI across both bands without CSI collection or the Active link tests. The current MicroPython driver can transmit discovery probe frames.

## Touchscreen calibration

On first run, the firmware shows four corner targets and one center check. Briefly hold each crosshair center, then lift. The firmware saves the result to `/orbit_touch_v1.json` on the ESP32 and reuses it on later runs. The laptop floor-plan scale is configured independently.

## RF limitation

The current MicroPython CSI workflow collects radio-reported noise on the connected channel. The firmware averages valid CSI noise samples by channel and includes `noise_dbm` and estimated `snr_db` only when a scan reading's channel matches collected CSI noise. Estimated SNR is average RSSI minus the rounded channel noise floor, and the firmware sends `noise_validated: false`. The RSSI scan still covers both supported bands when CSI noise is unavailable.

Manual channel switching worked in prior prototype testing. Disconnected CSI reception returned zero packets. Native promiscuous-mode support through Arduino is a possible later investigation. The submission uses the current MicroPython firmware.

## Existing checks

Run `python -m pytest -q` from `backend/` for API and ingestion checks and `npm test` from `frontend/` for frontend logic checks. Prototype hardware behavior and prior RF observations are based on the current project baseline.
