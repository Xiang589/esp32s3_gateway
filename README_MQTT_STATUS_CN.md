# ESP32 Gateway MQTT 当前状态说明

更新日期：2026-06-05

这份文档记录当前仓库里的代码、脚本、验证结果和仍未完成的实机验收项。当前状态是：PC 端 GUI、双击启动器、打包脚本、真实本机 Mosquitto Broker、MQTT 模拟链路测试和 ESP32-S3 固件构建已经具备；真实 ESP32 硬件闭环还没有在本机完成验收。

## 当前实现状态

本仓库已经加入第一版 MQTT 通信骨架，目标是让 Windows 上位机和 ESP32-S3 都作为 MQTT Client，通过本机或局域网内的 Mosquitto Broker 通信。

当前实现没有把上位机业务逻辑改成设备直连模式。上位机 MQTT 模式下通过 Broker 收发 topic：

- `gateway/{device_id}/status`
- `gateway/{device_id}/telemetry`
- `gateway/{device_id}/event`
- `gateway/{device_id}/cmd/channel/set`
- `gateway/{device_id}/cmd/reboot`
- `gateway/{device_id}/cmd/ack`

## Windows 上位机

上位机仍使用现有 PySide6 Motor Studio，并已补充双击启动入口：

- `MotorStudio.vbs`：普通双击入口，尽量隐藏命令行窗口。
- `MotorStudio-Debug.cmd`：诊断入口，保留控制台，方便查看依赖安装或启动错误。
- `tools/motor_studio/launch.py`：负责创建 `.venv`、安装依赖、启动 GUI；隐藏模式下如果 GUI 进程启动后立即异常退出，会写入日志并提示查看 `tools/motor_studio/motor_studio_launcher.log`。

GUI 当前包含：

- Broker 启动/停止按钮。
- Broker 运行状态显示。
- MQTT 连接状态显示。
- ESP32 在线/离线状态显示。
- Broker host、Broker port、device_id 配置项。
- PC LAN IPv4 显示，用于配置 ESP32 侧 `CONFIG_GATEWAY_MQTT_BROKER_HOST`。
- 遥测显示：`uptime_ms`、`rssi`、`channel`、`error_code`。
- 日志窗口，显示 MQTT 收发 topic/payload。
- Channel set 命令按钮。
- Reboot 命令按钮。
- Channel set 和 Reboot 命令都会生成带递增序号的唯一 `cmd_id`。GUI 会记录当前待确认命令；如果收到旧命令、不匹配 `cmd_id` 的 ACK，或无待确认命令的 ACK，只写入忽略日志，不把它当成本次命令的有效 ACK，也不让这类 ACK 单独刷新设备在线状态，避免旧 ACK 干扰当前操作。
- 退出时是否关闭由上位机启动的 Broker 的选项。
- Broker 端口状态定时刷新。
- 点击 MQTT `Connect` 时会先检查当前 Broker host/port；如果不可达，会尝试启动本机 Mosquitto，然后再连接 MQTT。
- MQTT 设备消息超时检测。若一段时间内没有收到 status、telemetry 或 ack，上位机会把设备显示为 `Offline (timeout)`。

配置会保存到用户 APPDATA 下，下次启动自动加载。
如果保存过的配置文件被手动改坏，或旧版本留下了类型、范围、枚举值不正确的字段，上位机会对这些字段回退到默认值，避免因为损坏配置导致双击启动失败。
如果真实设备发来的 telemetry JSON 字段类型不正确，例如 `uptime_ms` 不是数字，上位机不会让 MQTT 回调线程崩掉，而是把畸形 telemetry payload 的解析错误写入日志窗口，方便继续观察后续 status、ACK 和 offline 事件。
GUI 也会忽略 status 和 telemetry 中 `payload device_id` 与当前配置 `device_id` 不一致的消息，并把原因写入日志窗口，避免错误设备 ID 的 retained 消息误更新界面在线状态或遥测。

## Mosquitto Broker

已预留本地 Broker 集成目录：

- `tools/mosquitto/README.md`
- `tools/mosquitto/mosquitto.conf.example`

