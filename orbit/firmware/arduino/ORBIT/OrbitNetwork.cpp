#include "OrbitNetwork.h"
#include "OrbitConfig.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_random.h>
#include <algorithm>
#include <cmath>
#include <cstring>

namespace orbit {
namespace {
constexpr size_t TEST_BYTES = 128 * 1024;
constexpr int PROBE_COUNT = 8;
constexpr uint32_t PROBE_WINDOW_MS = 300;

String apiHost(uint16_t& port) {
    String url(API_URL);
    const int start = url.indexOf("://") + 3;
    const int end = url.indexOf('/',start);
    String hostname = end < 0 ? url.substring(start) : url.substring(start,end);
    const int colon = hostname.lastIndexOf(':');
    port = colon < 0 ? 80 : hostname.substring(colon+1).toInt();
    return colon < 0 ? hostname : hostname.substring(0,colon);
}

float rate(size_t bytes, uint32_t started) {
    return bytes * 8.0f / std::max(uint32_t(1), uint32_t(micros() - started));
}

float downloadTest() {
    HTTPClient http;
    const uint32_t started = micros();
    if (!httpBegin(http,"/api/device/link/download") || http.GET() != 200 ||
        http.getSize() != int(TEST_BYTES)) return NAN;
    uint8_t block[2048];
    size_t received = 0;
    while (received < TEST_BYTES) {
        const size_t size = http.getStream().readBytes(block,std::min(sizeof(block),TEST_BYTES-received));
        if (!size) return NAN;
        received += size;
    }
    return rate(received,started);
}

float uploadTest(const String& host, uint16_t port) {
    WiFiClient client;
    const uint32_t started = micros();
    if (!client.connect(host.c_str(),port,4000)) return NAN;
    client.setTimeout(4000);
    client.print("POST /api/device/link/upload HTTP/1.1\r\nHost: ");
    client.print(host);
    client.print("\r\nX-Orbit-Device-Token: ");
    client.print(DEVICE_TOKEN);
    client.print("\r\nContent-Length: ");
    client.print(TEST_BYTES);
    client.print("\r\nConnection: close\r\n\r\n");
    const uint8_t block[4096] = {};
    for (size_t sent = 0; sent < TEST_BYTES; sent += sizeof(block))
        if (client.write(block,sizeof(block)) != sizeof(block)) return NAN;
    char response[96] = {};
    const size_t size = client.readBytesUntil('\n',response,sizeof(response)-1);
    if (!size || !strstr(response," 204 ")) return NAN;
    return rate(TEST_BYTES,started);
}

void udpTests(LinkMetrics& result, const String& host, uint16_t port) {
    IPAddress address;
    if (!port || WiFi.hostByName(host.c_str(),address) != 1) return;
    WiFiUDP udp;
    if (!udp.begin(0)) return;
    int sent = 0, replies = 0;
    float total = 0, variation = 0, previous = 0;
    for (int i = 0; i < PROBE_COUNT; ++i) {
        uint8_t packet[12] = {'O','R','B','I','T'};
        esp_fill_random(packet+5,7);
        if (!udp.beginPacket(address,port)) continue;
        udp.write(packet,sizeof(packet));
        const uint32_t started = micros();
        if (!udp.endPacket()) continue;
        ++sent;
        while (uint32_t(micros()-started) < PROBE_WINDOW_MS*1000) {
            if (udp.parsePacket() <= 0) { delay(1); continue; }
            const bool source = udp.remoteIP() == address && udp.remotePort() == port;
            uint8_t response[12];
            const int size = udp.read(response,sizeof(response));
            if (!source || size != int(sizeof(packet)) || memcmp(response,packet,sizeof(packet))) continue;
            const float elapsed = (micros()-started)/1000.0f;
            if (replies) variation += fabsf(elapsed-previous);
            total += elapsed;
            previous = elapsed;
            ++replies;
            break;
        }
        delay(15);
    }
    if (replies) {
        result.rtt = total/replies;
        result.loss = (sent-replies)*100.0f/sent;
        if (replies > 1) result.jitter = variation/(replies-1);
    }
}

float httpLatency() {
    float total = 0;
    int count = 0;
    for (int i = 0; i < 3; ++i) {
        const uint32_t started = micros();
        if (getJson("/api/health")) {
            total += (micros()-started)/1000.0f;
            ++count;
        }
    }
    return count ? total/count : NAN;
}

void addIfMeasured(cJSON* object, const char* name, float value) {
    if (isfinite(value)) cJSON_AddNumberToObject(object,name,value);
}
}

bool httpBegin(HTTPClient& http, const String& path) {
    if (!http.begin(String(API_URL) + path)) return false;
    http.setConnectTimeout(3500);
    http.setTimeout(5000);
    http.addHeader("X-Orbit-Device-Token",DEVICE_TOKEN);
    return true;
}

Json getJson(const String& path) {
    HTTPClient http;
    if (!httpBegin(http,path)) return Json(nullptr,cJSON_Delete);
    const int code = http.GET();
    if (code != 200) return Json(nullptr,cJSON_Delete);
    return Json(cJSON_Parse(http.getString().c_str()),cJSON_Delete);
}

String fieldString(const cJSON* object, const char* key) {
    const auto* item = cJSON_GetObjectItemCaseSensitive(object,key);
    return cJSON_IsString(item) ? String(item->valuestring) : String();
}

double fieldNumber(const cJSON* object, const char* key, double fallback) {
    const auto* item = cJSON_GetObjectItemCaseSensitive(object,key);
    return cJSON_IsNumber(item) ? item->valuedouble : fallback;
}

int postJson(const String& path, const String& body) {
    HTTPClient http;
    if (!httpBegin(http,path)) return -1;
    http.addHeader("Content-Type","application/json");
    return http.POST(body);
}

LinkMetrics measureLink(Progress progress) {
    LinkMetrics result;
    uint16_t port;
    const String host = apiHost(port);
    progress("MEASURING LINK LATENCY");
    const auto config = getJson("/api/device/link/config");
    if (config) udpTests(result,host,fieldNumber(config.get(),"udp_port"));
    if (!isfinite(result.rtt)) result.rtt = httpLatency();
    progress("MEASURING DOWNLOAD");
    result.download = downloadTest();
    progress("MEASURING UPLOAD");
    result.upload = uploadTest(host,port);
    return result;
}

void addLinkMetrics(cJSON* object, const LinkMetrics& values) {
    addIfMeasured(object,"link_rtt_ms",values.rtt);
    addIfMeasured(object,"link_jitter_ms",values.jitter);
    addIfMeasured(object,"packet_loss_pct",values.loss);
    addIfMeasured(object,"download_mbps",values.download);
    addIfMeasured(object,"upload_mbps",values.upload);
}
}
