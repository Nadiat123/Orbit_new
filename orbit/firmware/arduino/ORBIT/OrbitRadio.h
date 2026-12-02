#pragma once
#include "OrbitNetwork.h"
#include <array>
#include <vector>

namespace orbit {
struct AccessPoint {
    String ssid;
    std::array<uint8_t,6> mac;
    int channel, rssiTotal, sampleCount;
    float noise = NAN, snr = NAN;
    float rssi() const { return float(rssiTotal)/sampleCount; }
};
bool startStation();
void reconnectStation();
std::vector<AccessPoint> scanAccessPoints(bool passive, const String& ssid, Progress progress);
void collectChannelSnr(std::vector<AccessPoint>& accessPoints, Progress progress);
String printBssid(const AccessPoint& point);
}
