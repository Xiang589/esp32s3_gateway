# Local Mosquitto Broker

This directory is reserved for a Windows Mosquitto integration.

First version options:

- Install Mosquitto from the official download page, `https://mosquitto.org/download/`, and make sure `mosquitto.exe` is on `PATH`.
- A normal Windows install under `C:\Program Files\mosquitto\mosquitto.exe` is also detected by Motor Studio.
- Or copy a portable Mosquitto build into `tools/mosquitto` so `tools/mosquitto/mosquitto.exe` exists.
- A local `tools/mosquitto/mosquitto.cmd` or `tools/mosquitto/mosquitto.bat` wrapper is also accepted.
- Motor Studio uses `mosquitto.conf` when it exists; otherwise it falls back to `mosquitto.conf.example` so the first lab launch listens on `0.0.0.0:1883`.
- Copy `mosquitto.conf.example` to `mosquitto.conf` when you want to customize the local configuration.

The first lab configuration listens on `0.0.0.0:1883` and allows anonymous clients. Username/password and TLS are documented placeholders for later hardening.

If you change the Broker port in Motor Studio, update the Mosquitto `listener` line, the ESP32 MQTT port, and the Windows Firewall rule to the same value. Motor Studio checks explicit `listener`/`port` directives and reports a port mismatch before launching Mosquitto.

When Motor Studio launches Mosquitto with `tools/mosquitto/mosquitto.conf`, it uses this directory as the working directory and creates `tools/mosquitto/data/` for persistence automatically.

Mosquitto stdout/stderr from a Motor Studio launch is written to `tools/mosquitto/mosquitto_runtime.log`. Check this file when the GUI reports that Mosquitto exited, failed to parse a config file, or did not open port `1883`.
