# ESP32-S3 Wireless Base

This project is an ESP-IDF v6.0.1 ESP32-S3 demo base for validating WiFi SoftAP, a minimal HTTP server, BLE advertising, and BLE GATT read/write/notify behavior.

It keeps application startup thin in `main/app_main.c`; board, common, WiFi/HTTP, and BLE logic live under `components/`.

## Current Features

- Target: `esp32s3`
- Flash size: 16MB
- Partition table: single 3MB factory app partition, no OTA and no filesystem
- WiFi SoftAP SSID: `ESP32S3_TEST_AP`
- WiFi SoftAP password: `12345678`
- WiFi channel: `6`
- Max SoftAP stations: `4`
- HTTP endpoint: `http://192.168.4.1/`
- HTTP root response includes: `ESP32-S3 WiFi AP OK`
- HTTP status endpoint: `http://192.168.4.1/status`
- BLE stack: ESP-NimBLE only
- BLE device name: `ESP32S3_BLE_TEST`
- BLE GATT characteristic default read value: `hello from esp32s3`
- BLE write behavior: writing `ping` updates the value to `pong` and sends notify when subscribed
- BLE time sync command: `TIME:<unix_epoch_seconds>:<tz_offset_minutes>`
- Time display: before sync, WiFi HTTP shows `Time not synced`; after BLE time sync, it shows the current BLE-sourced time

Classic Bluetooth/SPP, OTA, filesystems, cloud services, and complex security provisioning are intentionally out of scope.

## Build

Use an ESP-IDF terminal or the VS Code ESP-IDF Extension terminal.

```powershell
idf.py set-target esp32s3
idf.py build
```

## Flash

Replace `COMx` with the board serial port.

```powershell
idf.py -p COMx flash
```

## Monitor

```powershell
idf.py -p COMx monitor
```

Flash and monitor can also be combined:

```powershell
idf.py -p COMx flash monitor
```

Exit monitor with `Ctrl+]`.

## WiFi Verification

1. Flash the firmware and open monitor.
2. Confirm logs include:
   - `WiFi init done`
   - `SoftAP started`
   - `SSID=ESP32S3_TEST_AP password=12345678 channel=6 max_connection=4`
   - `AP IP address: 192.168.4.1`
3. On a phone or computer, connect to WiFi SSID `ESP32S3_TEST_AP`.
4. Use password `12345678`.
5. Monitor should print station connected/disconnected logs with MAC and AID.

## HTTP Verification

1. Connect the phone or computer to `ESP32S3_TEST_AP`.
2. Open a browser and visit:

```text
http://192.168.4.1/
```

3. Before BLE time sync, the page should include:

```text
ESP32-S3 WiFi AP OK
Time not synced
```

4. After BLE time sync, refresh the page. It should include:

```text
Current time: 2026-05-31 14:20:34 UTC+08:00
Unix epoch: 1780231234
Time source: BLE
Time zone offset: 480 minutes
```

5. Visit the status endpoint:

```text
http://192.168.4.1/status
```

Example response:

```json
{
  "project": "esp32s3_wireless_base",
  "wifi": "softap",
  "ble_device": "ESP32S3_BLE_TEST",
  "time_valid": true,
  "epoch": 1780231234,
  "local_time": "2026-05-31 14:20:34 UTC+08:00",
  "tz_offset_min": 480
}
```

6. Monitor should print an HTTP access log for each request.

## BLE Verification

Use a BLE scanner app such as nRF Connect.

1. Scan for BLE devices.
2. Confirm device `ESP32S3_BLE_TEST` is visible.
3. Connect to `ESP32S3_BLE_TEST`.
4. Find the custom service and characteristic.
5. Read the characteristic. Expected value:

```text
hello from esp32s3
```

6. Subscribe to notifications on the characteristic.
7. Write this UTF-8/text value:

```text
ping
```

8. Monitor should print `write data: ping`.
9. Read or notification should return:

```text
pong
```

### BLE Time Sync

The same BLE characteristic also accepts a time sync command:

```text
TIME:<unix_epoch_seconds>:<tz_offset_minutes>
```

Example for UTC+8:

```text
TIME:1780231234:480
```

On success, the characteristic value becomes:

```text
TIME_OK:2026-05-31 14:20:34 UTC+08:00
```

On parse or set failure, it becomes:

```text
TIME_ERR
```

The ESP32 saves the received epoch, timezone offset, and current monotonic timer. Later HTTP requests calculate current time from that base, so refreshing `http://192.168.4.1/` shows time advancing without needing another BLE write.

The PC debugger can send the current PC time:

```powershell
cd tools\ble_debugger
python ble_console.py --send-time
```

If notify is unreliable on Windows, use:

```powershell
python ble_console.py --send-time --no-notify
```

## Directory Structure

```text
.
├─ CMakeLists.txt
├─ partitions.csv
├─ sdkconfig.defaults
├─ main/
│  ├─ CMakeLists.txt
│  └─ app_main.c
├─ components/
│  ├─ app_board/
│  ├─ app_common/
│  ├─ app_wifi/
│  ├─ app_ble/
│  └─ app_time/
└─ docs/
   └─ bringup.md
```

## Common Issues

### AP Is Not Visible

- Confirm monitor shows `SoftAP started`.
- Confirm the board was flashed after `idf.py build`.
- Toggle WiFi off/on on the phone or computer.
- Stay close to the board during scanning.
- Make sure the device supports 2.4 GHz WiFi.

### Cannot Connect To AP

- Use password `12345678`.
- Forget the saved network and reconnect.
- Check monitor for station disconnect reason logs.
- Ensure no more than 4 stations are connected.

### HTTP Page Does Not Open

- Confirm the client is connected to `ESP32S3_TEST_AP`.
- Open `http://192.168.4.1/` explicitly, not HTTPS.
- Disable mobile data or VPN temporarily if the phone routes traffic away from the AP.
- Check monitor for HTTP request logs.

### BLE Device Is Not Visible

- Confirm monitor shows `BLE init done` and `advertising started`.
- Toggle Bluetooth off/on on the phone.
- Stop and restart the BLE scanner app.
- Keep the phone close to the board.
- Make sure the scanner is looking for BLE devices, not Classic Bluetooth devices.

### GATT Write Does Not Return `pong`

- Write `ping` as text or UTF-8 bytes.
- Subscribe to notify before writing if you want an immediate notification.
- If not subscribed, read the characteristic again after writing.

### Flash Or Monitor Fails

- Check the correct serial port, for example `COM3` or `COM8`.
- Close other serial monitors before flashing.
- Hold `BOOT`, tap `EN` or `RESET`, then release `BOOT` if auto-download fails.
- Use a data-capable USB cable.
- Lower baud rate from the VS Code ESP-IDF Extension if the connection is unstable.
