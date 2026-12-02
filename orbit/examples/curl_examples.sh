#!/usr/bin/env bash
# Simulated device requests with curl (Git Bash / WSL / macOS / Linux).
# On Windows PowerShell use send_test_reading.ps1 instead — PowerShell's "curl"
# alias is Invoke-WebRequest and quotes JSON differently.
set -euo pipefail
API=${API:-http://127.0.0.1:8000}

curl -s "$API/api/health"; echo

# 1) Which capture is the laptop waiting on? (204 = none armed)
curl -s -i "$API/api/device/pending-capture"; echo

# 2) Answer it. Fill in SESSION and CAPTURE from step 1.
SESSION=${SESSION:?set SESSION=ses_...}
CAPTURE=${CAPTURE:?set CAPTURE=cap_...}
curl -s -X POST "$API/api/measurements" -H "Content-Type: application/json" -d @- <<EOF
{
  "session_id": "$SESSION",
  "assignment": {"capture_id": "$CAPTURE"},
  "source": "device",
  "device": {"device_id": "curl-test"},
  "readings": [
    {"measurement_id": "curl-test-0001", "ssid": "Campus-WiFi", "bssid": "A4:5E:60:12:34:56",
     "band": "2.4GHz", "channel": 6, "rssi_dbm": -61.4, "rssi_sample_count": 10}
  ]
}
EOF
echo
# Re-running the same command returns 200 with "duplicates": nothing is stored twice.
