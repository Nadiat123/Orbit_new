// ORBIT — ESP32 HTTP ingestion SKETCH (UNTESTED REFERENCE, NOT VERIFIED ON HARDWARE)
//
// Shows the shape of the device side of docs/INGESTION_CONTRACT.md for the
// firmware team. It has not been compiled or run against a real board. Adapt it
// to the existing scan/averaging firmware rather than replacing that code.
//
// Libraries: WiFi.h, HTTPClient.h (ESP32 Arduino core), ArduinoJson v7.

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

const char* WIFI_SSID = "your-hotspot";
const char* WIFI_PASS = "password";
const char* API = "http://192.168.137.1:8000";   // laptop IP on the shared network
const char* DEVICE_ID = "orbit-esp32-01";
uint32_t scanCounter = 0;

int channelToMHz(int ch) { return ch == 14 ? 2484 : 2407 + 5 * ch; }

// Returns true and fills sessionId/captureId if the laptop is waiting on a point.
bool getPendingCapture(String& sessionId, String& captureId) {
  HTTPClient http;
  http.begin(String(API) + "/api/device/pending-capture");
  int code = http.GET();
  if (code != 200) { http.end(); return false; }   // 204 = nothing armed
  JsonDocument doc;
  deserializeJson(doc, http.getString());
  http.end();
  sessionId = doc["session_id"].as<String>();
  captureId = doc["id"].as<String>();
  return true;
}

void sendScan(const String& sessionId, const String& captureId) {
  int n = WiFi.scanNetworks();          // replace with your averaged readings
  JsonDocument doc;
  doc["schema_version"] = 1;
  doc["session_id"] = sessionId;
  doc["assignment"]["capture_id"] = captureId;
  doc["source"] = "device";
  doc["device"]["device_id"] = DEVICE_ID;
  doc["device"]["uptime_ms"] = millis(); // NOT a timestamp; server stamps UTC
  JsonArray readings = doc["readings"].to<JsonArray>();
  scanCounter++;
  for (int i = 0; i < n && i < 64; i++) {
    JsonObject r = readings.add<JsonObject>();
    r["measurement_id"] = String(DEVICE_ID) + "-" + scanCounter + "-" + i;  // stable across retries
    r["ssid"] = WiFi.SSID(i);
    r["bssid"] = WiFi.BSSIDstr(i);
    r["band"] = "2.4GHz";
    r["channel"] = WiFi.channel(i);
    r["frequency_mhz"] = channelToMHz(WiFi.channel(i));
    r["rssi_dbm"] = WiFi.RSSI(i);        // or your averaged value
    r["rssi_sample_count"] = 1;          // number of samples you averaged
    // Leave noise_dbm / snr_db out until validated, or send with noise_validated=false.
  }
  String body;
  serializeJson(doc, body);

  for (int attempt = 0; attempt < 4; attempt++) {   // retry the SAME body
    HTTPClient http;
    http.begin(String(API) + "/api/measurements");
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(body);
    String resp = http.getString();
    http.end();
    if (code == 200 || code == 201) { Serial.println("stored: " + resp); return; }
    if (code >= 400 && code < 500) { Serial.println("rejected: " + resp); return; }  // don't retry
    delay(500 * (1 << attempt));
  }
  Serial.println("gave up after retries");
}

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(250);
}

void loop() {
  String sid, cid;
  if (getPendingCapture(sid, cid)) sendScan(sid, cid);
  delay(2000);
}
