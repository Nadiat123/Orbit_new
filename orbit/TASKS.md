# ORBIT prototype tasks

## Laptop application

1. [x] Add a two-point distance ruler that uses the saved scale. Verified in Chrome with calibrated test plans in metres and feet, including zoom and pan. Physical-distance comparison is tracked under Final verification.
2. [x] Remove **Record demo reading** from the operational point panel.
3. [x] Remove **Measure at this point** and its laptop capture controls. Use the handheld to capture readings.

## Handheld firmware

4. [ ] Poll for laptop point changes every five seconds while idle. Sync additions and deletions automatically and redraw only when needed.
5. [x] Move the red selection marker when a different location is tapped before capture. Marker moves now repaint the two small marker regions. SPI transfer and edge clipping passed simulation.
6. [x] Show visible pressed feedback for **CAPTURE** and **SYNC**. Both buttons show a teal pressed state with a light outline for at least 180 ms and trigger once per hold. Timing and colors passed simulation.
7. [x] Add the ORBIT header and active survey name. Verified the 480 x 280 map, coordinate transforms, and matching RGB565 payload in simulation and integration checks.
8. [ ] Verify physical tap accuracy on the ESP32. Firmware now calibrates on four screen-space targets and checks a fifth on first run, then saves the result. Offset, skew, sample averaging, and calibration reuse passed simulation.
9. [x] Wait for a fresh **Send to device** on each handheld startup. Reuse the cached map during Wi-Fi reconnects and skip redraws when sync finds no changes. Integration checks passed.
10. [x] Retry Wi-Fi and sync while preserving the last good map. Retry unsent readings from RAM with the original measurement IDs. Integration checks passed for an interrupted map download and a lost upload response.

## Final verification

- [ ] Power-cycle the ESP32, confirm it waits for **Send to device**, then verify Wi-Fi reconnect reuses the map.

- [ ] Confirm quick marker moves and teal feedback for both buttons on the ESP32 display

- [ ] Calibration accuracy against a known physical distance
- [ ] Handheld captures and reading display on the laptop
- [ ] Automatic synchronization after laptop point additions and deletions
- [ ] RSSI heatmaps
- [ ] AP and frequency-band filtering
- [ ] CSV export
- [ ] Survey switching
- [ ] Measurement persistence after restart
- [ ] Standalone handheld operation

Tasks 1 and 2 passed the frontend build, 12 frontend tests, and a Chrome smoke test with fixture data. Keep MicroPython for the prototype. Full-channel noise and SNR collection is deferred until the application is finalized.
