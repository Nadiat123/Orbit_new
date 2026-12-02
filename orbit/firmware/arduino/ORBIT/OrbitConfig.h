#pragma once

namespace orbit {
constexpr char WIFI_SSID[] = "";
constexpr char WIFI_PASSWORD[] = "";
constexpr char API_URL[] = "http://YOUR_LAPTOP_IP:8001";
constexpr char DEVICE_TOKEN[] = "";
constexpr char DEVICE_ID[] = "orbit-esp32-c5-01";

// Match the existing ORBIT wiring.
constexpr int LCD_CS = 8, LCD_DC = 24, LCD_RESET = 5;
constexpr int TOUCH_CS = 4, TOUCH_IRQ = 1;
constexpr int SPI_SCK = 10, SPI_MOSI = 23, SPI_MISO = 9;
constexpr unsigned LCD_SPI_HZ = 10000000;
constexpr bool RECALIBRATE_TOUCH = false;

// Enable only if you intend to format the Arduino filesystem partition.
constexpr bool FORMAT_CACHE_IF_NEEDED = false;
constexpr unsigned POLL_MS = 5000;
constexpr unsigned SNR_DWELL_MS = 360;
}