第一版推荐安装 Windows 版 Mosquitto，并确保以下任一条件成立：

- `mosquitto.exe` 在系统 `PATH` 中。
- `mosquitto.exe` 位于常规安装目录 `C:\Program Files\mosquitto\mosquitto.exe`。
- `mosquitto.exe` 放在 `tools/mosquitto/mosquitto.exe`。
- `mosquitto.exe` 放在 `third_party/mosquitto/mosquitto.exe`。
- 或者使用 `tools/mosquitto/mosquitto.cmd` / `mosquitto.bat` 包装脚本。

本机当前已经从官方 Mosquitto 下载页获取 Windows x64 安装包，并把 Mosquitto 安装到已忽略的本地目录 `third_party\mosquitto`。这个目录只用于本机验收，不应提交。

示例配置监听 `0.0.0.0:1883`，允许 ESP32 从局域网访问。第一版不启用用户名密码，但配置文件里已预留 authentication、TLS、username、password 的说明位置。

上位机启动 Mosquitto 时，会优先使用 `tools/mosquitto/mosquitto.conf`；如果这个文件不存在，则使用 `tools/mosquitto/mosquitto.conf.example` 作为第一版实验配置。需要自定义配置时，可以把 example 复制成 `mosquitto.conf` 后再修改。

第一版推荐端口是 `1883`。如果在 Motor Studio 里修改 Broker port，需要同时修改 Mosquitto 配置里的 `listener`、ESP32 MQTT 端口和 Windows 防火墙规则。上位机会检查配置文件中明确写出的 `listener` / `port` 指令；如果配置监听端口和 GUI 选择端口不一致，会在启动 Mosquitto 前直接提示。

当上位机使用 `tools/mosquitto/mosquitto.conf` 或 `tools/mosquitto/mosquitto.conf.example` 启动 Mosquitto 时，会把 `tools/mosquitto` 作为工作目录，并自动创建 `tools/mosquitto/data/` 用于持久化。这样即使 `mosquitto.exe` 安装在 `C:\Program Files`，本地实验配置也不会写入系统安装目录。

上位机启动 Mosquitto 时，会把 Mosquitto 的 stdout/stderr 写入 `tools/mosquitto/mosquitto_runtime.log`。如果 GUI 提示 Mosquitto 退出、配置解析失败或没有打开 `1883` 端口，优先查看这个日志。

Windows 防火墙需要允许 ESP32 访问 TCP 1883：

```powershell
netsh advfirewall firewall add rule name="ESP32 Gateway MQTT 1883" dir=in action=allow protocol=TCP localport=1883
```

## ESP32-S3 固件

ESP32 侧新增 `components/mqtt_manager`：

- 连接 MQTT Broker。
- 连接成功后发布 retained online status。
- 配置 Last Will Testament，异常断线时发布 retained offline status。
- 周期发布 telemetry，QoS 0。
- 订阅 channel set 和 reboot 命令，QoS 1。
- 收到 channel set 后先用 mock channel 状态模拟执行，然后发布 ack，QoS 1。
- 如果 channel set payload 是可解析 JSON 且带有 `cmd_id`，但 channel 参数无效，失败 ack 也会带回原 `cmd_id`，方便上位机和验收脚本定位是哪条命令失败。
- status 使用 retain。

上位机同时依赖两条路径判断离线：

1. ESP32 的 MQTT Last Will Testament 发布 retained offline status。
2. 上位机本地 watchdog 在超时未收到任何设备消息时显示 `Offline (timeout)`。

MQTT 配置默认项在 `sdkconfig.defaults`：

```text
CONFIG_GATEWAY_MQTT_BROKER_HOST="192.168.1.100"
CONFIG_GATEWAY_MQTT_BROKER_PORT=1883
CONFIG_GATEWAY_MQTT_DEVICE_ID="esp32_001"
```

ESP32 如果还没有通过 NVS 写入 Wi-Fi 凭据，可以直接设置编译期 STA 默认值：

```text
CONFIG_GATEWAY_WIFI_STA_SSID="你的WiFi名称"
CONFIG_GATEWAY_WIFI_STA_PASSWORD="你的WiFi密码"
```

