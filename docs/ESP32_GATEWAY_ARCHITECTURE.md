# ESP32 Gateway Architecture

## Current Wi-Fi TCP server

The first Wi-Fi implementation uses SoftAP mode for lab bring-up without a router:

- SSID: `esp32s3-gateway`
- Password: `esp32gateway`
- Expected AP IP: `192.168.4.1`
- TCP port: `3333`

The `tcp_server` component accepts one PC client at a time and feeds the byte stream into the existing `motor_protocol` decoder. The server responds to `PING` with `PONG` and to `GET_STATUS` with a gateway status payload. `ESTOP` and `STOP` are accepted by the gateway even when STM32 is offline. Motion commands are never reported as successful when STM32 is offline; they receive `NACK` reason `STM32_OFFLINE`.

When STM32 has reported a valid UART frame, motion commands can be queued to `stm32_uart_send_frame()`. The current TCP ACK means "queued by the gateway"; full pass-through of STM32 ACK/NACK back to the PC is still future work and is logged as such.

The gateway status report combines wireless and UART state:

- Wi-Fi ready
- PC client connected
- STM32 UART link alive
- motor mode and state from the status cache
- fault flags, including the STM32 offline placeholder
- target/current RPM and position placeholders
- angle, voltage, and temperature placeholders
- protocol error count
- last UART RX/TX ticks

## Current BLE diagnostic service

BLE is diagnostic-only. It is not a real-time control path.

The `ble_manager` component starts a minimal NimBLE GATT peripheral named `esp32s3-gateway` with:

- Gateway Status characteristic: read short JSON text for `wifi`, `client`, `stm32`, `fault`, and uptime.
- Heartbeat characteristic: read and notify a 1 Hz `hb=<count>` text value.
- Command characteristic: write accepts only `PING` and `GET_STATUS` as diagnostic text commands. Motion commands are rejected.

The BLE connected bit is tracked in `gateway_core`. BLE must not be used to send `START` or target-setting motor commands in this stage.

## 系统架构

```text
PC 上位机
  -> Wi-Fi / BLE
ESP32 Gateway
  -> UART framed protocol
STM32 Motor Controller
  -> PWM / Driver / Encoder Feedback
BLDC Motor
```

ESP32-S3 作为无线网关和协议转换器。PC 上位机通过 Wi-Fi 连接 ESP32，后续可以增加 BLE。ESP32 将上位机命令转换成稳定的 UART 字节帧，发送给 STM32 电机控制板。STM32 负责电机实时控制、驱动输出和反馈闭环。

## 任务划分

ESP32 侧任务：

- 维护 Wi-Fi 连接。
- 预留 BLE 连接。
- 接收上位机命令。
- 编码和发送 UART 协议帧。
- 接收和解码 STM32 状态帧。
- 缓存 STM32 最近状态。
- 处理心跳、超时、故障事件和日志。

STM32 侧任务：

- PWM 输出。
- 电机驱动和保护。
- AS5600 或编码器反馈采样。
- FOC、速度环、位置环等实时控制。
- 急停、故障锁存和恢复。

ESP32 不参与实时电机控制闭环，也不把无线链路作为实时环周期的一部分。

## RTOS 对象

`gateway_core` 建立以下对象：

- `command queue`：Wi-Fi 或 BLE 收到的上位机命令进入这里。
- `uart tx queue`：准备发送给 STM32 的 `MotorProtocol_Frame_t` 进入这里。
- `event group`：
  - `GATEWAY_EVENT_WIFI_CONNECTED`
  - `GATEWAY_EVENT_BLE_CONNECTED`
  - `GATEWAY_EVENT_STM32_ALIVE`
  - `GATEWAY_EVENT_COMM_TIMEOUT`
  - `GATEWAY_EVENT_FAULT`
- `keepalive timer`：后续周期性触发 STM32 keepalive。
- `status query timer`：后续周期性触发状态查询。

第一阶段只实现对象创建、状态切换接口和日志。完整业务闭环会在后续阶段接入。

## 状态机

`gateway_core` 的状态包括：

- `GATEWAY_STATE_INIT`：模块初始化中。
- `GATEWAY_STATE_IDLE`：基础模块启动完成，等待连接或配置。
- `GATEWAY_STATE_WIFI_READY`：Wi-Fi 已获得 IP，可接入上位机控制服务。
- `GATEWAY_STATE_STM32_LINK_READY`：已收到 STM32 有效响应或状态帧。
- `GATEWAY_STATE_RUNNING`：后续命令闭环进入正常运行。
- `GATEWAY_STATE_FAULT`：初始化、通信或协议处理出现故障。

初始化失败时，`app_main` 打印失败步骤和错误码，并调用 `gateway_core_enter_fault()` 进入故障状态。

## Wi-Fi 优先，BLE 后置

第一阶段优先 Wi-Fi，原因是：

- 上位机通常更容易通过 Wi-Fi 建立稳定控制链路。
- Wi-Fi 更适合后续 WebSocket 或 TCP 控制服务。
- BLE GATT 的命令模型和 MTU 限制更适合手机遥控或简单参数面板。
- 先固定 Wi-Fi + UART 的协议边界，可以避免同时调试无线协议、UART 协议和电机控制。

BLE 组件当前是可编译 stub，默认不启用。

## 故障和超时策略

当前阶段预留策略：

- UART RX task 收到 `PONG` 或 `STATUS_REPORT` 后更新 `STM32_ALIVE` 和状态缓存。
- UART CRC 错误、超长 payload、FIFO overflow、buffer full、parity error、frame error 都会记录日志。
- `COMM_TIMEOUT` 事件位预留给后续 keepalive 超时检测。
- `FAULT` 事件位由初始化失败或后续严重错误设置。

后续可以在 keepalive timer 中发送 `PING`，在状态查询 timer 中发送 `GET_STATUS`，并基于 `last_rx_tick` 判断 STM32 是否超时。

## 接入 STM32 电机控制工程

后续 STM32 侧需要实现同样的 UART 帧 decoder：

1. 从 UART 字节流中寻找 `0xA5 0x5A`。
2. 解析 version、type、sequence、length、payload 和 CRC16。
3. 校验 CRC16 后再分发命令。
4. 使用 sequence 返回 ACK/NACK。
5. 对 `START`、`STOP`、`ESTOP`、`SET_TARGET_RPM` 等命令调用 STM32 本地电机控制接口。
6. 周期性或按请求发送 `STATUS_REPORT`。

STM32 侧不应依赖 ESP32 的 C struct 内存布局；两端只共享字节级协议定义。
