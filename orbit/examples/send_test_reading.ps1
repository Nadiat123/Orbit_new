<#
.SYNOPSIS
  Send a test reading to the ORBIT backend, the way the ESP32 will.

.DESCRIPTION
  This simulates the device over HTTP. It does NOT prove an ESP32 can reach the
  laptop — that still needs to be tested with hardware.

  Mode 1 (default, recommended device flow):
    In the app, select a point and click "Wait for device reading", then run:
      .\send_test_reading.ps1
    The script asks the backend which capture is pending and answers it.

  Mode 2 (explicit point):
      .\send_test_reading.ps1 -SessionId ses_... -PointLabel P03

.EXAMPLE
  .\send_test_reading.ps1 -Rssi -58 -Bssid "A4:5E:60:12:34:56" -Ssid "Campus-WiFi" -Channel 6
#>
param(
  [string]$Api = "http://127.0.0.1:8000",
  [string]$SessionId,
  [string]$PointLabel,
  [string]$Ssid = "Campus-WiFi",
  [string]$Bssid = "A4:5E:60:12:34:56",
  [int]$Channel = 6,
  [double]$Rssi = -61.0,
  [int]$Samples = 10,
  [string]$DeviceId = "ps-test-harness"
)

$ErrorActionPreference = "Stop"

if ($PointLabel) {
  if (-not $SessionId) { throw "-PointLabel needs -SessionId" }
  $points = Invoke-RestMethod "$Api/api/sessions/$SessionId/points"
  $pt = $points | Where-Object { $_.label -eq $PointLabel }
  if (-not $pt) { throw "No point $PointLabel in session $SessionId" }
  $assignment = @{ point_id = $pt.id }
  Write-Host "Sending to $PointLabel ($($pt.id))"
} else {
  $resp = Invoke-WebRequest "$Api/api/device/pending-capture" -UseBasicParsing
  if ($resp.StatusCode -eq 204) { throw "Nothing is armed. In the app: select a point, then 'Wait for device reading'." }
  $cap = $resp.Content | ConvertFrom-Json
  $SessionId = $cap.session_id
  $assignment = @{ capture_id = $cap.id }
  Write-Host "Answering capture $($cap.id) for point $($cap.point_label)"
}

# A stable ID per reading makes retries safe: re-running with the same ID is a no-op.
$mid = "$DeviceId-" + [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()

$body = @{
  schema_version = 1
  session_id     = $SessionId
  assignment     = $assignment
  source         = "device"
  device         = @{ device_id = $DeviceId; firmware = "test" }
  readings       = @(@{
    measurement_id    = $mid
    ssid              = $Ssid
    bssid             = $Bssid
    band              = "2.4GHz"
    channel           = $Channel
    rssi_dbm          = $Rssi
    rssi_sample_count = $Samples
    noise_validated   = $false
  })
} | ConvertTo-Json -Depth 6

try {
  $r = Invoke-RestMethod -Method Post -Uri "$Api/api/measurements" -ContentType "application/json" -Body $body
  Write-Host "Stored $($r.created.Count) reading(s) at $($r.point_label): $($r.created -join ', ')" -ForegroundColor Green
} catch {
  Write-Host "Rejected: $($_.ErrorDetails.Message)" -ForegroundColor Red
  exit 1
}
