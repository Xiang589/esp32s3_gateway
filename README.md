# ESP32-S3 Wireless Base

This project is a maintainable ESP-IDF scaffold for future ESP32-S3 WiFi and BLE bringup work.

## Current Status

The base project structure and module boundaries are in place. Real WiFi SoftAP, WiFi STA, HTTP Server, BLE Advertising, and BLE GATT behavior are not implemented yet.

The `app_wifi` and `app_ble` components currently expose only `init`, `start`, and `stop` interfaces with log stubs.

## Environment

- ESP-IDF: v6.0.1
- Target: `esp32s3`
- Flash: 16MB
- Development: VS Code + ESP-IDF Extension
- Arduino: not used
- PlatformIO: not used

## Build

```powershell
idf.py set-target esp32s3
idf.py build
```

## Flash And Monitor

Replace `COMx` with the actual serial port.

```powershell
idf.py -p COMx flash monitor
```

## Directory Structure

```text
.
├─ CMakeLists.txt              Root ESP-IDF project entry.
├─ sdkconfig.defaults          Default target, flash, and log configuration.
├─ main/                       Application startup flow only.
├─ components/
│  ├─ app_board/               Board-level configuration and initialization.
│  ├─ app_common/              Shared macros, version info, and error helpers.
│  ├─ app_wifi/                WiFi lifecycle interface stubs.
│  └─ app_ble/                 BLE lifecycle interface stubs.
└─ docs/
   └─ bringup.md               Bringup notes and future validation plan.
```

## Follow-up Development Plan

1. WiFi SoftAP validation.
2. HTTP Server validation.
3. BLE Advertising validation.
4. BLE GATT Read/Write validation.