ESP32 侧 MQTT 会在 STA 网口拿到 IP 地址后启动。仅 SoftAP 模式不能完成 MQTT Broker 链路验收，需要通过 NVS 或上面的编译期默认值配置 STA Wi-Fi。

固件启动时会检查配置长度：Wi-Fi SSID 最多 32 字符，Wi-Fi 密码最多 64 字符，MQTT broker host 最多 64 字符，MQTT device_id 最多 32 字符。

实际使用时，需要把 `CONFIG_GATEWAY_MQTT_BROKER_HOST` 改成 Windows 电脑在局域网里的 IP，例如 `192.168.1.xxx`。这个地址可以在 `Check-MQTT-Setup.cmd` 输出或 Motor Studio 的 Connection 面板里看到。上位机仍连接 `127.0.0.1:1883`。

## 已验证结果

本次已经完成以下本地验证，命令均在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -m compileall tools\motor_studio
.\.venv\Scripts\python.exe -m pytest tools\motor_studio\tests -q
cmd.exe /c Package-MotorStudio.cmd --no-pause
cmd.exe /c Check-MQTT-Setup.cmd --no-pause
cmd.exe /c Flash-ESP32-MQTT.cmd -Ssid dummy_ssid -Password dummy_password -BrokerHost 192.168.1.45 -BuildOnly
git diff --check
rg -n "<{7}|={7}|>{7}" .
```

结果：

- Python 编译检查通过。
- Motor Studio 测试通过：`131 passed`。
- ESP32 MQTT 固件合约测试已覆盖 topic 构造、telemetry QoS 0、command/ack QoS 1、status retain、LWT retain 和 command 订阅 QoS 1。
- 双击启动链路的 smoke test 通过，这一步由 `Check-MQTT-Setup.cmd --no-pause` 调用 launcher smoke 覆盖。
- PyInstaller 打包通过，生成 `dist\MotorStudio\MotorStudio.exe`，并通过 packaged smoke test。
- `Check-MQTT-Setup.cmd --no-pause` 通过：发现 `third_party\mosquitto\mosquitto.exe`，`127.0.0.1:1883` 可达，launcher smoke test 通过，MQTT loopback 通过。
- MQTT loopback 已验证 `mqtt_connected=yes`、`online=yes`、`telemetry=yes(channel=0)`、`ack=yes(channel=3)`、`telemetry_after_command=yes(channel=3)`、`offline=yes`。
- 预检脚本已检查 Windows 防火墙规则 `ESP32 Gateway MQTT 1883`；当前本机已经添加这条 TCP 1883 入站规则。
- 预检脚本已列出本机串口；当前可见 `COM8` 为 Espressif native USB 设备，`VID:PID=303A:1001`，可作为优先 flash/monitor 候选端口；`COM6` 为 CH340 USB serial，`VID:PID=1A86:7523`。
- `Flash-ESP32-MQTT.cmd -BuildOnly` 通过：使用占位参数 `dummy_ssid`、`dummy_password` 和 broker host `192.168.1.45` 生成本地忽略配置 `build\esp32-mqtt-local.defaults`，并通过 `build\esp32-mqtt-idf` 专用构建目录完成 ESP-IDF build。
- 本地 defaults 已确认按多行无 BOM 写入，`sdkconfig` 中已确认 `CONFIG_GATEWAY_WIFI_STA_SSID="dummy_ssid"`、`CONFIG_GATEWAY_WIFI_STA_PASSWORD="dummy_password"`、`CONFIG_GATEWAY_MQTT_BROKER_HOST="192.168.1.45"` 生效。
- ESP-IDF build 通过，应用二进制大小为 `0x118790`，最小 app 分区剩余 `0x5e870`，约 `25%`。
- 在 Codex 沙盒用户下直接跑 ESP-IDF 会遇到 ESP-IDF Git ownership 和 Ninja PATH 问题；使用正常 Windows 用户环境运行 helper 后构建通过。脚本已经修正为如实传播 `idf.py` 退出码。
- `git diff --check` 没有发现空白错误；输出中只有 Git 对 LF/CRLF 转换的提示。
- conflict marker 检查没有命中 Git 冲突标记。文档中使用 `"<{7}|={7}|>{7}"` 这种等价写法，是为了避免检查命令扫到文档自身时产生假阳性。

说明：`build/`、`dist/`、`.venv/`、`managed_components/` 都是本地产物，不应提交。

## 逐项验收审计

下面按当前目标逐项记录证据。凡是需要真实 ESP32 硬件在线才能证明的项目，在没有完成实机闭环前一律保持未完成，不用本机 loopback 或模拟器结果替代。

| 验收项 | 当前状态 | 当前证据 |
| --- | --- | --- |
| 双击打开上位机 GUI | 本机启动链路已验证 | `MotorStudio.vbs`、`MotorStudio-Debug.cmd` 和 `tools/motor_studio/launch.py` 已实现；`Check-MQTT-Setup.cmd --no-pause` 已运行 launcher smoke test。 |
| 上位机可以启动或连接本机 MQTT Broker | 本机已验证 | `Check-MQTT-Setup.cmd --no-pause` 显示 `127.0.0.1:1883` 可达，并完成 MQTT loopback；GUI 代码会在 MQTT connect 前检查端口，不可达时尝试启动 Mosquitto。 |
| ESP32 上电后连接 Wi-Fi 和 Broker | 仍需真实 ESP32 硬件验证 | 固件构建和配置脚本已准备好，但当前只用占位 Wi-Fi 参数完成 `-BuildOnly`，没有用真实 Wi-Fi 凭据烧录并观察设备上线。 |
| 上位机显示 ESP32 online | 仍需真实 ESP32 硬件验证 | 模拟器和 loopback 已验证 online topic；真实 ESP32 online 还未收到。 |
| 上位机看到周期 telemetry | 仍需真实 ESP32 硬件验证 | 模拟器和 loopback 已验证 telemetry；真实 ESP32 telemetry 还未收到。 |
| ESP32 收到 channel 命令后更新 channel 并返回 ACK | 仍需真实 ESP32 硬件验证 | PC 端验收脚本会使用唯一 `cmd_id` 验证 ACK 和后续 telemetry channel；真实硬件还未跑通。 |
| GUI 日志显示命令发送、ACK 接收、telemetry 接收 | PC 链路已验证，真实硬件仍需验证 | GUI 和 `MqttGatewayClient` 会记录收发 topic/payload；`Check-MQTT-Setup.cmd --no-pause` 的 loopback 证实 PC 侧日志路径可用。 |
| ESP32 断电或断网后上位机显示 offline | 仍需真实 ESP32 硬件验证 | 固件配置了 retained LWT offline，GUI 有 timeout 兜底；但尚未对真实 ESP32 做断电/断网验收。 |
| ESP32 工程 `idf.py build` 通过 | 本机已验证 | `Flash-ESP32-MQTT.cmd -Ssid dummy_ssid -Password dummy_password -BrokerHost 192.168.1.45 -BuildOnly` 已通过，应用 bin 大小 `0x118790`。 |
| 上位机工程能打包成 exe | 本机已验证 | `Package-MotorStudio.cmd --no-pause` 已通过，生成 `dist\MotorStudio\MotorStudio.exe` 并通过 packaged smoke test。 |
| README 写清楚完整测试步骤 | 已记录，仍随实机结果更新 | 根目录 `README.md`、`docs/MQTT_GATEWAY_BRINGUP.md` 和本文件已记录安装、配置、预检、烧录、GUI、验收和打包步骤。 |

## 当前未完成的实机验证

本机已经完成真实 Mosquitto Broker 和无硬件 MQTT loopback 验证。

本次运行仓库根目录的预检脚本：

```powershell
cmd.exe /c Check-MQTT-Setup.cmd --no-pause
```

结果：

- 本机局域网 IPv4：`192.168.1.45`。
- 已找到 `third_party\mosquitto\mosquitto.exe`。
- `127.0.0.1:1883` 当前可达。
- 当前已存在 Windows 防火墙规则 `ESP32 Gateway MQTT 1883`，允许 TCP 1883 入站。
- Motor Studio launcher smoke test 通过。
- 串口枚举已显示 `COM8` 为 Espressif native USB 候选端口，`COM6` 为 CH340 USB serial。
- MQTT loopback 通过，包含 online、telemetry、channel ack、ack 后 telemetry channel 更新、offline。

短超时真实硬件验收尝试：

```powershell
cmd.exe /c Run-ESP32-MQTT-Acceptance.cmd --timeout 5 --no-wait-offline
```

结果未通过。脚本成功连接本机 Broker，并写入 `build\mqtt-hardware-acceptance.json`，但只收到 retained offline：

- `mqtt_connected=true`
- `online_seen=false`
- `telemetry_seen=false`
- `ack_seen=false`
- `channel_command_published=false`
- `offline_seen=true`
- `error="ESP32 online status was not received"`

失败摘要中的 diagnostics 为：

- `Only retained offline status was received before online; the ESP32 may be powered off, disconnected, or still using an old broker host.`
- `Motor Studio should use broker host 127.0.0.1, but ESP32 firmware must use the PC LAN IPv4 address: 192.168.1.45.`

这说明当前本机 Broker 和验收脚本可用，但没有收到真实 ESP32 的 online/telemetry/ACK 证据，真实硬件闭环仍保持未完成。

还没有真实 ESP32 硬件联机验证以下闭环：

1. ESP32 上电后加入局域网。
2. ESP32 连接电脑 IP 上的 Mosquitto Broker。
3. 上位机显示 ESP32 online。
4. 上位机持续收到 telemetry。
5. 上位机发送 channel set 后收到 ack。
6. ESP32 断电或断网后，上位机最终显示 offline。

当前还没有完成真实 ESP32 MQTT 验收的原因是：本轮只使用占位 Wi-Fi 参数验证了 `Flash-ESP32-MQTT.cmd -BuildOnly`，没有拿到现场真实 STA Wi-Fi 凭据，也没有执行 `-Port COM8 -Monitor` 的实际烧录和串口监视。仓库跟踪文件 `sdkconfig.defaults` 仍保留空 Wi-Fi 和示例 broker host；实机验收时应使用 `Flash-ESP32-MQTT.cmd` 写入已忽略的 `build\esp32-mqtt-local.defaults`。推荐省略 `-Password` 参数，让脚本用隐藏输入提示 Wi-Fi 密码；不要把真实 Wi-Fi 密码提交到仓库，也不要把真实密码写进文档或终端记录。

为了让实机验收结果更明确，仓库新增了真实 ESP32 MQTT 验收脚本：

```powershell
.\Run-ESP32-MQTT-Acceptance.cmd
```

这个根目录入口会先确保 Motor Studio 的 `.venv` 和依赖可用，然后使用本机 Broker 默认参数运行真实硬件 MQTT 验收，并默认等待 offline 步骤。验收输出会追加写入 `build\mqtt-hardware-acceptance.log`，同时把结构化摘要写入 `build\mqtt-hardware-acceptance.json`。自定义参数会追加在默认参数之后，例如 `.\Run-ESP32-MQTT-Acceptance.cmd --timeout 60` 会保留默认 host、port、device_id、offline 验收、log 路径和 JSON 路径，只覆盖 timeout；早期联调如果只想验证 online、telemetry 和 ACK，可以追加 `--no-wait-offline` 跳过最终断电/LWT 步骤，同时保留默认 log 和 JSON 路径。JSON 摘要会记录本次运行的 host、port、device_id、channel、timeout、是否等待 offline、是否停止脚本启动的 Broker，以及 UTC 开始/结束时间和耗时。即使某个步骤超时或失败，JSON 摘要也会写入 `passed=false` 和 `error` 字段，并保留失败前已经观察到的部分状态，方便保留现场排查证据。如果失败前只收到旧 retained offline 而没有收到 online，JSON 和日志还会写入 `diagnostics`，提示检查 ESP32 是否上电、是否仍使用旧 broker host，以及 ESP32 固件应使用电脑局域网 IPv4 而不是 `127.0.0.1`。这两个文件只作为本地验收记录，不应提交。

也可以直接运行 Python 入口：

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_hardware_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --summary-json build\mqtt-hardware-acceptance.json
```

