# ESP32-S3 BLE Debugger

Windows desktop tools for validating the ESP32-S3 BLE GATT demo without a phone app.

The target firmware behavior is:

- BLE device name: `ESP32S3_BLE_TEST`
- Default read value: `hello from esp32s3`
- Write `ping` and read or notify `pong`
- `ping` HEX: `70 69 6E 67`
- `pong` HEX: `70 6F 6E 67`

## Install

Use Python on Windows, then install the BLE dependency:

```powershell
cd D:\ESP32_Workspace\esp32s3_wireless_base\tools\ble_debugger
pip install -r requirements.txt
```

## Run The CLI

```powershell
python ble_console.py
```

The CLI scans for `ESP32S3_BLE_TEST`, connects, lists services and characteristics, selects the demo characteristic, reads the value, writes `ping`, reads back `pong`, and subscribes to notify when supported.

## Run The GUI

```powershell
python ble_debugger_gui.py
```

The GUI provides:

- `Scan`
- `Connect`
- `Disconnect`
- `Read`
- `Write ping`
- `Subscribe Notify`
- `Clear Log`

It shows scanned devices, connection state, selected characteristic UUID and handle, read data as HEX and UTF-8, and notify data as HEX and UTF-8.

## Use

1. Build, flash, and run the ESP32-S3 firmware.
2. Confirm the serial monitor prints `advertising started`.
3. Run the CLI or GUI tool.
4. In the GUI, click `Scan`.
5. Select `ESP32S3_BLE_TEST`, then click `Connect`.
6. Click `Read` and confirm `hello from esp32s3`.
7. Click `Subscribe Notify` if you want notifications.
8. Click `Write ping`.
9. Confirm the log shows:

```text
Write string: ping
Write HEX: 70 69 6E 67
```

10. Read or notify should show:

```text
UTF-8: pong
HEX: 70 6F 6E 67
```

## Common Issues

### Cannot Find The BLE Device

- Confirm the board is flashed and powered.
- Confirm the serial monitor prints `advertising started`.
- Keep the ESP32-S3 close to the Windows PC.
- Toggle Windows Bluetooth off and on.
- Run `Scan` again.

### Windows Bluetooth Is Already Connected Elsewhere

- Disconnect phone BLE apps such as nRF Connect from `ESP32S3_BLE_TEST`.
- Close other Windows BLE tools that may already hold the connection.
- Power-cycle the board if the central connection was not released cleanly.

### Python Cannot Import Bleak

Run:

```powershell
pip install -r requirements.txt
```

If multiple Python versions are installed, use the same interpreter for install and run:

```powershell
python -m pip install -r requirements.txt
python ble_console.py
```

### Windows Shows Old Services

Windows may cache BLE service discovery. If the ESP32 firmware changed but the tool still shows old services:

- Disconnect all BLE clients from the board.
- Turn Windows Bluetooth off and on.
- Reboot the ESP32-S3.
- Run `Scan` and `Connect` again.
