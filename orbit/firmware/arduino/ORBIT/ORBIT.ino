#include "OrbitConfig.h"
#include "OrbitDisplay.h"
#include "OrbitNetwork.h"
#include "OrbitRadio.h"
#include <LittleFS.h>
#include <WiFi.h>
#include <esp_heap_caps.h>
#include <esp_random.h>
#include <algorithm>
#include <cmath>

#if !CONFIG_IDF_TARGET_ESP32C5
#error "Select the ESP32-C5 board in Arduino IDE."
#endif

using namespace orbit;
namespace {
constexpr Box MAP_AREA{0,MAP_TOP,W-1,STATUS_TOP-1};
constexpr char CACHE_A[] = "/orbit-arduino-a.rgb";
constexpr char CACHE_B[] = "/orbit-arduino-b.rgb";

struct CachedMap {
    uint8_t* bytes = nullptr;
    const char* file = nullptr;
    void release() {
        if (bytes) heap_caps_free(bytes);
        bytes = nullptr;
        file = nullptr;
    }
};

CachedMap cached;
bool cacheMounted = false;
bool configured = false;
bool activationKnown = false;
bool ready = false;
String baseline, session, revision, mode, target, title, selectionId, pendingJson, pendingSession;
String message;
XY cursor, pendingCursor;
std::vector<SurveyPoint> points;
Button pressed = Button::None;
uint32_t pressedAt = 0, lastPoll = 0, lastWifi = 0;
bool held = false;
XY lastMapTouch;

void notify(const String& value) {
    if (message == value) return;
    message = value;
    Serial.println(message);
    drawStatus(message,pressed);
}

void render(Box area = MAP_AREA) {
    drawMap(cached.bytes,cached.file,points,cursor,area);
}

bool fetchMap(const String& scope, CachedMap& stage) {
    HTTPClient http;
    if (!httpBegin(http,String("/api/device/survey/floorplan.compact.rgb565")+scope)) return false;
    const int status = http.GET();
    if (status != 200 || http.getSize() != int(MAP_BYTES)) {
        Serial.printf("Floor plan HTTP %d, size %d\n",status,http.getSize());
        return false;
    }

    stage.bytes = static_cast<uint8_t*>(heap_caps_malloc(MAP_BYTES,MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    if (!stage.bytes && heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT) > MAP_BYTES+65*1024)
        stage.bytes = static_cast<uint8_t*>(heap_caps_malloc(MAP_BYTES,MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));

    File output;
    if (!stage.bytes) {
        if (!cacheMounted) {
            cacheMounted = LittleFS.begin(FORMAT_CACHE_IF_NEEDED);
            if (!cacheMounted) {
                notify("ENABLE PSRAM OR PREPARE MAP STORAGE");
                return false;
            }
        }
        stage.file = cached.file == CACHE_A ? CACHE_B : CACHE_A;
        output = LittleFS.open(stage.file,"w");
        if (!output) return false;
    }

    uint8_t block[2048];
    size_t remaining = MAP_BYTES;
    while (remaining) {
        const size_t expected = std::min(sizeof(block),remaining);
        uint8_t* destination = stage.bytes ? stage.bytes+(MAP_BYTES-remaining) : block;
        const size_t actual = http.getStream().readBytes(destination,expected);
        if (!actual || (!stage.bytes && output.write(block,actual) != actual)) {
            Serial.println("Incomplete floor plan transfer");
            return false;
        }
        remaining -= actual;
    }
    if (output) {
        output.flush();
        if (output.size() != MAP_BYTES) return false;
        output.close();
    }
    return true;
}

bool fetchPoints(const String& scope, std::vector<SurveyPoint>& latest) {
    const auto response = getJson(String("/api/device/survey/points")+scope);
    if (!response) return false;
    const auto* list = cJSON_IsArray(response.get()) ? response.get() : cJSON_GetObjectItem(response.get(),"points");
    if (!cJSON_IsArray(list)) return false;
    const cJSON* value;
    cJSON_ArrayForEach(value,list) {
        String id = fieldString(value,"id");
        if (!id.length()) id = fieldString(value,"point_id");
        const double x = fieldNumber(value,"x",-1), y = fieldNumber(value,"y",-1);
        if (!id.length() || x < 0 || y < 0 || x > 1 || y > 1) continue;
        latest.push_back({id,fieldString(value,"label"),float(x),float(y),fieldNumber(value,"measurement_count")>0});
    }
    return true;
}

bool isActive(const cJSON* document) { return cJSON_IsTrue(cJSON_GetObjectItem(document,"active")); }

bool refreshSurvey() {
    const auto meta = getJson("/api/device/survey");
    if (!meta) return false;
    if (!cJSON_HasObjectItem(meta.get(),"activation_id")) {
        notify("RESTART LAPTOP BACKEND");
        return true;
    }
    const String activation = fieldString(meta.get(),"activation_id");
    if (!activationKnown) {
        activationKnown = true;
        baseline = activation;
        notify("SEND SURVEY FROM LAPTOP");
        return true;
    }
    if (!isActive(meta.get())) {
        baseline = activation;
        if (ready) {
            ready = false;
            cached.release();
            points.clear();
            cursor = {};
            selectionId = "";
            session = revision = mode = target = title = "";
            drawHeader("");
            render();
        }
        notify("SEND SURVEY FROM LAPTOP");
        return true;
    }
    if (!ready && activation == baseline) {
        notify("SEND SURVEY FROM LAPTOP");
        return true;
    }

    const String id = fieldString(meta.get(),"session_id");
    const String rev = fieldString(meta.get(),"floorplan_revision");
    if (!id.length() || !rev.length()) return false;
    const String scope = String("?session_id=")+id;
    std::vector<SurveyPoint> latest;
    if (!fetchPoints(scope,latest)) return false;
    if (!ready || id != session || rev != revision) {
        notify("DOWNLOADING FLOOR PLAN");
        CachedMap stage;
        if (!fetchMap(scope,stage)) {
            stage.release();
            if (message != "ENABLE PSRAM OR PREPARE MAP STORAGE") notify("MAP TRANSFER FAILED - RETRYING");
            return true;
        }
        const auto current = getJson("/api/device/survey");
        if (!current || !isActive(current.get()) || fieldString(current.get(),"session_id") != id ||
            fieldString(current.get(),"floorplan_revision") != rev) {
            stage.release();
            notify("SURVEY CHANGED - RETRYING");
            return true;
        }

        cached.release();
        cached = stage;
        ready = true;
        session = id;
        revision = rev;
        mode = fieldString(current.get(),"survey_mode");
        target = fieldString(current.get(),"survey_ssid");
        title = fieldString(current.get(),"name");
        cursor = {};
        selectionId = "";
        points = std::move(latest);
        drawHeader(title);
        notify("DRAWING FLOOR PLAN");
        render();
        notify("TAP ANYWHERE");
        return true;
    }
    const String name = fieldString(meta.get(),"name");
    if (name != title) {
        title = name;
        drawHeader(title);
    }

    auto regions = changedRegions(points,latest);
    if (selectionId.length() && std::none_of(latest.begin(),latest.end(),[&](const SurveyPoint& p) {
        return p.id == selectionId;
    })) {
        if (cursor.x >= 0) regions.push_back(cursorBounds(cursor));
        cursor = {};
        selectionId = "";
    }
    points = std::move(latest);
    for (const Box& area : regions) render(area);
    if (!regions.empty()) notify(cursor.x >= 0 ? "POINT SELECTED" : "POINTS UPDATED");
    return true;
}

bool uploadQueued() {
    if (!pendingJson.length()) return false;
    notify("UPLOADING");
    const int code = postJson("/api/measurements",pendingJson);
    Serial.printf("Upload HTTP %d\n",code);
    if (code < 0 || code == 429 || code >= 500) {
        notify("CAPTURE QUEUED - RETRYING");
        return false;
    }
    pendingJson = "";
    if (code != 200 && code != 201) {
        notify(String("UPLOAD REJECTED / HTTP ")+code);
        return false;
    }
    if (ready && session == pendingSession && cursor.x >= 0 && cursor == pendingCursor) {
        const Box oldCursor = cursorBounds(cursor);
        cursor = {};
        selectionId = "";
        render(oldCursor);
    }
    return true;
}

void poll(bool force = false) {
    const uint32_t now = millis();
    if (!force && now-lastPoll < POLL_MS) return;
    lastPoll = now;

    if (WiFi.status() != WL_CONNECTED) {
        if (now-lastWifi >= 10000) {
            lastWifi = now;
            reconnectStation();
        }
        notify(pendingJson.length() ? "CAPTURE QUEUED - CONNECTING WIFI" : "CONNECTING WIFI");
        return;
    }
    const bool wasQueued = pendingJson.length();
    const bool uploaded = uploadQueued();
    if (!wasQueued || uploaded) {
        if (!refreshSurvey()) {
            notify(uploaded ? "SAVED - SYNC RETRYING" : "LAPTOP OFFLINE - RETRYING");
            return;
        }
        if (uploaded && ready) notify(cursor.x >= 0 ? "SAVED - POINT SELECTED" : "SAVED - TAP NEXT POINT");
        else if (ready && (message == "LAPTOP OFFLINE - RETRYING" || message == "CONNECTING WIFI")) notify("TAP ANYWHERE");
    }
}

void choose(XY position) {
    if (position == cursor) return;
    const XY previous = cursor;
    cursor = position;
    int nearest = 26;
    selectionId = "";
    String label = "NEW";
    for (const auto& p : points) {
        const XY point = screenPosition(p);
        const int dx = point.x-cursor.x, dy = point.y-cursor.y;
        const int distance = dx*dx+dy*dy;
        if (distance < nearest) {
            nearest = distance;
            selectionId = p.id;
            label = p.label;
        }
    }
    render(cursorBounds(cursor));
    if (previous.x >= 0) render(cursorBounds(previous));
    notify(String("SELECTED ")+label);
}

void capture() {
    if (pendingJson.length()) { poll(true); return; }
    if (!ready) { notify("SEND SURVEY FROM LAPTOP"); return; }
    if (WiFi.status() != WL_CONNECTED) { notify("CONNECTING WIFI"); return; }

    String captureId;
    const auto armed = getJson("/api/device/pending-capture");
    if (armed && fieldString(armed.get(),"session_id") == session &&
        (cursor.x < 0 || fieldString(armed.get(),"point_id") == selectionId))
        captureId = fieldString(armed.get(),"id");
    if (cursor.x < 0 && !captureId.length()) { notify("TAP A LOCATION FIRST"); return; }

    const bool active = mode == "active";
    if (active && (target != WiFi.SSID() || !target.length())) {
        notify("ESP32 NEEDS SELECTED WIFI");
        return;
    }
    auto readings = scanAccessPoints(mode == "passive",active ? target : String(),notify);
    if (readings.empty()) { notify("NO ACCESS POINTS DETECTED"); return; }

    LinkMetrics metrics;
    if (active) {
        metrics = measureLink(notify);
        if (!isfinite(metrics.rtt) || WiFi.status() != WL_CONNECTED || WiFi.SSID() != target) {
            notify("ACTIVE LINK TEST FAILED");
            return;
        }
    }

    collectChannelSnr(readings,notify);
    lastWifi = millis();

    auto body = jsonObject();
    if (!body) { notify("NOT ENOUGH MEMORY TO SAVE"); return; }
    cJSON_AddNumberToObject(body.get(),"schema_version",1);
    cJSON_AddStringToObject(body.get(),"session_id",session.c_str());
    cJSON_AddStringToObject(body.get(),"source","device");
    auto* device = cJSON_AddObjectToObject(body.get(),"device");
    auto* assignment = cJSON_AddObjectToObject(body.get(),"assignment");
    auto* items = cJSON_AddArrayToObject(body.get(),"readings");
    if (!device || !assignment || !items) { notify("NOT ENOUGH MEMORY TO SAVE"); return; }
    cJSON_AddStringToObject(device,"device_id",DEVICE_ID);
    cJSON_AddStringToObject(device,"firmware","arduino-esp32-c5");
    cJSON_AddNumberToObject(device,"uptime_ms",millis());
    if (captureId.length()) cJSON_AddStringToObject(assignment,"capture_id",captureId.c_str());
    else if (selectionId.length()) cJSON_AddStringToObject(assignment,"point_id",selectionId.c_str());
    else {
        cJSON_AddNumberToObject(assignment,"x",cursor.x / float(W-1));
        cJSON_AddNumberToObject(assignment,"y",(cursor.y-MAP_TOP) / float(MAP_H-1));
    }

    char key[21];
    snprintf(key,sizeof(key),"%08lx%08lx",static_cast<unsigned long>(esp_random()),
             static_cast<unsigned long>(esp_random()));
    for (size_t i = 0; i < readings.size(); ++i) {
        const auto& r = readings[i];
        auto* item = cJSON_CreateObject();
        if (!item) { notify("NOT ENOUGH MEMORY TO SAVE"); return; }
        cJSON_AddItemToArray(items,item);
        const String measurementId = String("c5a-")+key+"-"+String(i);
        cJSON_AddStringToObject(item,"measurement_id",measurementId.c_str());
        cJSON_AddStringToObject(item,"ssid",r.ssid.c_str());
        cJSON_AddStringToObject(item,"bssid",printBssid(r).c_str());
        cJSON_AddStringToObject(item,"band",r.channel<=14 ? "2.4GHz" : "5GHz");
        cJSON_AddNumberToObject(item,"channel",r.channel);
        cJSON_AddNumberToObject(item,"rssi_dbm",r.rssi());
        cJSON_AddNumberToObject(item,"rssi_sample_count",r.sampleCount);
        cJSON_AddBoolToObject(item,"noise_validated",false);
        if (isfinite(r.noise) && isfinite(r.snr)) {
            cJSON_AddNumberToObject(item,"noise_dbm",r.noise);
            cJSON_AddNumberToObject(item,"snr_db",r.snr);
        }
        if (active) addLinkMetrics(item,metrics);
    }
    char* encoded = cJSON_PrintUnformatted(body.get());
    if (!encoded) { notify("NOT ENOUGH MEMORY TO SAVE"); return; }
    pendingJson = encoded;
    cJSON_free(encoded);
    pendingSession = session;
    pendingCursor = cursor;
    body.reset();
    poll(true);
}

void handleTouch() {
    XY position;
    if (!readTouch(position)) {
        held = false;
        lastMapTouch = {};
        if (pressed != Button::None && millis()-pressedAt >= 180) {
            drawButton(pressed,false);
            pressed = Button::None;
        }
        poll();
        return;
    }
    if (held) {
        if (lastMapTouch.x >= 0 && position.y >= MAP_TOP && position.y < STATUS_TOP) {
            const int dx = position.x-lastMapTouch.x, dy = position.y-lastMapTouch.y;
            if (dx*dx+dy*dy >= 64) {
                lastMapTouch = position;
                choose(position);
            }
        }
        return;
    }

    held = true;
    if (position.y < STATUS_TOP) {
        if (ready && position.y >= MAP_TOP) {
            lastMapTouch = position;
            choose(position);
        }
        return;
    }
    if (position.x < 282) return;
    const Button next = position.x >= 360 ? Button::Capture : Button::Sync;
    if (pressed != Button::None && pressed != next) drawButton(pressed,false);
    pressed = next;
    pressedAt = millis();
    drawButton(pressed,true);
    if (pressed == Button::Capture) capture();
    else {
        poll(true);
        resetDisplay();
        drawHeader(title);
        render();
        drawStatus(message,pressed);
    }
}
}

void setup() {
    Serial.begin(115200);
    beginDisplay();
    drawHeader("");
    render();
    const String endpoint(API_URL);
    configured = strlen(WIFI_SSID) && strlen(DEVICE_TOKEN) && endpoint.startsWith("http://") &&
                 endpoint.indexOf("YOUR_LAPTOP_IP") < 0 && !endpoint.endsWith("/");
    if (!configured) {
        notify("FILL IN ORBITCONFIG.H");
        return;
    }
    setupTouch();
    drawHeader("");
    render();
    notify("CONNECTING WIFI");
    if (!startStation()) notify("WIFI INITIALIZATION FAILED");
    lastWifi = millis();
}

void loop() {
    if (configured) handleTouch();
    delay(45);
}
