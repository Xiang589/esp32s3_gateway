# esp32-motor-gateway

## Current Wi-Fi TCP and BLE diagnostic bring-up

This stage adds a first Wi-Fi TCP path from PC Motor Studio to the ESP32-S3 Gateway. The ESP32 remains a wireless gateway and protocol converter only. It does not run FOC, speed loops, position loops, PWM generation, or any other real-time motor control. STM32 remains the real-time motor controller.

Default ESP32 network settings:

- SoftAP SSID: `esp32s3-gateway`
- SoftAP password: `esp32gateway`
- SoftAP default IP: ESP-IDF default AP address, normally `192.168.4.1`
- TCP port: `3333`
- BLE device name: `esp32s3-gateway`

Build, flash, and monitor:

```powershell
idf.py set-target esp32s3
idf.py build
idf.py flash monitor
```

## MQTT Windows GUI bring-up

The recommended first-version control path is MQTT:

- ESP32-S3 Gateway connects to the Windows PC LAN IP on port `1883`.
- Motor Studio connects to the local broker at `127.0.0.1:1883`.
- Mosquitto is the recommended local broker for the first version.

Windows GUI startup:

```powershell
.\MotorStudio-Debug.cmd
```

Or double-click `MotorStudio.vbs` from the repository root. Motor Studio can check/start a local Mosquitto process when `mosquitto.exe` is on `PATH`, installed under `C:\Program Files\mosquitto`, or placed at `tools/mosquitto/mosquitto.exe`.

ESP32 MQTT defaults are in `sdkconfig.defaults`:

```text
CONFIG_GATEWAY_MQTT_BROKER_HOST="192.168.1.100"
CONFIG_GATEWAY_MQTT_BROKER_PORT=1883
CONFIG_GATEWAY_MQTT_DEVICE_ID="esp32_001"
```

For hardware bring-up, prefer the local flash helper so Wi-Fi credentials are written only under ignored `build/` output instead of tracked project files:

```powershell
.\Flash-ESP32-MQTT.cmd -Ssid "your_wifi_ssid" -BrokerHost 192.168.1.xxx -BuildOnly
.\Flash-ESP32-MQTT.cmd -Ssid "your_wifi_ssid" -BrokerHost 192.168.1.xxx -Port COM8 -Monitor
```

Full setup, firewall, topic, and test steps are in `docs/MQTT_GATEWAY_BRINGUP.md`. The current Chinese status and verification notes are in `README_MQTT_STATUS_CN.md`.

After the ESP32 is flashed and powered on, run the real-hardware MQTT acceptance check:

```powershell
.\Run-ESP32-MQTT-Acceptance.cmd
```

The default check waits for `online`, telemetry, channel ACK, telemetry channel update, then prompts you to power off or disconnect ESP32 so it can verify a fresh `offline` status after that prompt.
The channel command uses a unique `cmd_id`; ACK is accepted only when the returned `cmd_id` and channel match this run's command. The JSON summary records the command as `run.channel_cmd_id`, whether it was actually published as `channel_command_published`, and the observed ACK as `ack_cmd_id`.
The console output is also appended to `build\mqtt-hardware-acceptance.log`, and a structured summary is written to `build\mqtt-hardware-acceptance.json` for local acceptance records. The JSON includes the run context such as host, port, device ID, channel, timeout, UTC start/end timestamps, and duration. If a step times out or fails, the JSON summary is still written with `passed=false`, an `error` field, and any partial evidence already observed.
Extra command-line arguments are appended after the defaults, so options such as `--timeout 60` override the default timeout without dropping the default log and JSON summary paths.
Use `--no-wait-offline` when you want the root acceptance command to keep the default log/JSON paths but skip the final power-off/LWT step during early bring-up.

Before hardware bring-up, run:

```powershell
.\Check-MQTT-Setup.cmd
```

It prints the PC LAN IP to use for `CONFIG_GATEWAY_MQTT_BROKER_HOST`, checks Mosquitto and TCP 1883, runs a Motor Studio launcher smoke test, and runs the MQTT loopback check when a broker is available.
Motor Studio also shows the detected PC LAN IPv4 in the Connection panel so you can copy the same address into the ESP32 MQTT broker host setting.

