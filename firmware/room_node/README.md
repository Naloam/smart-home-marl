# room_node — ESP32 房间节点固件

> 当前状态:**尚未实现**(阶段 G3)。本目录先冻结节点职责与安全边界,
> 不用空工程伪装已完成。

## 节点职责

每个房间一个节点(`living_room_node` / `bedroom_node`):

1. 周期采集温湿度、照度、人体状态,按 `docs/mqtt_protocol.md` 发布
   `home/v1/{room}/telemetry`(带 UTC 时间戳与单调序号);
2. 订阅 `home/v1/{room}/cmd`:按 `command_id` 去重、按 `expires_at` 验期,
   过期/重复命令拒绝执行并回执说明;
3. 执行后发布 `ack` 与设备实际状态 `state`(Retain);
4. 每 30s 发布心跳;失联超时进入保守状态(灯光关闭、风扇按预定义策略);
5. 本地仅保留最低限度的设备自保护(如过温降档),**不实现任何策略逻辑**。

## 硬件范围(第一版)

ESP32 + 低压传感器(SHT31/DHT22、BH1750、PIR/毫米波)+ 低压 LED(0–3 档,
MOSFET 驱动)+ 5V 风扇。**禁止接入 220V 市电**。选型与接线见
`docs/hardware_wiring.md`。

## 待决策

- 固件框架:ESP-IDF(默认)还是 PlatformIO/Arduino(简化方案)——由硬件
  负责人在第一周评估,结论写入 `docs/decisions/`。
