#include "OrbitDisplay.h"
#include "OrbitConfig.h"
#include <LittleFS.h>
#include <Preferences.h>
#include <SPI.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <set>
#include <tuple>

namespace orbit {
namespace {
constexpr uint16_t BLUE = 0x2D7F, TEAL = 0x2E39, OUTLINE = 0xBFFF;
constexpr uint16_t NAVY = 0x1169, RED = 0xF800, GRAY = 0xBDF7, WHITE = 0xFFFF, BLACK = 0;
constexpr int STRIP_ROWS = 8;
uint16_t strip[W * STRIP_ROWS];
uint8_t rgb[W * 3];
Box tile{};
int tileWidth = 0;

void command(uint8_t command, const uint8_t* bytes = nullptr, size_t count = 0) {
    digitalWrite(LCD_CS, LOW);
    digitalWrite(LCD_DC, LOW);
    SPI.transfer(command);
    if (count) {
        digitalWrite(LCD_DC, HIGH);
        for (size_t i = 0; i < count; ++i) SPI.transfer(bytes[i]);
    }
    digitalWrite(LCD_CS, HIGH);
}

void commandByte(uint8_t code, uint8_t value) { command(code, &value, 1); }

bool valid(Box area) { return area.left <= area.right && area.top <= area.bottom; }

Box clip(Box area, Box limit) {
    return {std::max(area.left, limit.left), std::max(area.top, limit.top),
            std::min(area.right, limit.right), std::min(area.bottom, limit.bottom)};
}

constexpr Box screen{0, 0, W - 1, H - 1};
constexpr Box mapScreen{0, MAP_TOP, W - 1, STATUS_TOP - 1};

void writeStrip() {
    const uint8_t columns[] = {uint8_t(tile.left >> 8), uint8_t(tile.left),
                               uint8_t(tile.right >> 8), uint8_t(tile.right)};
    const uint8_t rows[] = {uint8_t(tile.top >> 8), uint8_t(tile.top),
                            uint8_t(tile.bottom >> 8), uint8_t(tile.bottom)};
    SPI.beginTransaction(SPISettings(LCD_SPI_HZ, MSBFIRST, SPI_MODE0));
    command(0x2A, columns, sizeof(columns));
    command(0x2B, rows, sizeof(rows));
    command(0x2C);
    digitalWrite(LCD_DC, HIGH);
    digitalWrite(LCD_CS, LOW);
    for (int y = 0; y <= tile.bottom - tile.top; ++y) {
        const uint16_t* source = strip + y * tileWidth;
        for (int x = 0; x < tileWidth; ++x) {
            const uint16_t value = source[x];
            const uint8_t r = (value >> 11) & 31, g = (value >> 5) & 63, b = value & 31;
            rgb[x * 3] = (r << 3) | (r >> 2);
            rgb[x * 3 + 1] = (g << 2) | (g >> 4);
            rgb[x * 3 + 2] = (b << 3) | (b >> 2);
        }
        SPI.writeBytes(rgb, tileWidth * 3);
    }
    digitalWrite(LCD_CS, HIGH);
    SPI.endTransaction();
}

template <typename Paint>
void paint(Box area, Paint draw) {
    if (!valid(area)) return;
    for (int row = area.top; row <= area.bottom; row += STRIP_ROWS) {
        tile = {area.left, row, area.right, std::min(area.bottom, row + STRIP_ROWS - 1)};
        tileWidth = tile.right - tile.left + 1;
        draw();
        writeStrip();
    }
}

void fill(Box area, uint16_t color) {
    area = clip(area, tile);
    if (!valid(area)) return;
    for (int y = area.top; y <= area.bottom; ++y) {
        auto* start = strip + (y - tile.top) * tileWidth + area.left - tile.left;
        std::fill_n(start, area.right - area.left + 1, color);
    }
}

void pixel(int x, int y, uint16_t color) {
    if (x >= tile.left && x <= tile.right && y >= tile.top && y <= tile.bottom)
        strip[(y - tile.top) * tileWidth + x - tile.left] = color;
}

void line(XY a, XY b, uint16_t color) {
    if (!valid(clip({std::min(a.x,b.x),std::min(a.y,b.y),std::max(a.x,b.x),std::max(a.y,b.y)},tile)))
        return;
    const int dx = abs(b.x - a.x), sx = a.x < b.x ? 1 : -1;
    const int dy = -abs(b.y - a.y), sy = a.y < b.y ? 1 : -1;
    int error = dx + dy;
    while (true) {
        pixel(a.x, a.y, color);
        if (a == b) break;
        const int step = 2 * error;
        if (step >= dy) { error += dy; a.x += sx; }
        if (step <= dx) { error += dx; a.y += sy; }
    }
}

void dot(XY p, int radius, uint16_t color) {
    if (p.y + radius < tile.top || p.y - radius > tile.bottom) return;
    for (int dy = -radius; dy <= radius; ++dy) {
        const int width = int(sqrtf(radius * radius - dy * dy));
        fill({p.x - width, p.y + dy, p.x + width, p.y + dy}, color);
    }
}

void arrow(XY a, XY b) {
    line(a, b, BLUE);
    const float x = b.x - a.x, y = b.y - a.y, distance = hypotf(x, y);
    if (distance <= 18) return;
    const XY mid{(a.x + b.x) / 2, (a.y + b.y) / 2};
    for (int sign : {-1, 1}) {
        line(mid, {int(mid.x - 9*x/distance + sign*5*y/distance),
                   int(mid.y - 9*y/distance - sign*5*x/distance)}, BLUE);
    }
}

constexpr char alphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-./:?!_+% ";
constexpr uint8_t glyphs[][7] = {
    {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{14,17,16,16,16,17,14},
    {30,17,17,17,17,17,30},{31,16,16,30,16,16,31},{31,16,16,30,16,16,16},
    {14,17,16,23,17,17,15},{17,17,17,31,17,17,17},{14,4,4,4,4,4,14},
    {7,2,2,2,2,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17},{17,25,21,19,17,17,17},{14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16},{14,17,17,17,21,18,13},{30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30},{31,4,4,4,4,4,4},{17,17,17,17,17,17,14},
    {17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4},{31,1,2,4,8,16,31},
    {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30},{2,6,10,18,31,2,2},{31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},{14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14},{0,0,0,31,0,0,0},{0,0,0,0,0,12,12},
    {1,1,2,4,8,16,16},{0,12,12,0,12,12,0},{14,17,1,2,4,0,4},
    {4,4,4,4,4,0,4},{0,0,0,0,0,0,31},{0,4,4,31,4,4,0},
    {17,2,4,8,16,17,0},{0,0,0,0,0,0,0}
};
static_assert(sizeof(glyphs) / sizeof(glyphs[0]) == sizeof(alphabet) - 1);

void text(int x, int y, const String& value, uint16_t color) {
    if (y + 6 < tile.top || y > tile.bottom) return;
    for (unsigned i = 0; i < value.length() && x < W; ++i, x += 6) {
        char c = value[i];
        if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
        const char* found = strchr(alphabet, c);
        if (!found || !c) found = strchr(alphabet, '?');
        const auto& glyph = glyphs[found - alphabet];
        for (int row = 0; row < 7; ++row)
            for (int col = 0; col < 5; ++col)
                if (glyph[row] & (16 >> col)) pixel(x + col, y + row, color);
    }
}

Box buttonArea(Button button) {
    return button == Button::Sync ? Box{282,301,354,318} : Box{360,301,478,318};
}

void buttonInStrip(Button button, bool pressed) {
    const Box bounds = buttonArea(button);
    fill(bounds, pressed ? TEAL : BLUE);
    if (pressed) {
        fill({bounds.left,bounds.top,bounds.right,bounds.top}, OUTLINE);
        fill({bounds.left,bounds.bottom,bounds.right,bounds.bottom}, OUTLINE);
    }
    text(button == Button::Sync ? 306 : 398, 306, button == Button::Sync ? "SYNC" : "CAPTURE",
         pressed ? BLACK : WHITE);
}

using Marker = std::tuple<int, int, String, bool>;
using Edge = std::tuple<int, int, int, int>;

std::set<Marker> markers(const std::vector<SurveyPoint>& points) {
    std::set<Marker> result;
    for (const auto& point : points) {
        const XY p = screenPosition(point);
        result.emplace(p.x,p.y,point.label,point.measured);
    }
    return result;
}

std::set<Edge> edges(const std::vector<SurveyPoint>& points) {
    std::set<Edge> result;
    XY previous;
    for (const auto& point : points) if (point.measured) {
        const XY p = screenPosition(point);
        if (previous.x >= 0) result.emplace(previous.x,previous.y,p.x,p.y);
        previous = p;
    }
    return result;
}

int labelX(int x) { return std::min(x + 8, W - 32); }
int labelY(int y) { return std::clamp(y - 4, MAP_TOP, STATUS_TOP - 10); }

constexpr XY calibrationTargets[] = {{45,35},{434,35},{45,284},{434,284},{240,160}};
struct TouchCalibration { float rawX, rawY, midX, midY, xx, xy, yx, yy; };
TouchCalibration calibrated{};

int touchValue(uint8_t commandByte) {
    digitalWrite(TOUCH_CS, LOW);
    SPI.transfer(commandByte);
    const uint16_t high = SPI.transfer(0);
    const uint16_t low = SPI.transfer(0);
    digitalWrite(TOUCH_CS, HIGH);
    return ((high << 8) | low) >> 3 & 4095;
}

bool sampleTouch(XY& raw, int count = 4, int spacing = 0) {
    if (digitalRead(TOUCH_IRQ) != LOW) return false;
    SPI.beginTransaction(SPISettings(200000, MSBFIRST, SPI_MODE0));
    int xsum = 0, ysum = 0, hits = 0;
    for (int i = 0; i < count; ++i) {
        const int x = touchValue(0xD0);
        const int y = touchValue(0x90);
        if (i && x >= 150 && y >= 150) { xsum += x; ysum += y; ++hits; }
        if (spacing && i + 1 < count) delay(spacing);
    }
    SPI.endTransaction();
    if (digitalRead(TOUCH_IRQ) != LOW || hits <= (count - 1) / 2) return false;
    raw = {(xsum + hits / 2) / hits, (ysum + hits / 2) / hits};
    return true;
}

XY applyTouch(XY raw, const TouchCalibration& c) {
    const float x = raw.x - c.rawX, y = raw.y - c.rawY;
    return {std::clamp(int(lroundf(c.midX + c.xx*x + c.xy*y)),0,W-1),
            std::clamp(int(lroundf(c.midY + c.yx*x + c.yy*y)),0,H-1)};
}

bool fitTouch(const XY (&raw)[5]) {
    const float ux = (raw[1].x + raw[3].x - raw[0].x - raw[2].x)/2.0f;
    const float uy = (raw[1].y + raw[3].y - raw[0].y - raw[2].y)/2.0f;
    const float vx = (raw[2].x + raw[3].x - raw[0].x - raw[1].x)/2.0f;
    const float vy = (raw[2].y + raw[3].y - raw[0].y - raw[1].y)/2.0f;
    const float determinant = ux*vy - uy*vx;
    if (fabsf(determinant) < 1000000) return false;
    const float sx = (calibrationTargets[3].x - calibrationTargets[0].x)/determinant;
    const float sy = (calibrationTargets[3].y - calibrationTargets[0].y)/determinant;
    TouchCalibration candidate{(raw[0].x+raw[1].x+raw[2].x+raw[3].x)/4.0f,
                               (raw[0].y+raw[1].y+raw[2].y+raw[3].y)/4.0f,
                               (calibrationTargets[0].x + calibrationTargets[3].x)/2.0f,
                               (calibrationTargets[0].y + calibrationTargets[3].y)/2.0f,
                               vy*sx, -vx*sx, -uy*sy, ux*sy};
    for (int i = 0; i < 5; ++i) {
        if (raw[i].x < 150 || raw[i].x > 4095 || raw[i].y < 150 || raw[i].y > 4095) return false;
        const XY p = applyTouch(raw[i], candidate);
        if (abs(p.x-calibrationTargets[i].x)>7 || abs(p.y-calibrationTargets[i].y)>7) return false;
    }
    calibrated = candidate;
    return true;
}
}

void beginDisplay() {
    pinMode(LCD_CS, OUTPUT);
    pinMode(LCD_DC, OUTPUT);
    pinMode(LCD_RESET, OUTPUT);
    pinMode(TOUCH_CS, OUTPUT);
    pinMode(TOUCH_IRQ, INPUT_PULLUP);
    digitalWrite(LCD_CS, HIGH);
    digitalWrite(TOUCH_CS, HIGH);
    SPI.begin(SPI_SCK, SPI_MISO, SPI_MOSI, -1);
    resetDisplay();
}

void resetDisplay() {
    digitalWrite(LCD_RESET, LOW);
    delay(30);
    digitalWrite(LCD_RESET, HIGH);
    delay(150);
    SPI.beginTransaction(SPISettings(LCD_SPI_HZ, MSBFIRST, SPI_MODE0));
    command(0x01);
    delay(150);
    command(0x11);
    delay(150);
    commandByte(0x3A, 0x66);
    commandByte(0x36, 0x28);
    command(0x29);
    SPI.endTransaction();
    delay(100);
}

void drawHeader(const String& name) {
    paint({0,0,W-1,MAP_TOP-1}, [&] {
        fill(tile, NAVY);
        text(8,6,"ORBIT",WHITE);
        fill({49,4,49,15}, TEAL);
        text(60,6,name.length() ? name : "NO ACTIVE SURVEY",WHITE);
    });
}

void drawStatus(const String& message, Button pressed) {
    paint({0,STATUS_TOP,W-1,H-1}, [&] {
        fill(tile, BLACK);
        text(3,306,message.substring(0,46), WHITE);
        buttonInStrip(Button::Sync, pressed == Button::Sync);
        buttonInStrip(Button::Capture, pressed == Button::Capture);
    });
}

void drawButton(Button button, bool pressed) {
    if (button == Button::None) return;
    paint(buttonArea(button), [&]{buttonInStrip(button, pressed);});
}

XY screenPosition(const SurveyPoint& point) {
    return {int(lroundf(point.x*(W-1))), MAP_TOP + int(lroundf(point.y*(MAP_H-1)))};
}

Box cursorBounds(XY p) {
    return {p.x-7,p.y-7,p.x+7,p.y+7};
}

std::vector<Box> changedRegions(const std::vector<SurveyPoint>& previous,
                                const std::vector<SurveyPoint>& current) {
    const auto before = markers(previous), after = markers(current);
    const auto beforeEdges = edges(previous), afterEdges = edges(current);
    std::vector<Marker> delta;
    std::vector<Edge> deltaEdges;
    std::set_symmetric_difference(before.begin(),before.end(),after.begin(),after.end(),std::back_inserter(delta));
    std::set_symmetric_difference(beforeEdges.begin(),beforeEdges.end(),afterEdges.begin(),afterEdges.end(),
                                  std::back_inserter(deltaEdges));
    std::vector<Box> result;
    for (const auto& [x,y,label,measured] : delta) {
        result.push_back({std::min(x-5,labelX(x)),std::min(y-5,labelY(y)),
                          std::max(x+5,labelX(x)+int(label.length())*6),std::max(y+5,labelY(y)+6)});
    }
    for (const auto& [x,y,u,v] : deltaEdges)
        result.push_back({std::min(x,u)-11,std::min(y,v)-11,std::max(x,u)+11,std::max(y,v)+11});
    return result;
}

void drawMap(const uint8_t* bytes, const char* filename,
             const std::vector<SurveyPoint>& points, XY cursor, Box area) {
    File image;
    if (filename && *filename) image = LittleFS.open(filename,"r");
    paint(clip(area,mapScreen), [&] {
        fill(tile,BLACK);
        for (int y = tile.top; y <= tile.bottom; ++y) {
            const size_t offset = ((y-MAP_TOP)*W+tile.left)*2;
            auto* target = reinterpret_cast<uint8_t*>(strip + (y-tile.top)*tileWidth);
            if (bytes) memcpy(target,bytes+offset,tileWidth*2);
            else if (image && image.seek(offset)) image.read(target,tileWidth*2);
        }
        XY prior;
        for (const auto& point : points) if (point.measured) {
            const XY p = screenPosition(point);
            if (prior.x >= 0) arrow(prior,p);
            prior = p;
        }
        for (const auto& point : points) {
            const XY p = screenPosition(point);
            dot(p,5,point.measured ? BLUE : GRAY);
            text(labelX(p.x),labelY(p.y),point.label,BLACK);
        }
        if (cursor.x >= 0) dot(cursor,7,RED);
    });
}

void setupTouch() {
    Preferences settings;
    const bool persistent = settings.begin("orbit-touch",false);
    XY raw[5];
    if (persistent && !RECALIBRATE_TOUCH &&
        settings.getBytesLength("affine-v1") == sizeof(raw) &&
        settings.getBytes("affine-v1",raw,sizeof(raw)) == sizeof(raw) && fitTouch(raw)) {
        settings.end();
        Serial.println("Loaded touchscreen calibration");
        return;
    }
    do {
        for (int i = 0; i < 5; ++i) {
            const XY target = calibrationTargets[i];
            paint(screen,[&] {
                fill(tile,NAVY);
                text(8,7,"ORBIT TOUCH CALIBRATION",WHITE);
                text(425,7,String(i+1)+"/5",WHITE);
                text(8,305,"HOLD THE CENTER OF EACH CROSS BRIEFLY",WHITE);
                line({target.x-9,target.y},{target.x+9,target.y},OUTLINE);
                line({target.x,target.y-9},{target.x,target.y+9},OUTLINE);
            });
            while (true) {
                while (digitalRead(TOUCH_IRQ) == LOW) delay(20);
                while (digitalRead(TOUCH_IRQ) == HIGH) delay(20);
                delay(35);
                if (sampleTouch(raw[i],7,4)) break;
            }
            while (digitalRead(TOUCH_IRQ) == LOW) delay(20);
        }
        if (fitTouch(raw)) break;
        drawStatus("MISSED TARGET. PLEASE RETRY");
        delay(1100);
    } while (true);
    if (persistent) {
        const bool saved = settings.putBytes("affine-v1",raw,sizeof(raw)) == sizeof(raw);
        settings.end();
        Serial.println(saved ? "Saved touchscreen calibration" : "Touch calibration active for this run");
    }
}

bool readTouch(XY& position) {
    XY raw;
    if (!sampleTouch(raw)) return false;
    position = applyTouch(raw,calibrated);
    return true;
}
}
