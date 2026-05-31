# Bringup Notes

## Scope

This project now validates the ESP32-S3 wireless baseline with:

- WiFi SoftAP
- Minimal HTTP server
- BLE advertising
- BLE GATT read/write/notify
- BLE time sync into the firmware time base
- WiFi HTTP time display and JSON status

Current end-to-end path: PC BLE sends time -> ESP32 `app_time` stores base time -> WiFi page displays updated time.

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
4. Initialize time module.
5. Initialize WiFi module.
6. Initialize BLE module.
7. Start WiFi SoftAP and HTTP server.
8. Start BLE host task and advertising.
9. Print `system bringup done`.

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

3. Expected response before BLE time sync:

```text
ESP32-S3 WiFi AP OK
Time not synced
```

Expected monitor log:

```text
HTTP GET / from socket ...
```

4. Visit:

```text
http://192.168.4.1/status
```

Before sync, `time_valid` should be `false`. After sync, it should be `true` and include `epoch`, `local_time`, and `tz_offset_min`.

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

## BLE Time Sync Verification

The demo characteristic accepts:

```text
TIME:<unix_epoch_seconds>:<tz_offset_minutes>
```

Example:

```text
TIME:1780231234:480
```

Expected behavior:

- Monitor prints `received time sync command`.
- Monitor prints the received `epoch` and `timezone offset`.
- Monitor prints `formatted local time=...`.
- Characteristic value changes to `TIME_OK:<formatted_time>`.
- If the command cannot be parsed or applied, the characteristic value changes to `TIME_ERR`.

Use the PC BLE debugger:

```powershell
cd tools\ble_debugger
python ble_console.py --send-time --no-notify
```

Then refresh:

```text
http://192.168.4.1/
```

Expected response after sync:

```text
ESP32-S3 WiFi AP OK
Current time: 2026-05-31 14:20:34 UTC+08:00
Unix epoch: 1780231234
Time source: BLE
Time zone offset: 480 minutes
```

Refresh several times. The displayed time should advance based on `esp_timer_get_time()`. Send time again from the PC tool to set a new base.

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
- BLE time sync is RAM-only and resets after reboot.
- No OTA, filesystem, provisioning, authentication portal, or production security model is included.

## Next Improvements

- Move WiFi AP credentials into Kconfig or NVS.
- Add explicit GATT UUID documentation for mobile test scripts.
- Add connection counters and basic runtime diagnostics.
- Add hardware-in-loop test notes after manual board validation.
