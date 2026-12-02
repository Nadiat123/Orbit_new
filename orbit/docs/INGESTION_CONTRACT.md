# ORBIT device ingestion contract (v1)

How the ESP32 handheld (or any test tool) sends readings to the laptop.

> **Status:** the endpoint is implemented and covered by automated tests using
> simulated HTTP requests. **No ESP32 has sent data to it yet.** ESP32 → laptop
> Wi-Fi transfer is a separate engineering task.

## Network

The laptop runs FastAPI on port 8000. For a device to reach it, both must be on
a network where the ESP32 can open a TCP connection to the laptop's IP. Start the
backend bound to all interfaces when testing with hardware:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then allow Python through Windows Defender Firewall (private networks) and use
`http://<laptop-ip>:8000` on the device. Campus/enterprise Wi-Fi often isolates
clients from each other; a phone hotspot or a dedicated router is more reliable.

## Endpoints the device uses

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/device/pending-capture` | Which point is the laptop waiting on? `200` + capture JSON, or `204` if nothing is armed. |
| `POST` | `/api/measurements` | Send one scan (1–64 AP readings) for one location. |
| `GET` | `/api/health` | Connectivity check. |

## Recommended flow: armed capture

```
Laptop user selects P03 ─► clicks "Wait for device reading"
                            POST /api/sessions/{sid}/captures {point_id}
                            ← capture {id: cap_…, status: pending, expires_at}

ESP32 polls  ─────────────► GET /api/device/pending-capture
                            ← {id: cap_…, session_id, point_id, point_label: "P03"}
ESP32 scans, averages RSSI
ESP32 ────────────────────► POST /api/measurements {session_id, assignment:{capture_id}, readings:[…]}
                            ← 201 {point_label: "P03", created:[…]}
Laptop UI sees capture fulfilled → refreshes
```

Why: the device never decides *where* a reading belongs. If the user re-arms
another point, cancels, or the capture expires (default 180 s,
`ORBIT_CAPTURE_TTL_SECONDS`), any reading quoting the old `capture_id` is
**rejected with 409** instead of landing on the wrong location. Only one capture
can be pending at a time.

## Request body

```json
{
  "schema_version": 1,
  "session_id": "ses_3f9a…",
  "assignment": { "capture_id": "cap_09eb…" },
  "source": "device",
  "device": { "device_id": "orbit-esp32-01", "firmware": "0.3.1", "uptime_ms": 734512 },
  "timestamp": null,
  "readings": [
    {
      "measurement_id": "orbit-esp32-01-000123-0",
      "ssid": "Campus-WiFi",
      "bssid": "A4:5E:60:12:34:56",
      "band": "2.4GHz",
      "channel": 6,
      "frequency_mhz": 2437,
      "rssi_dbm": -61.4,
      "rssi_sample_count": 10,
      "noise_dbm": null,
      "snr_db": null,
      "noise_validated": false
    }
  ]
}
```

### `assignment` — exactly one form

| Form | Use | Rules |
|---|---|---|
| `{ "capture_id": "cap_…" }` | Default device flow | Must be `pending`, unexpired, same session. |
| `{ "point_id": "pt_…" }` | Laptop-assigned point (test tools, manual) | Point must belong to `session_id`. |
| `{ "x": 0.42, "y": 0.61 }` | Future Nextion flow: user taps a location on the handheld | Normalized 0–1 of the floor-plan image. Creates a new point (`created_by: device`). Session must have a floor plan. |

### Field rules

| Field | Rule |
|---|---|
| `session_id` | Must exist (404 otherwise). |
| `source` | `device` (default), `manual`, or `demo`. `device` requires the `device` object. |
| `timestamp` | Optional, ISO-8601 **with timezone**. Omit if the ESP32 has no NTP time — the server stamps receipt time (UTC) and marks `timestamp_source: "server"`. Uptime is **not** a timestamp; send it as `device.uptime_ms`. Values before 2024 or >5 min in the future are rejected. |
| `measurement_id` | Optional but **strongly recommended**: a unique, stable ID per reading, e.g. `<device_id>-<scan counter>-<index>`. Reuse it on retries. |
| `bssid` | `AA:BB:CC:DD:EE:FF` (dashes accepted, normalized to upper case). |
| `band` | `2.4GHz`, `5GHz` or `6GHz`. Current ESP32 firmware: 2.4 GHz only. |
| `channel` / `frequency_mhz` | Must agree (IEEE table). If `frequency_mhz` is omitted it's derived from the channel. |
| `rssi_dbm` | −120 to 0. |
| `rssi_sample_count` | ≥ 1: how many raw RSSI samples the firmware averaged. |
| `noise_dbm`, `snr_db` | Optional. Stored as sent; **never computed by the server**. Shown as *Provisional* in the UI while `noise_validated` is false. |
| `noise_validated` | Default `false`. Keep it false until the method is validated. |
| unknown fields | **Rejected (422)**. Pi-only fields such as `rx_rate_mbps`, `tx_rate_mbps`, `channel_width_mhz`, `download_mbps` aren't part of v1. Add them to the schema deliberately when confirmed. |

## Responses

| Status | Meaning |
|---|---|
| `201` | Stored. Body: `{session_id, point_id, point_label, capture_id, created:[ids], duplicates:[ids]}` |
| `200` | Every reading was a retry of one already stored (same `measurement_id`, same content). Nothing written. Treat as success. |
| `404` | Unknown session / point / capture. |
| `409` | Inconsistent identifiers: point or capture from another session; capture `cancelled`/`expired`/`fulfilled` (`detail.code` = `capture_<status>`); same `measurement_id` with different content. **Don't retry** — show an error on the handheld. |
| `422` | Validation failed (bad JSON, bad BSSID, channel/frequency mismatch, unknown field…). `detail` lists each problem. |

Error bodies are `{"detail": {"code": "...", "message": "..."}}` (or FastAPI's
validation list for 422).

The whole request is atomic: either all new readings are stored or none.

## Retry behaviour for firmware

1. Build the payload once, with fixed `measurement_id`s.
2. POST. On timeout / connection error / 5xx: retry the **same bytes** with backoff.
3. `200` or `201` → done. `4xx` → stop and report.

This is safe even if the first attempt actually reached the server.

## Testing without hardware

See `examples/` — `send_test_reading.ps1` (PowerShell), `curl_examples.sh`,
and `esp32_payload_example.json`. The interactive docs at
`http://127.0.0.1:8000/docs` also let you send requests from the browser.
