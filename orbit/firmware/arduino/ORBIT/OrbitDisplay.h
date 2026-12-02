#pragma once
#include <Arduino.h>
#include <vector>

namespace orbit {
constexpr int W = 480, H = 320, MAP_TOP = 20, STATUS_TOP = 300, MAP_H = 280;
constexpr size_t MAP_BYTES = W * MAP_H * 2;

struct XY { int x = -1, y = -1; };
inline bool operator==(XY a, XY b) { return a.x == b.x && a.y == b.y; }
struct Box { int left, top, right, bottom; };
struct SurveyPoint {
    String id, label;
    float x, y;
    bool measured;
};
enum class Button { None, Sync, Capture };

XY screenPosition(const SurveyPoint& point);
Box cursorBounds(XY position);
std::vector<Box> changedRegions(const std::vector<SurveyPoint>& previous,
                                const std::vector<SurveyPoint>& current);
void beginDisplay();
void resetDisplay();
void drawHeader(const String& name);
void drawStatus(const String& message, Button pressed = Button::None);
void drawButton(Button button, bool pressed);
void drawMap(const uint8_t* bytes, const char* filename,
             const std::vector<SurveyPoint>& points, XY cursor, Box area);
void setupTouch();
bool readTouch(XY& position);
}