Motor Studio TCP flow:

On Windows, double-click `MotorStudio.vbs` from the repository root. The launcher creates `.venv` on first run and installs `tools/motor_studio/requirements.txt` automatically. If startup fails or you want to see diagnostics, double-click `MotorStudio-Debug.cmd`.

Development fallback:

```powershell
python tools/motor_studio/launch.py --console
```

Select `TCP`, use host `192.168.4.1`, port `3333`, then click Connect. Motor Studio sends `PING`, expects `PONG`, then polls `GET_STATUS` at the configured low-rate interval. If STM32 has not reported a valid UART frame, motion commands are rejected with `NACK` reason `STM32_OFFLINE` by the ESP32 TCP server, or blocked by the UI after offline status is latched. This is intentional and avoids pretending that a motor command succeeded.

BLE diagnostic verification:

- Use nRF Connect, LightBlue, or another BLE tool.
- Scan for `esp32s3-gateway`.
- Connect to the device.
- Read the Gateway Status characteristic for short JSON text with `wifi`, `client`, `stm32`, `fault`, and `up` fields.
- Enable notify on the Heartbeat characteristic to receive a 1 Hz counter.
- Optionally write `PING` or `GET_STATUS` to the Command characteristic. Motion commands are not accepted over BLE.

Generated build artifacts such as `build/`, `dist/`, `.venv/`, `sdkconfig`, `sdkconfig.old`, and flashing outputs are local-only and should not be committed.

## PC Motor Studio Prototype

The first-phase desktop control prototype lives in `tools/motor_studio`. It provides a PySide6 UI, MockTransport demo mode, and the Python version of the ESP32 Gateway framed protocol for future PC -> ESP32 -> STM32 integration.

Recommended Windows startup is the root `MotorStudio.vbs` double-click launcher. Use `MotorStudio-Debug.cmd` when you need a visible console and launcher logs.

To build a standalone Windows executable, run:

```powershell
.\Package-MotorStudio.cmd
```

The generated executable is `dist\MotorStudio\MotorStudio.exe`.
The package step also copies the Mosquitto example config into `dist\MotorStudio\tools\mosquitto\` so the packaged GUI can use the same first-lab broker configuration when launched from the package directory.

这是一个独立的 ESP32-S3 ESP-IDF 网关工程骨架，用于后续实现：

```text
PC 上位机
  -> Wi-Fi / BLE
ESP32 Gateway
  -> UART framed protocol
STM32 Motor Controller
  -> PWM / Driver / Encoder Feedback
BLDC Motor
```

ESP32 只负责无线连接、协议转换、状态缓存、心跳、超时和错误上报。实时电机控制仍由 STM32 完成；ESP32 不直接生成 PWM，不运行 FOC、速度环、位置环或任何实时闭环控制。

## 职责边界

ESP32 Gateway 负责：

- Wi-Fi 连接，以及后续 BLE 连接。
- 接收上位机命令。
- 编码 UART 帧并发送给 STM32。
- 接收 STM32 状态帧。
- 缓存最近一次电机状态。
- 处理心跳、通信超时和错误上报框架。

STM32 Motor Controller 负责：

- 电机实时控制。
- AS5600 或编码器反馈。
- PWM 输出。
- 启停、急停、故障锁存。
- FOC、速度环、位置环等实时任务。

ESP32 明确不做：

- 直接生成电机 PWM。
- 运行电机闭环。
- 用无线链路控制实时环周期。
- 裸发 C struct 给 STM32。
- 混用 debug log UART 和 STM32 控制 UART。

## 目录结构

```text
.
├─ CMakeLists.txt
├─ sdkconfig.defaults
├─ README.md
├─ README_MQTT_STATUS_CN.md
├─ MotorStudio.vbs
├─ MotorStudio-Debug.cmd
├─ Check-MQTT-Setup.cmd
├─ Flash-ESP32-MQTT.cmd
├─ Run-ESP32-MQTT-Acceptance.cmd
├─ Package-MotorStudio.cmd
├─ main/
│  ├─ CMakeLists.txt
│  └─ app_main.c
├─ components/
│  ├─ app_storage/
│  ├─ ble_manager/
│  ├─ board_config/
│  ├─ gateway_core/
│  ├─ motor_protocol/
│  ├─ mqtt_manager/
│  ├─ status_cache/
│  ├─ stm32_uart/
│  └─ wifi_manager/
├─ tools/
│  ├─ esp32_mqtt_flash.ps1
│  ├─ mosquitto/
│  └─ motor_studio/
└─ docs/
   ├─ ESP32_GATEWAY_ARCHITECTURE.md
   ├─ MQTT_GATEWAY_BRINGUP.md
   └─ UART_PROTOCOL_DRAFT.md
