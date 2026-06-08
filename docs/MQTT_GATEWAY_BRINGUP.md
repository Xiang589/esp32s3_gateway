# MQTT Gateway Bring-Up

## Architecture

- ESP32-S3 Gateway is an MQTT client.
- Windows Motor Studio is an MQTT client.
- Mosquitto can run on the same Windows PC as Motor Studio.
- Motor Studio connects to `127.0.0.1:1883`.
- ESP32 connects to the Windows PC LAN IP on port `1883`, for example `192.168.1.xxx:1883`.

Motor Studio does not use a hidden device-direct business path for MQTT mode. Commands and telemetry flow through the broker.

## Topics

- `gateway/{device_id}/status`
- `gateway/{device_id}/telemetry`
- `gateway/{device_id}/event`
- `gateway/{device_id}/cmd/channel/set`
- `gateway/{device_id}/cmd/reboot`
- `gateway/{device_id}/cmd/ack`

Status is retained. Telemetry uses QoS 0. Commands and acknowledgements use QoS 1.

## Windows Broker Setup

1. Install Mosquitto for Windows from Eclipse Mosquitto.
2. Make `mosquitto.exe` available on `PATH`, install it under the normal `C:\Program Files\mosquitto` directory, or place it at `tools/mosquitto/mosquitto.exe`.
3. Optional: copy `tools/mosquitto/mosquitto.conf.example` to `tools/mosquitto/mosquitto.conf` if you want to customize it. Motor Studio uses `mosquitto.conf` when it exists; otherwise it falls back to `mosquitto.conf.example` for the first lab launch.
4. Allow inbound TCP port `1883` through Windows Firewall so ESP32 can reach the PC:

   ```powershell
   netsh advfirewall firewall add rule name="ESP32 Gateway MQTT 1883" dir=in action=allow protocol=TCP localport=1883
   ```

5. Run the local setup check:

   ```powershell
   .\Check-MQTT-Setup.cmd
   ```

   The script prints the PC LAN IPv4 address, checks Mosquitto discovery, checks `127.0.0.1:1883`, runs the Motor Studio launcher smoke test, and runs the MQTT loopback check when a broker is available.

When Motor Studio starts Mosquitto with `tools/mosquitto/mosquitto.conf` or `tools/mosquitto/mosquitto.conf.example`, it uses `tools/mosquitto` as the working directory and creates `tools/mosquitto/data/` for persistence automatically. This keeps the local lab config writable even when `mosquitto.exe` is installed under `C:\Program Files`.

The first lab port is `1883`. If you change Broker port in Motor Studio, also update the Mosquitto `listener` line, the ESP32 MQTT port, and the Windows Firewall rule. Motor Studio checks explicit `listener`/`port` directives and reports a clear mismatch before launching Mosquitto.

Motor Studio writes Mosquitto stdout/stderr to `tools/mosquitto/mosquitto_runtime.log` when it launches the broker. Check this log if Mosquitto exits immediately, cannot parse `mosquitto.conf`, or does not open TCP port `1883`.

## ESP32 Configuration

Set the MQTT broker host to the Windows PC LAN IP before building. For lab bring-up, prefer the local helper so Wi-Fi credentials are written only under ignored `build/` output:

```powershell
.\Flash-ESP32-MQTT.cmd -Ssid "your_wifi_ssid" -BrokerHost 192.168.1.xxx -Port COM8 -BuildOnly
.\Flash-ESP32-MQTT.cmd -Ssid "your_wifi_ssid" -BrokerHost 192.168.1.xxx -Port COM8 -Monitor
```

When `-Password` is omitted, the helper prompts for the Wi-Fi password with hidden input. It writes `build/esp32-mqtt-local.defaults`, uses the dedicated ESP-IDF build directory `build/esp32-mqtt-idf`, and invokes ESP-IDF with `SDKCONFIG_DEFAULTS=sdkconfig.defaults;build/esp32-mqtt-local.defaults`. Do not commit the generated local defaults file or build output.

You can also use `ESP32 Gateway MQTT -> Default MQTT broker host` in `idf.py menuconfig`, or edit `sdkconfig.defaults` for non-secret defaults:

```text
CONFIG_GATEWAY_MQTT_BROKER_HOST="192.168.1.xxx"
CONFIG_GATEWAY_MQTT_BROKER_PORT=1883
CONFIG_GATEWAY_MQTT_DEVICE_ID="esp32_001"
```

If no Wi-Fi credentials have been written to NVS yet, set compile-time STA defaults so the ESP32 can join the same LAN as the Windows PC:

```text
CONFIG_GATEWAY_WIFI_STA_SSID="your_wifi_ssid"
CONFIG_GATEWAY_WIFI_STA_PASSWORD="your_wifi_password"
```

MQTT starts after the ESP32 STA interface obtains an IP address. SoftAP-only mode is not enough for the MQTT broker path; configure STA credentials through NVS or the compile-time defaults above.

Configuration length limits are checked at boot: Wi-Fi SSID up to 32 characters, Wi-Fi password up to 64 characters, MQTT broker host up to 64 characters, and MQTT device ID up to 32 characters.

