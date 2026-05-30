# Bringup Notes

## Scope

This project now validates the ESP32-S3 wireless baseline with:

- WiFi SoftAP
- Minimal HTTP server
- BLE advertising
- BLE GATT read/write/notify

The implementation uses ESP-IDF v6.0.1 APIs only. Arduino and PlatformIO are not used.

## Build Baseline

- Target: `esp32s3`
- Flash: 16MB
- Partition table: custom single factory app, 3MB app size
- WiFi stack: ESP-IDF `esp_netif`, `esp_event`, `esp_wifi`
- HTTP stack: ESP-IDF `esp_http_server`
- BLE stack: ESP-NimBLE
- Classic Bluetooth/SPP: not enabled

## Startup Flow

1. Print project startup banner.
2. Initialize NVS.
3. Initialize board layer.
4. Initialize WiFi module.
5. Initialize BLE module.
6. Start WiFi SoftAP and HTTP server.
7. Start BLE host task and advertising.
8. Print `system bringup done`.

## WiFi SoftAP Verification

Expected AP configuration:

```text
SSID: ESP32S3_TEST_AP
Password: 12345678
Channel: 6
Max stations: 4
AP IP: 192.168.4.1
```

Expected monitor logs:

```text
WiFi init done
SoftAP started
SSID=ESP32S3_TEST_AP password=12345678 channel=6 max_connection=4
AP IP address: 192.168.4.1
station connected, mac=..., aid=...
station disconnected, mac=..., aid=..., reason=...
```

## HTTP Verification

1. Connect a phone or computer to `ESP32S3_TEST_AP`.
2. Visit:

```text
http://192.168.4.1/
```

3. Expected response:

```text
ESP32-S3 WiFi AP OK
```

Expected monitor log:

```text
HTTP GET / from socket ...
```

## BLE Advertising Verification

Expected BLE device name:

```text
ESP32S3_BLE_TEST
```

Expected monitor logs:

```text
BLE init done
BLE host task started
advertising started
connected, conn_handle=...
disconnected, reason=...
```

## BLE GATT Verification

The demo exposes one custom service with one characteristic supporting read, write, and notify.

Default characteristic value:

```text
hello from esp32s3
```

Write test:

```text
ping
```

Expected behavior:

- Monitor prints `write data: ping`.
- Characteristic value changes to `pong`.
- If notify is subscribed, monitor prints `notify sent: pong`.
- The BLE client receives or can read `pong`.

## Build Commands Used

```powershell
idf.py set-target esp32s3
idf.py build
```

## Flash And Monitor

Manual hardware validation should use:

```powershell
idf.py -p COMx flash monitor
```

Replace `COMx` with the actual serial port.

## Current Limitations

- HTTP server only handles `GET /`.
- SoftAP credentials are compile-time constants.
- BLE uses a single custom characteristic.
- BLE notify is sent only after writes when a client has subscribed.
- No persistence is implemented for GATT value changes.
- No OTA, filesystem, provisioning, authentication portal, or production security model is included.

## Next Improvements

- Move WiFi AP credentials into Kconfig or NVS.
- Add a small status JSON endpoint.
- Add explicit GATT UUID documentation for mobile test scripts.
- Add connection counters and basic runtime diagnostics.
- Add hardware-in-loop test notes after manual board validation.
