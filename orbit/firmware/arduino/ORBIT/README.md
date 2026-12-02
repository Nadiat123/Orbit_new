# ORBIT Arduino firmware

Open **ORBIT.ino** in Arduino IDE. Keep the entire ORBIT folder together so the configuration header and C++ modules open as part of the same sketch.

## Setup

1. In Arduino IDE, install **esp32 by Espressif Systems** in Boards Manager. The ESP32-C5 core used for verification is **3.3.12**. See [Espressif's installation guide](https://docs.espressif.com/projects/arduino-esp32/en/latest/installing.html) if Boards Manager needs the Espressif package URL.
2. Select the exact ESP32-C5 board under **Tools → Board**. For the Espressif generic target, choose **ESP32C5 Dev Module**. Use the flash size and PSRAM settings that match your module. The generic 4 MB **No OTA (2MB APP/2MB SPIFFS)** partition scheme has room for this sketch and the optional map cache. For native USB serial, enable **USB CDC On Boot** when your board provides that option.
3. Open **OrbitConfig.h**. Enter the Wi-Fi SSID, password, laptop API URL, and matching ORBIT device token. The laptop API URL takes the form **http://YOUR_LAPTOP_IP:8001** without a trailing slash. Reuse the values from your local MicroPython configuration. Keep the filled-in header private.
4. Click **Verify** to compile. Once you choose to replace the firmware on the board, first preserve any MicroPython files you need and check the ESP32-C5 flash and partition selections. Use the IDE's Upload button only when ready to switch. Verify does not write to the ESP32.

The sketch uses libraries included in Arduino-ESP32. The existing ORBIT FastAPI backend and dashboard are required. This folder includes all Arduino sketch source files.

## First capture

1. With the laptop backend running on port **8001**, open Serial Monitor at **115200** after the Arduino sketch is running.
2. At the five touchscreen targets, press each crosshair center briefly and lift between targets. Arduino stores the calibration in its Preferences storage. Future boots reuse it. Set **RECALIBRATE_TOUCH** to **true** only when you want to collect it again.
3. Wait for **Send survey from laptop** on the handheld. Open the survey in the ORBIT dashboard and click **Send to device**.
4. Tap a map location and press **CAPTURE**. Open the point on the laptop and check its readings and CSV. In an **Active** survey, choose the same SSID configured on this ESP32. Throughput uses local HTTP and packet tests use UDP port **8002**. If UDP replies are unavailable, latency falls back to HTTP and the UDP-only fields stay empty.
5. **SYNC** refreshes points and can restore the TFT from the cache. During normal captures, the screen updates only the affected overlays and the map is fetched again only for a new survey or revision.

## Estimated SNR

The sketch receives beacon and probe-response metadata for access points detected in the three scan passes. It matches samples by BSSID and channel, then averages the observed noise floor and the paired frame **RSSI minus noise floor**. A reading needs at least three usable samples before it includes **noise_dbm** and **snr_db**. The reported scan RSSI is averaged independently over the survey scans. The SNR field is an estimate, and the internal validation flag remains false.

The ESP32-C5 listens on one channel at a time. It briefly leaves the laptop Wi-Fi network for the SNR sweep, reconnects, and retries the queued upload using the original measurement IDs if needed. Passive uses the Arduino driver's passive Wi-Fi scan and does not run Active link tests. Some channels may yield no usable packets. The terminal reports how many readings included SNR.

## Map cache and wiring

The RGB565 map uses 268,800 bytes. The sketch prefers PSRAM and can use LittleFS when fitted RAM is insufficient. LittleFS is mounted without formatting by default. On a board without PSRAM, use an Arduino partition layout with filesystem space. Enable **FORMAT_CACHE_IF_NEEDED** only when you intend to initialize that filesystem and have preserved any existing contents.

| Signal | ESP32-C5 GPIO |
| --- | --- |
| TFT CS | 8 |
| TFT DC | 24 |
| TFT reset | 5 |
| XPT2046 CS | 4 |
| XPT2046 IRQ | 1 |
| Shared SPI SCK | 10 |
| Shared SPI MOSI | 23 |
| Shared SPI MISO | 9 |

Hardware checks after Verify include display orientation, touchscreen calibration, Wi-Fi reconnection after the SNR sweep, and valid SNR on at least one observed channel in each band.
