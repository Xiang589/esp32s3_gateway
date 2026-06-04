# Motor Studio Desktop Prototype

## Current TCP bring-up

Motor Studio now supports the ESP32 SoftAP TCP path:

1. Flash and boot the ESP32-S3 Gateway firmware.
2. Connect the PC Wi-Fi adapter to `esp32s3-gateway` using password `esp32gateway`.
3. Start Motor Studio:

   ```powershell
   python tools/motor_studio/run.py
   ```

4. Select `TCP`, host `192.168.4.1`, port `3333`, then click Connect.
5. The app sends `PING`, displays `Gateway Alive` on `PONG`, and polls `GET_STATUS`.

The TCP and Serial reader threads do not update Qt widgets directly. Transport callbacks are bridged through Qt signals so UI updates run on the main Qt thread.

Fault behavior:

- Allowed while fault or offline status is latched: `PING`, `GET_STATUS`, `STOP`, `ESTOP`, `CLEAR_FAULT`.
- Blocked while fault or offline status is latched: `START`, `SET_MODE`, `SET_DUTY`, `SET_TARGET_RPM`, `SET_TARGET_POSITION`, `SET_FOC_VOLTAGE`.
- `MockTransport` follows the same rule and returns `NACK` reason `FAULT_LATCHED` for blocked motion commands.

Current status:

- Done: TCP connect, PING/PONG, status polling, ACK/NACK logging, robust status decode, TCP/Serial disconnect handling, thread-safe Qt signal bridge.
- Still future work: forwarding real STM32 ACK/NACK back to PC, full STM32 motor telemetry, parameter persistence, WebSocket transport, and CSV export.

Motor Studio 是本仓库的第一阶段 PC 上位机原型，用于后续控制链路：

```text
PC Motor Studio -> ESP32-S3 Gateway -> UART framed protocol -> STM32 Motor Controller
```

它参考 SimpleFOC Studio 的产品思路：设备连接、实时调参、实时曲线、状态监控、命令面板、日志终端和参数导出。但它不复制 SimpleFOC Studio 的源码、图片、UI 资源或 Commander 协议实现。

## 与 SimpleFOC Studio 的区别

- 不使用 Commander 文本协议。
- 不直接连接 SimpleFOC 固件。
- 面向本项目的 PC -> ESP32 Gateway -> STM32 Motor Controller 架构。
- 通信协议使用本仓库定义的 UART framed protocol：`0xA5 0x5A + version/type/sequence/length/payload/crc16`。
- ESP32 只作为无线网关和协议转换器，不做实时电机闭环。
- STM32 才是实时电机控制器。

## 安装和运行

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r tools/motor_studio/requirements.txt
python tools/motor_studio/run.py
```

开发环境中也可以直接使用已安装依赖的 Python 运行：

```powershell
python tools/motor_studio/run.py
```

## 当前已完成

- PySide6 GUI 原型。
- MockTransport，无需硬件即可演示连接、状态、ACK/NACK 和曲线。
- Python 协议 encode/decode、CRC16、错帧恢复、sequence 和 ACK/NACK 匹配。
- 实时曲线：target/current RPM、target/current position、duty/Uq 占位、fault/link state。
- 基础控制面板：START、STOP、ESTOP、CLEAR FAULT、GET STATUS、PING、模式和目标值输入。
- TCP transport 最小骨架，预留连接 ESP32。
- Serial transport 最小骨架，预留串口调试。

## 当前未完成

- ESP32 TCP/WebSocket 实机联调。
- STM32 实机控制闭环。
- 参数写入 STM32 Flash。
- 完整 PID 调参落地。
- WebSocket transport。
- CSV log 完整导出。

## 后续阶段计划

1. 在 ESP32 Gateway 中实现 TCP 或 WebSocket 控制服务。
2. 与 ESP32 Gateway 联调 ACK/NACK、PING/PONG 和 STATUS_REPORT。
3. 明确 STM32 payload schema，包括 PID 参数、单位、范围和错误码。
4. 增加配置 profile 保存、加载和导出。
5. 增加 CSV telemetry logging。
6. 在实机联调后收紧高风险控制值范围和安全互锁策略。

## 安全说明

- ESTOP 按钮在界面中使用醒目的红色。
- 未连接时控制按钮禁用。
- ESTOP 后需要 CLEAR FAULT 才能继续 START。
- 目标值输入默认限幅：duty `0..10000`，RPM `-3000..3000`，position `-360000..360000`。
- Apply 操作有 20 Hz 节流。
- 状态查询默认 10 Hz，避免刷爆 ESP32/STM32。
- Serial direct 仅作为调试预留，正式链路优先 PC -> ESP32 -> STM32。
