#include "OrbitRadio.h"
#include "OrbitConfig.h"
#include <WiFi.h>
#include <esp_wifi.h>
#include <algorithm>
#include <cstring>

namespace orbit {
namespace {
constexpr int MAX_READINGS = 64;
constexpr int MAX_RF_SAMPLES = 64;
constexpr int MIN_RF_SAMPLES = 3;
struct RxSample {
    uint8_t mac[6]{};
    uint8_t channel = 0;
    int sumNoise = 0, sumSnr = 0, count = 0;
};
struct NoiseTrace {
    unsigned frames = 0, inRange = 0, retained = 0;
    int minimum = 127, maximum = -128;
};
RxSample samples[MAX_READINGS];
NoiseTrace noiseTrace;
portMUX_TYPE sampleLock = portMUX_INITIALIZER_UNLOCKED;
int sampleSlots = 0;
uint8_t listenChannel = 0;

bool validChannel(int channel) { return (channel >= 1 && channel <= 14) || (channel >= 32 && channel <= 177); }

void receiveManagement(void* buffer, wifi_promiscuous_pkt_type_t type) {
    if (type != WIFI_PKT_MGMT || !buffer) return;
    const auto* received = static_cast<const wifi_promiscuous_pkt_t*>(buffer);
    if (received->rx_ctrl.rx_state || received->rx_ctrl.sig_len < 24) return;
    const uint8_t subtype = received->payload[0] & 0xfc;
    if (subtype != 0x80 && subtype != 0x50) return;
    const int noise = received->rx_ctrl.noise_floor;
    const int rssi = received->rx_ctrl.rssi;
    const bool usable = noise >= -125 && noise <= -25 && rssi >= -120 && rssi <= 0 &&
                        rssi-noise >= -20 && rssi-noise <= 100;
    const uint8_t channel = received->rx_ctrl.channel;
    const uint8_t* bssid = received->payload+16;

    portENTER_CRITICAL(&sampleLock);
    if (listenChannel && listenChannel == channel) {
        ++noiseTrace.frames;
        noiseTrace.minimum = std::min(noiseTrace.minimum,noise);
        noiseTrace.maximum = std::max(noiseTrace.maximum,noise);
        if (!usable) {
            portEXIT_CRITICAL(&sampleLock);
            return;
        }
        ++noiseTrace.inRange;
        for (int i = 0; i < sampleSlots; ++i) {
            auto& sample = samples[i];
            if (sample.channel == channel && sample.count < MAX_RF_SAMPLES && !memcmp(sample.mac,bssid,6)) {
                sample.sumNoise += noise;
                sample.sumSnr += rssi-noise;
                ++sample.count;
                ++noiseTrace.retained;
                break;
            }
        }
    }
    portEXIT_CRITICAL(&sampleLock);
}

void beginListenChannel(uint8_t channel) {
    portENTER_CRITICAL(&sampleLock);
    noiseTrace = {};
    listenChannel = channel;
    portEXIT_CRITICAL(&sampleLock);
}

void finishListenChannel(uint8_t channel) {
    portENTER_CRITICAL(&sampleLock);
    listenChannel = 0;
    const NoiseTrace trace = noiseTrace;
    portEXIT_CRITICAL(&sampleLock);

    if (trace.frames) {
        Serial.printf("NOISE CH %u frames=%u usable=%u retained=%u raw_min=%d raw_max=%d\n",
                      unsigned(channel),trace.frames,trace.inRange,trace.retained,trace.minimum,trace.maximum);
    } else {
        Serial.printf("NOISE CH %u frames=0\n",unsigned(channel));
    }
}
}

bool startStation() {
    WiFi.persistent(false);
    if (!WiFi.mode(WIFI_STA)) return false;
    const esp_err_t band = esp_wifi_set_band_mode(WIFI_BAND_MODE_AUTO);
    if (band != ESP_OK) Serial.printf("Dual-band setup returned %s\n",esp_err_to_name(band));
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
    return true;
}

void reconnectStation() {
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
}

std::vector<AccessPoint> scanAccessPoints(bool passive, const String& ssid, Progress progress) {
    std::vector<AccessPoint> readings;
    for (int pass = 1; pass <= 3; ++pass) {
        progress(String("SCANNING ") + String(pass) + "/3");
        const int count = WiFi.scanNetworks(false,true,passive,passive ? 120 : 160);
        for (int index = 0; index < count; ++index) {
            const auto* record = static_cast<const wifi_ap_record_t*>(WiFiScanClass::getScanInfoByIndex(index));
            if (!record || !validChannel(record->primary) || record->rssi < -120 || record->rssi > 0) continue;
            const String name(reinterpret_cast<const char*>(record->ssid));
            if (ssid.length() && name != ssid) continue;
            const auto previous = std::find_if(readings.begin(),readings.end(),[&](const AccessPoint& item) {
                return item.channel == record->primary && !memcmp(item.mac.data(),record->bssid,6);
            });
            if (previous != readings.end()) {
                previous->rssiTotal += record->rssi;
                ++previous->sampleCount;
            } else {
                AccessPoint added{name,{},record->primary,record->rssi,1};
                memcpy(added.mac.data(),record->bssid,6);
                readings.push_back(added);
            }
        }
        WiFi.scanDelete();
    }
    std::sort(readings.begin(),readings.end(),[](const AccessPoint& a, const AccessPoint& b) {
        return a.rssi() > b.rssi();
    });
    if (readings.size() > MAX_READINGS) readings.resize(MAX_READINGS);
    return readings;
}

void collectChannelSnr(std::vector<AccessPoint>& points, Progress progress) {
    if (points.empty()) return;
    bool seen[178] = {};
    portENTER_CRITICAL(&sampleLock);
    sampleSlots = points.size();
    listenChannel = 0;
    for (size_t i = 0; i < points.size(); ++i) {
        samples[i] = {};
        memcpy(samples[i].mac,points[i].mac.data(),6);
        samples[i].channel = points[i].channel;
        seen[points[i].channel] = true;
    }
    portEXIT_CRITICAL(&sampleLock);

    WiFi.setAutoReconnect(false);
    WiFi.disconnect(false,false);
    const uint32_t started = millis();
    while (WiFi.status() == WL_CONNECTED && millis()-started < 2000) delay(25);
    const wifi_promiscuous_filter_t filter{WIFI_PROMIS_FILTER_MASK_MGMT};
    const bool receiving = esp_wifi_set_promiscuous_filter(&filter) == ESP_OK &&
                           esp_wifi_set_promiscuous_rx_cb(receiveManagement) == ESP_OK &&
                           esp_wifi_set_promiscuous(true) == ESP_OK;
    if (receiving) {
        for (int channel = 1; channel <= 177; ++channel) {
            if (!seen[channel]) continue;
            progress(String("MEASURING SNR / CH ") + String(channel));
            if (esp_wifi_set_channel(channel,WIFI_SECOND_CHAN_NONE) != ESP_OK) {
                Serial.printf("Channel %d unavailable for SNR\n",channel);
                continue;
            }
            beginListenChannel(channel);
            delay(SNR_DWELL_MS);
            finishListenChannel(channel);
        }
    } else Serial.println("Wi-Fi receive metadata unavailable");
    esp_wifi_set_promiscuous(false);
    esp_wifi_set_promiscuous_rx_cb(nullptr);

    int valid = 0;
    portENTER_CRITICAL(&sampleLock);
    for (size_t i = 0; i < points.size(); ++i) if (samples[i].count >= MIN_RF_SAMPLES) {
        points[i].noise = float(samples[i].sumNoise)/samples[i].count;
        points[i].snr = float(samples[i].sumSnr)/samples[i].count;
        ++valid;
    }
    portEXIT_CRITICAL(&sampleLock);
    Serial.printf("Valid per-AP SNR samples: %d/%u readings\n",valid,unsigned(points.size()));
    reconnectStation();
}

String printBssid(const AccessPoint& point) {
    char identifier[18];
    const auto& b = point.mac;
    snprintf(identifier,sizeof(identifier),"%02X:%02X:%02X:%02X:%02X:%02X",b[0],b[1],b[2],b[3],b[4],b[5]);
    return identifier;
}
}
