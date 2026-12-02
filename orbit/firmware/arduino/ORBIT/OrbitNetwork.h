#pragma once
#include <Arduino.h>
#include <HTTPClient.h>
#include <cJSON.h>
#include <memory>

namespace orbit {
using Json = std::unique_ptr<cJSON, decltype(&cJSON_Delete)>;
inline Json jsonObject() { return Json(cJSON_CreateObject(), cJSON_Delete); }

bool httpBegin(HTTPClient& http, const String& path);
Json getJson(const String& path);
String fieldString(const cJSON* object, const char* key);
double fieldNumber(const cJSON* object, const char* key, double fallback = 0);
int postJson(const String& path, const String& body);

struct LinkMetrics {
    float rtt = NAN, jitter = NAN, loss = NAN, download = NAN, upload = NAN;
};
using Progress = void (*)(const String&);
LinkMetrics measureLink(Progress progress);
void addLinkMetrics(cJSON* object, const LinkMetrics& values);
}