Motor Studio also displays the detected PC LAN IPv4 in the Connection panel. Use that address for `CONFIG_GATEWAY_MQTT_BROKER_HOST`; keep the GUI broker host as `127.0.0.1` for the local PC client.

Manual build and flash:

```powershell
idf.py set-target esp32s3
idf.py build
idf.py flash monitor
```

## Motor Studio Test Flow

1. Double-click `MotorStudio.vbs`.
2. Use Broker host `127.0.0.1`, Broker port `1883`, Device ID `esp32_001`.
3. Click `Start Broker`, or start Mosquitto manually.
4. Click `Connect` with transport `MQTT`.
5. Power the ESP32 on the same LAN.
6. Confirm Motor Studio shows the device as `online`.
7. Confirm telemetry updates: `uptime_ms`, `rssi`, `channel`, `error_code`.
8. Change `Channel` and click `Set Channel`.
9. Optionally click `Reboot` to publish `gateway/{device_id}/cmd/reboot`; the first ESP32 build acknowledges this as a reserved command.
10. Confirm the log shows the command topic, the ack topic, and periodic telemetry.
11. Power off or disconnect ESP32 and confirm retained/LWT status eventually shows `offline`. If the broker does not deliver LWT promptly, Motor Studio's local watchdog will eventually show `Offline (timeout)`.

For an automated real-hardware MQTT acceptance check after the ESP32 has been flashed and powered on:

```powershell
.\Run-ESP32-MQTT-Acceptance.cmd
```

The root command creates/updates the Motor Studio `.venv` when needed, then runs the real-hardware MQTT check with the local broker defaults and `--wait-offline`. It appends the acceptance transcript to `build/mqtt-hardware-acceptance.log` and writes a structured result to `build/mqtt-hardware-acceptance.json`. Both files are local-only build output. The JSON includes run context such as host, port, device ID, channel, timeout, offline requirement, broker stop setting, UTC start/end timestamps, and duration. If a check step fails, the JSON file is still written with `passed=false`, an `error` message, and any partial evidence already observed before the failure. When the check only sees an old retained `offline` status before `online`, the JSON and log also include `diagnostics` that remind you to check ESP32 power/network state and to flash the ESP32 with the PC LAN IPv4 address rather than `127.0.0.1`.

Custom arguments are appended after the root command's defaults. For example, `.\Run-ESP32-MQTT-Acceptance.cmd --timeout 60` keeps the default host, port, device ID, offline check, log file, and JSON summary path, while overriding only the timeout.
For early bring-up without the final power-off/LWT step, append `--no-wait-offline`; this overrides the root command's default `--wait-offline` while keeping the default log and JSON paths.

You can also run the Python entry directly:

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_hardware_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --summary-json build\mqtt-hardware-acceptance.json
```

For the full offline/LWT check, run:

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_hardware_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --wait-offline --summary-json build\mqtt-hardware-acceptance.json
```

When the command prompts, power off or disconnect the ESP32. A retained `offline` status received before this final phase is ignored for the offline check, so a passing summary requires a fresh `offline` after the prompt. A passing summary includes `mqtt_connected=yes`, `online=yes`, `telemetry=yes`, `ack=yes`, `telemetry_after_command=yes`, and, with `--wait-offline`, `offline=yes`.

The automated check publishes a unique channel command `cmd_id` for each run. ACKs are accepted only when both the `cmd_id` and channel match the command from the current run, which avoids counting delayed ACKs from a previous command. The JSON summary records the expected command as `run.channel_cmd_id`, whether it was actually sent as `channel_command_published`, and the observed acknowledgement as `ack_cmd_id`.

## Hardware-Free MQTT GUI Check

After Mosquitto is installed and running, you can validate the Windows GUI and broker path without ESP32 hardware:

```powershell
.\.venv\Scripts\python tools\motor_studio\simulate_esp32_mqtt.py --host 127.0.0.1 --port 1883 --device-id esp32_001
```

The simulator publishes retained online/offline status, periodic telemetry, and ACKs for channel set and reboot commands. It is only a PC-side validation helper; the final hardware acceptance still requires the real ESP32-S3 firmware.

For an automated PC-side loopback check:

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_loopback_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001
```

This starts or connects to local Mosquitto, starts the simulator, connects a Motor Studio MQTT client, and verifies online status, telemetry, channel ACK, telemetry channel update after the ACK, and offline status.

## Packaging Motor Studio as an EXE

The repository includes the double-click Python launcher for development and lab use. To build a standalone Windows executable:

```powershell
.\Package-MotorStudio.cmd
```

The generated executable is under `dist/MotorStudio/MotorStudio.exe`. The package script creates `.venv` if needed and writes temporary files under ignored `build/` and `dist/` directories. Keep Mosquitto installed separately or place `mosquitto.exe` under `tools/mosquitto` next to the repository during lab bring-up.

The package script also copies `tools/mosquitto/mosquitto.conf.example` and the local Mosquitto README into `dist/MotorStudio/tools/mosquitto/`. When the packaged executable is launched from `dist/MotorStudio`, Motor Studio can therefore still find the first-lab broker configuration. The Mosquitto executable itself is not bundled; install Mosquitto or place a compatible `mosquitto.exe/cmd/bat` beside that copied config if you want the package directory to be self-contained for broker launch.
