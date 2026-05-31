# ESP32-S3 BLE Debugger

Windows desktop tools for validating the ESP32-S3 BLE GATT demo without a phone app.

The target firmware behavior is:

- BLE device name: `ESP32S3_BLE_TEST`
- Default read value: `hello from esp32s3`
- Write `ping` and read or notify `pong`
- `ping` HEX: `70 69 6E 67`
- `pong` HEX: `70 6F 6E 67`
- Write `TIME:<unix_epoch_seconds>:<tz_offset_minutes>` and read `TIME_OK:<formatted_time>`

## Recommended Windows Use

1. Double click `install.bat`
2. Double click `run_gui.bat`

`install.bat` creates a local `.venv` and installs the required Python packages there. `run_gui.bat` always uses that `.venv`, so it does not depend on whichever Python happens to be the Windows default.

## Install

Recommended:

```text
install.bat
```

Manual equivalent:

```powershell
cd D:\ESP32_Workspace\esp32s3_wireless_base\tools\ble_debugger
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run The CLI

One-click PC time sync:

```text
run_console.bat
```

Manual CLI:

```powershell
python ble_console.py
```

The CLI scans for `ESP32S3_BLE_TEST`, connects, lists services and characteristics, selects the demo characteristic, reads the value, writes `ping`, reads back `pong`, and subscribes to notify when supported.

To send the current PC time:

```powershell
python ble_console.py --send-time
```

To send PC time without notify:

```powershell
python ble_console.py --send-time --no-notify
```

To override the timezone offset in minutes:

```powershell
python ble_console.py --send-time --tz-offset-min 480
```

If Windows cannot subscribe to notify, run read/write verification without notify:

```powershell
python ble_console.py --no-notify
```

The baseline verification is `write ping -> read pong`. Notify is useful when the Windows Bluetooth stack accepts the subscription, but it is not required for the basic GATT read/write test.

## Run The GUI

Recommended:

```text
run_gui.bat
```

Manual GUI:

```powershell
python ble_debugger_gui.py
```

The GUI provides:

- `Scan`
- `Connect`
- `Disconnect`
- `Read`
- `Write ping`
- `Send PC Time`
- `Subscribe Notify`
- `Clear Log`

It shows scanned devices, connection state, selected characteristic UUID and handle, read data as HEX and UTF-8, time sync command data as HEX and UTF-8, and notify data as HEX and UTF-8.

## Package The GUI EXE

After running `install.bat`, package a single-file Windows GUI executable:

```text
package_exe.bat
```

The output is:

```text
dist\ESP32S3_BLE_Debugger.exe
```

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

If notify subscribe fails in the GUI, the log shows a warning and the connection remains usable. Continue with `Read` and `Write ping`.

To synchronize time from the GUI:

1. Click `Send PC Time`.
2. Confirm the log shows a command like:

```text
Time sync command: TIME:1780231234:480
Write HEX: 54 49 4D 45 3A 31 37 38 30 32 33 31 32 33 34 3A 34 38 30
```

3. The read response should start with:

```text
TIME_OK:
```

4. Refresh `http://192.168.4.1/` while connected to `ESP32S3_TEST_AP` and confirm the displayed time advances.

## Time Sync Protocol

The command format is:

```text
TIME:<unix_epoch_seconds>:<tz_offset_minutes>
```

Example:

```text
TIME:1780231234:480
```

Fields:

- `1780231234`: Unix epoch seconds.
- `480`: timezone offset minutes. UTC+8 is `480`; UTC-7 is `-420`.

Firmware responses:

- `TIME_OK:<formatted_time>`: time was accepted and formatted in local time.
- `TIME_ERR`: command parse or time update failed.

The firmware saves the received epoch and its monotonic timer value, then computes current time from elapsed monotonic time. No network time or filesystem is required.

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

The GUI may show:

```text
ERROR: Python package 'bleak' is not installed.
Recommended: run install.bat, then run_gui.bat.
```

This usually happens on Windows when:

- Multiple Python versions are installed.
- The GUI was started by a Python environment that does not have `bleak`.
- `pip install bleak` was run for a different Python than the one launching the GUI.

Recommended fix:

```text
install.bat
run_gui.bat
```

The `.venv` created by `install.bat` fixes the dependency environment for the debugger.

Manual fix:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe ble_debugger_gui.py
```

### Windows Shows Old Services

Windows may cache BLE service discovery. If the ESP32 firmware changed but the tool still shows old services:

- Disconnect all BLE clients from the board.
- Turn Windows Bluetooth off and on.
- Reboot the ESP32-S3.
- Run `Scan` and `Connect` again.

### Demo Characteristic Not Found

The correct demo characteristic UUID is:

```text
9ecadc24-0ee5-a9e0-93f3-a3b50200406e
```

If the debugger only lists standard services or characteristics such as `00001800`, `00001801`, or `00002b29`, Windows did not discover the ESP32-S3 custom demo service. The tool intentionally stops instead of falling back to a standard GATT characteristic.

The debugger also asks Bleak/WinRT not to use cached services, because stale Windows GATT cache entries can expose old handles that fail with `Unreachable` during read or write.
If the debugger selects the correct UUID but read or write still reports `Unreachable`, remove the paired `ESP32S3_BLE_TEST` device from Windows Bluetooth settings and run the tool again.

Common causes:

- Windows BLE service cache is stale.
- The Windows Bluetooth settings page or another BLE client is holding the connection.
- The board is not flashed with the expected `feature/ble-time-sync` firmware.
- The ESP32 needs to be power-cycled after flashing or after a stale central connection.

Recovery steps:

- Close all BLE clients.
- Remove the paired `ESP32S3_BLE_TEST` device from Windows Bluetooth settings.
- Turn Windows Bluetooth off and on.
- Power-cycle the ESP32.
- Confirm the board is flashed with the `feature/ble-time-sync` firmware.

### Notify Subscribe Fails On Windows

Windows may report notify subscription errors because of Bluetooth cache state, the system BLE stack, or a stale connection. For example, Bleak may report `Could not start notify ... Unreachable`.

- First verify the core path with `python ble_console.py --no-notify`.
- Treat `write ping -> read pong` as the baseline validation.
- Disconnect phone BLE apps and other Windows BLE tools from `ESP32S3_BLE_TEST`.
- Toggle Windows Bluetooth off and on, then reconnect.
- Use notify after read/write is working.
