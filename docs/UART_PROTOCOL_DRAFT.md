# UART Protocol Draft

## 帧格式

```text
+------+-------+---------+------+----------+--------+---------+----------+
| SOF0 | SOF1  | version | type | sequence | length | payload | CRC16    |
+------+-------+---------+------+----------+--------+---------+----------+
| 0xA5 | 0x5A  | 1 byte  | 1 B  | 1 B      | 1 B    | 0-64 B  | low,high |
+------+-------+---------+------+----------+--------+---------+----------+
```

CRC16 覆盖 `version/type/sequence/length/payload`，不覆盖 `SOF0/SOF1`。发送顺序为低字节在前，高字节在后。

## 字段含义

- `SOF0/SOF1`：帧起始标记，用于从错误字节流中重新同步。
- `version`：协议版本，当前为 `0x01`。
- `type`：命令或状态类型。
- `sequence`：命令序号，用于 ACK/NACK 对应。
- `length`：payload 字节数，当前最大 `64`。
- `payload`：命令参数或状态数据。
- `CRC16`：CRC-16/CCITT-FALSE，初值 `0xFFFF`，多项式 `0x1021`。

## 命令类型

当前 ESP32 侧定义的基础类型：

- `PING`
- `PONG`
- `START`
- `STOP`
- `ESTOP`
- `CLEAR_FAULT`
- `SET_MODE`
- `SET_DUTY`
- `SET_TARGET_RPM`
- `SET_TARGET_POSITION`
- `GET_STATUS`
- `STATUS_REPORT`
- `ACK`
- `NACK`

第一阶段只实现协议骨架，不定义完整 payload schema。后续应为每个命令明确字节序、单位、范围和错误码。

## ACK/NACK

STM32 收到可执行命令后，应返回 `ACK`，并带回相同 `sequence`。如果命令无法执行，应返回 `NACK`，并在 payload 中携带错误码。典型错误包括：

- 命令类型不支持。
- payload 长度错误。
- 当前状态不允许执行。
- 电机控制板处于故障锁存状态。
- CRC 或协议错误。

## sequence

`sequence` 由发送端递增。ESP32 向 STM32 发送命令时记录 sequence，STM32 使用相同 sequence 返回 ACK/NACK 或相关响应。这样可以区分重试、延迟响应和新命令。

## CRC16

CRC16 使用 CRC-16/CCITT-FALSE：

- 初值：`0xFFFF`
- 多项式：`0x1021`
- 输入：`version/type/sequence/length/payload`
- 输出：低字节先发送

decoder 在 CRC 不匹配时丢弃当前帧，并继续从后续字节中寻找下一组 SOF。

## keepalive

ESP32 后续通过 `PING` 周期性检测 STM32 链路。STM32 返回 `PONG`。ESP32 根据 `last_rx_tick` 判断 STM32 是否存活；超过阈值时设置 `COMM_TIMEOUT`，必要时进入 `FAULT`。

## status report

STM32 可以按两种方式发送 `STATUS_REPORT`：

- ESP32 发送 `GET_STATUS` 后，STM32 返回一次状态。
- STM32 按固定周期主动上报。

状态内容后续建议包含：

- link/alive 标志。
- motor mode。
- motor state。
- fault flags。
- target/current RPM。
- target/current position。
- bus voltage。
- temperature。

## 为什么不裸发 C struct

ESP32 和 STM32 的编译器、对齐规则、端序、结构体 padding 和 ABI 都可能不同。直接发送 C struct 会导致协议不稳定，也不利于版本升级。字节级帧协议可以明确每个字段的长度、顺序、单位和 CRC 覆盖范围，更容易在两端独立实现和测试。

## STM32 侧 decoder 建议

STM32 侧 decoder 可以按状态机实现：

1. 等待 `SOF0 = 0xA5`。
2. 等待 `SOF1 = 0x5A`。
3. 读取 version、type、sequence、length。
4. 如果 length 超过最大值，丢弃并重新找 SOF。
5. 读取 payload。
6. 读取 CRC16 low/high。
7. 校验 CRC。
8. 成功后分发命令；失败则丢弃当前帧。

decoder 应逐字节处理 UART 输入，这样可以从错帧、丢字节或噪声中重新同步。
