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

Motor Studio TCP flow:

```powershell
python tools/motor_studio/run.py
```

Select `TCP`, use host `192.168.4.1`, port `3333`, then click Connect. Motor Studio sends `PING`, expects `PONG`, then polls `GET_STATUS` at the configured low-rate interval. If STM32 has not reported a valid UART frame, motion commands are rejected with `NACK` reason `STM32_OFFLINE` by the ESP32 TCP server, or blocked by the UI after offline status is latched. This is intentional and avoids pretending that a motor command succeeded.

BLE diagnostic verification:

- Use nRF Connect, LightBlue, or another BLE tool.
- Scan for `esp32s3-gateway`.
- Connect to the device.
- Read the Gateway Status characteristic for short JSON text with `wifi`, `client`, `stm32`, `fault`, and `up` fields.
- Enable notify on the Heartbeat characteristic to receive a 1 Hz counter.
- Optionally write `PING` or `GET_STATUS` to the Command characteristic. Motion commands are not accepted over BLE.

Generated build artifacts such as `build/`, `sdkconfig`, `sdkconfig.old`, and flashing outputs are local-only and should not be committed.

## PC Motor Studio Prototype

The first-phase desktop control prototype lives in `tools/motor_studio`. It provides a PySide6 UI, MockTransport demo mode, and the Python version of the ESP32 Gateway framed protocol for future PC -> ESP32 -> STM32 integration.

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
├─ main/
│  ├─ CMakeLists.txt
│  └─ app_main.c
├─ components/
│  ├─ app_storage/
│  ├─ ble_manager/
│  ├─ board_config/
│  ├─ gateway_core/
│  ├─ motor_protocol/
│  ├─ status_cache/
│  ├─ stm32_uart/
│  └─ wifi_manager/
└─ docs/
   ├─ ESP32_GATEWAY_ARCHITECTURE.md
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

## 当前未完成

- 上位机完整控制协议。
- TCP、WebSocket 或 HTTP 控制服务。
- BLE GATT 服务。
- STM32 实机联调。
- STM32 侧 decoder。
- 电机控制算法、PID/FOC 调参和实时闭环。
- Web 前端界面。

## 后续阶段计划

1. 确认 ESP32-S3 开发板型号和 STM32 UART 引脚，更新 `board_config`。
2. 优先实现 Wi-Fi 控制服务，建议在 WebSocket 或 TCP 中二选一。
3. 完善命令路由：Wi-Fi/BLE 命令进入 `gateway_core` command queue，再转换为 `motor_protocol` 帧。
4. 与 STM32 侧 decoder 联调 ACK/NACK、keepalive 和 status report。
5. 增加通信超时、故障上报和恢复策略。
6. 需要手机遥控或简单参数面板时，再实现 BLE GATT 服务。