ESP32 已烧录并上电后，这个脚本会连接本机 Broker、等待 online、等待 telemetry、下发 channel set、等待 ack，并确认 ack 后 telemetry 的 channel 已更新。完整离线验收可加 `--wait-offline`：

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_hardware_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001 --channel 3 --wait-offline --summary-json build\mqtt-hardware-acceptance.json
```

运行到离线步骤时，按提示断开或关闭 ESP32。脚本会忽略进入离线验收阶段之前收到的旧 retained offline，要求提示之后收到新的 offline 才算通过。完整通过摘要应包含 `mqtt_connected=yes`、`online=yes`、`telemetry=yes`、`ack=yes`、`telemetry_after_command=yes` 和 `offline=yes`。脚本每次运行都会生成唯一 channel command `cmd_id`，只有 ACK 返回的 `cmd_id` 和 channel 都匹配本次命令时，才把 ACK 计为通过，避免把旧命令 ACK 当成本次验收结果。真实验收还会检查 status 和 telemetry 的 `payload device_id` 是否等于本次 `--device-id`，避免同一 topic 或残留消息里的错误设备 ID 被误算为目标 ESP32。如果验收过程中收到其他设备 ID 的 status 或 telemetry，失败摘要会记录 `status_device_id_mismatch` 和 `telemetry_device_id_mismatch`，并在 `diagnostics` 中提示检查 ESP32 MQTT device_id 配置和 retained broker 消息。JSON 摘要中会把本次下发命令记录为 `run.channel_cmd_id`，用 `channel_command_published` 表示命令是否已经实际发出，把实际看到的 ACK 记录为 `ack_cmd_id`，同时记录 `ack_ok`、`ack_channel` 和 `ack_message`，方便在 ESP32 返回 `ok:false` 时直接看到固件给出的失败原因。如果真实 ESP32 返回的是本次 `cmd_id`，但 `ok` 或 `channel` 不符合预期，或者 channel 是无法解析的畸形 ACK，验收脚本不会把回调打崩，而是让本次 ACK 保持未通过，并在失败 JSON 和日志的 `diagnostics` 中带出实际 `ack_ok`、`ack_channel`、`ack_message`，提示检查 ESP32 的 `ACK payload`。JSON 摘要里也会包含 `passed`、`require_offline`、各检查项布尔值、通道值、文本 `summary` 和 `run` 运行参数；`run` 中包含 `started_at_utc`、`finished_at_utc` 和 `duration_s`，方便对齐串口 monitor、GUI 日志和验收记录；失败时还会包含 `error`，并尽量保留已经观察到的部分结果。这仍然不替代 GUI 观察，但可以给真实硬件 MQTT 链路留下可复现的验收记录。

## 无硬件 MQTT 链路验证

仓库中新增了 ESP32 MQTT 模拟器：

```powershell
.\.venv\Scripts\python tools\motor_studio\simulate_esp32_mqtt.py --host 127.0.0.1 --port 1883 --device-id esp32_001
```

它会模拟 ESP32：

- 发布 retained online status。
- 周期发布 telemetry。
- 订阅 channel set 和 reboot 命令。
- 收到 channel set 后更新 mock channel 并发布 ack。
- 配置 retained offline Last Will，用于模拟异常断线时的 LWT 契约。
- 停止时发布 retained offline status。

这个模拟器只用于验证 Windows GUI 和 Broker 链路，不替代真实 ESP32 固件验收。

也可以运行自动 loopback 验证脚本。它会尝试启动本机 Mosquitto，然后启动模拟器和上位机 MQTT client，自动检查 online、telemetry、channel ack、ack 之后 telemetry 的 channel 更新，以及 offline：

```powershell
.\.venv\Scripts\python tools\motor_studio\mqtt_loopback_check.py --host 127.0.0.1 --port 1883 --device-id esp32_001
```

脚本通过时，摘要会显示 `telemetry_after_command=yes(channel=目标通道)`，方便确认上位机下发 channel set 后，模拟 ESP32 的后续 telemetry 已切到目标通道。

如果本机没有 Mosquitto，脚本会明确提示先安装 Mosquitto，或把 `mosquitto.exe/cmd/bat` 放到 `tools/mosquitto`。

## 推荐完整测试步骤

1. 在 Windows 安装 Mosquitto。
2. 确认 `mosquitto.exe` 在 PATH、常规安装目录 `C:\Program Files\mosquitto\mosquitto.exe`，或复制到 `tools/mosquitto/mosquitto.exe`。
3. 开放 Windows 防火墙 TCP 1883。
4. 运行仓库根目录的预检脚本：

   ```powershell
   .\Check-MQTT-Setup.cmd
   ```

   这个脚本会显示电脑局域网 IPv4 地址，并提示地址填写规则：Motor Studio 的 Broker host 使用 `127.0.0.1`，ESP32 的 Broker host 使用电脑局域网 IPv4。脚本还会检查 Mosquitto、检查 `127.0.0.1:1883`、运行上位机启动链路 smoke test，并在 Broker 可用时运行 MQTT loopback。`--no-pause` 可以放在任意参数位置，方便自动化验收调用。

5. 使用本地硬件烧录辅助脚本生成不提交的本地配置并构建。当前本机 broker host 应使用 `192.168.1.45`，候选端口优先用 `COM8`：

   ```powershell
   .\Flash-ESP32-MQTT.cmd -Ssid "你的WiFi名称" -BrokerHost 192.168.1.45 -Port COM8 -BuildOnly
   ```

   确认 build 通过后再烧录并打开 monitor：

   ```powershell
   .\Flash-ESP32-MQTT.cmd -Ssid "你的WiFi名称" -BrokerHost 192.168.1.45 -Port COM8 -Monitor
   ```

   如果省略 `-Password`，脚本会用隐藏输入提示 Wi-Fi 密码。这个脚本会生成 `build\esp32-mqtt-local.defaults`，使用专用构建目录 `build\esp32-mqtt-idf`，并通过 `SDKCONFIG_DEFAULTS=sdkconfig.defaults;build/esp32-mqtt-local.defaults` 合并配置。`build/` 已被忽略，因此不会提交 Wi-Fi 密码。

6. 也可以手动修改 `sdkconfig.defaults` 后构建并烧录 ESP32，但不要把真实 Wi-Fi 密码提交到仓库：

   ```powershell
   idf.py set-target esp32s3
   idf.py build
   idf.py flash monitor
   ```

7. 双击 `MotorStudio.vbs`。
8. Broker host 使用 `127.0.0.1`，port 使用 `1883`，device_id 使用 `esp32_001`。
9. 点击 `Start Broker`。
10. 点击 `Connect`，使用 MQTT 模式连接。
11. ESP32 上电后观察 online、telemetry、ack 和 offline 状态。
12. 使用真实硬件验收脚本留下自动化记录：

   ```powershell
   .\Run-ESP32-MQTT-Acceptance.cmd
   ```

如果暂时没有 ESP32 硬件，可以先运行 `tools\motor_studio\simulate_esp32_mqtt.py`，确认上位机 GUI 能显示 online、telemetry、ack 和 offline。

## 打包 exe

开发环境中可以直接运行仓库根目录的打包脚本：

```powershell
.\Package-MotorStudio.cmd
```

生成文件位于：

```text
dist\MotorStudio\MotorStudio.exe
```

脚本会自动创建 `.venv`，安装 `tools/motor_studio/requirements.txt` 和 PyInstaller，并把临时构建产物写入已忽略的 `build/`、`dist/` 目录。

打包脚本还会把 `tools/mosquitto/mosquitto.conf.example` 和 `tools/mosquitto/README.md` 复制到 `dist\MotorStudio\tools\mosquitto\`。这样从 `dist\MotorStudio` 目录双击 `MotorStudio.exe` 时，上位机仍能找到第一版实验用的 Mosquitto 配置。`mosquitto.exe` 本身不会被打进包里；如果希望只靠 `dist\MotorStudio` 目录启动 Broker，需要另外安装 Mosquitto，或把兼容的 `mosquitto.exe/cmd/bat` 放到这个复制出来的 `tools\mosquitto` 目录。
