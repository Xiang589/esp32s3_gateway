# Bringup Notes

## Scope

This document tracks the base bringup path for the ESP32-S3 wireless scaffold.

Current scope is limited to project structure, module boundaries, NVS initialization, board initialization, and WiFi/BLE lifecycle stubs. Real WiFi, HTTP Server, and BLE behavior is intentionally deferred.

## Baseline

- ESP-IDF v6.0.1
- Target: `esp32s3`
- Flash size: 16MB
- PSRAM: disabled for the base scaffold
- Bluetooth direction: BLE only; Classic Bluetooth/SPP is out of scope for ESP32-S3 follow-up work

## Startup Flow

1. Print project startup banner.
2. Initialize NVS.
3. Initialize board layer.
4. Initialize WiFi stub layer.
5. Initialize BLE stub layer.
6. Start WiFi stub layer.
7. Start BLE stub layer.
8. Print `system bringup done`.

## Future Validation Goals

1. WiFi SoftAP validation.
2. HTTP Server validation.
3. BLE Advertising validation.
4. BLE GATT Read/Write validation.