```

## 默认 target

默认目标芯片为 ESP32-S3。首次构建前建议运行：

```powershell
idf.py set-target esp32s3
idf.py build
idf.py flash monitor
```

## 当前已完成

- ESP-IDF 工程骨架。
- `app_main` 初始化和启动顺序。
- `board_config` 中央配置和未确认 GPIO 的 TODO 占位。
- `gateway_core` 状态机、队列、event group 和软件定时器框架。
- `stm32_uart` UART driver、RX/TX task、UART event 处理和 keepalive 发送接口。
- `motor_protocol` 字节级帧编码、解码、CRC16 和基本命令类型。
- `wifi_manager` STA-first Wi-Fi 初始化框架和凭据读取。
- `ble_manager` 可编译 stub，默认不启用。
- `app_storage` NVS 配置接口。
- `status_cache` 使用 mutex 保护的 STM32 状态缓存。
- `components/mqtt_manager/` 第一版 MQTT client：online/offline status、LWT、telemetry、channel set、reboot ack。
- `tools/motor_studio/` Windows Motor Studio MQTT GUI：Broker 控制、MQTT 状态、设备状态、遥测、topic/payload 日志、channel/reboot 命令和配置保存。
- 根目录双击启动入口 `MotorStudio.vbs` 和诊断入口 `MotorStudio-Debug.cmd`。
- `tools/mosquitto/` 预留本地 Broker 集成位置；本地 Broker 预检入口 `Check-MQTT-Setup.cmd` 包含 Mosquitto 查找、TCP 1883、防火墙、launcher smoke 和 MQTT loopback。
- ESP32 MQTT 本地构建/烧录 helper `Flash-ESP32-MQTT.cmd`。
- 真实硬件验收入口 `Run-ESP32-MQTT-Acceptance.cmd`，会记录 `build\mqtt-hardware-acceptance.log` 和 JSON 摘要。
- EXE 打包入口 `Package-MotorStudio.cmd`，生成 `dist\MotorStudio\MotorStudio.exe`。

## 当前未完成的 MQTT 验收

- 真实 ESP32 硬件还没有使用现场 Wi-Fi 凭据完成烧录、上电和 MQTT 联机验收。
- 仍需验证 ESP32 上电后连接同一局域网、连接电脑局域网 IP 上的 Mosquitto Broker，并在 GUI 中显示 `online`。
- 仍需验证真实 ESP32 周期 telemetry：`uptime_ms`、`rssi`、`channel`、`error_code`。
- 仍需验证 GUI 下发 channel set 后，真实 ESP32 更新 mock channel 并返回匹配 `cmd_id` 的 ACK。
- 仍需验证 ESP32 断电或断网后，GUI 通过 retained LWT offline 或本地 watchdog 显示离线。

旧的 TCP/BLE/STM32 控制链路仍保留为诊断和后续阶段内容，不作为本轮 MQTT GUI/Broker/ESP32 Client 闭环的完成条件。

## 后续阶段计划

1. 用真实 Wi-Fi 凭据运行 `Flash-ESP32-MQTT.cmd -Port COM8 -Monitor` 完成烧录和串口观察。
2. 双击 `MotorStudio.vbs`，启动或连接本机 Mosquitto，并保持 GUI Broker host 为 `127.0.0.1`。
3. 运行 `Run-ESP32-MQTT-Acceptance.cmd` 完成 online、telemetry、channel ACK、offline 的真实硬件验收。
4. 验收通过后，把 `build\mqtt-hardware-acceptance.log` 和 JSON 摘要作为本地记录查看，不提交到仓库。
5. 后续再进入 STM32 实机联调、真实电机控制和 BLE GATT 扩展。
