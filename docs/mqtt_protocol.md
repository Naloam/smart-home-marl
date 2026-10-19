# MQTT 协议(v1)

> Broker:Eclipse Mosquitto,本地开发配置见 `deployment/`。
> 开发环境允许匿名访问**仅限绑定 127.0.0.1 的回环开发**;严禁将匿名配置用于
> 公网或生产网络。

## 1. Topic 约定

| Topic | 方向 | QoS | Retain | 内容 |
|-------|------|-----|--------|------|
| `home/v1/{room}/telemetry` | 节点 → 后端 | 1 | 否 | 传感器遥测 |
| `home/v1/{room}/state` | 节点 → 后端 | 1 | 是 | 设备实际状态 |
| `home/v1/{room}/cmd` | 后端 → 节点 | 1 | 否 | 控制命令 |
| `home/v1/{room}/ack` | 节点 → 后端 | 1 | 否 | 执行回执 |
| `home/v1/system/heartbeat` | 节点 → 后端 | 1 | 否 | 在线与健康 |
| `home/v1/system/event` | 后端 → 订阅者 | 1 | 否 | 安全拦截、故障与系统事件 |

`{room}` 第一版仅允许 `living_room`、`bedroom`。Topic 定义集中在
`backend/app/mqtt/topics.py`,不得散落硬编码。

## 2. 通用字段约定

- `schema_version`:固定 `"1.0"`,不兼容变更时升主版本;
- `timestamp`:ISO 8601 UTC,如 `2026-10-19T10:00:00Z`;
- `sequence`:节点内单调递增序号,用于乱序/丢包检测;
- `device_id`:节点唯一标识,如 `living_room_node`。

## 3. 遥测消息(`telemetry`)

```json
{
  "schema_version": "1.0",
  "device_id": "living_room_node",
  "room_id": "living_room",
  "timestamp": "2026-10-19T10:00:00Z",
  "sequence": 42,
  "sensors": {
    "temperature_c": 24.5,
    "relative_humidity_pct": 48.0,
    "illuminance_lux": 320.0,
    "occupancy": "occupied"
  },
  "quality": {"valid": true, "stale": false, "errors": []}
}
```

`occupancy ∈ {occupied, unoccupied, unknown}`。传感器缺测时对应字段置 `null` 并在
`quality.errors` 说明,不得伪造读数。

## 4. 设备状态(`state`,Retain)

```json
{
  "schema_version": "1.0",
  "device_id": "living_room_node",
  "room_id": "living_room",
  "timestamp": "2026-10-19T10:00:00Z",
  "sequence": 43,
  "light_level": 1,
  "fan_on": false
}
```

## 5. 控制命令(`cmd`)

```json
{
  "schema_version": "1.0",
  "command_id": "550e8400-e29b-41d4-a716-446655440000",
  "room_id": "living_room",
  "issued_at": "2026-10-19T10:00:01Z",
  "expires_at": "2026-10-19T10:00:05Z",
  "policy_version": "baseline-rule-v1",
  "target_state": {"light_level": 1, "fan_on": false},
  "reason_code": "LOW_ILLUMINANCE",
  "mode": "automatic"
}
```

- `command_id`:UUID,后端生成,节点用于去重(重复 ID 直接丢弃,不重复执行副作用);
- `expires_at`:默认 `issued_at + 4s`;过期命令节点拒绝执行并回执 `expired`;
- `mode ∈ {automatic, manual}`;`manual` 来自人工接管,优先级最高;
- `reason_code`:动作原因,见 §8。

## 6. 执行回执(`ack`)

```json
{
  "schema_version": "1.0",
  "command_id": "550e8400-e29b-41d4-a716-446655440000",
  "device_id": "living_room_node",
  "room_id": "living_room",
  "timestamp": "2026-10-19T10:00:02Z",
  "result": "executed",
  "actual_state": {"light_level": 1, "fan_on": false}
}
```

`result ∈ {executed, rejected, expired, unsupported, error}`;
`rejected` 时附带 `reason`。后端在超时窗口(默认 3s)内未收到回执视为无回执故障。

## 7. 心跳与系统事件

心跳(每 30s):

```json
{"schema_version": "1.0", "device_id": "living_room_node",
 "timestamp": "2026-10-19T10:00:00Z", "status": "healthy", "uptime_s": 3600}
```

系统事件(后端发布,载荷含 `event_type`、`room_id`(可为 null)、`reason_code`、
`message`、`timestamp`)。安全拦截、模式切换、节点离线均发布事件。

## 8. reason_code 初版清单

| code | 含义 |
|------|------|
| `LOW_ILLUMINANCE` | 有人且照度低于目标,需要开灯/升档 |
| `ILLUMINANCE_SUFFICIENT` | 照度满足需求 |
| `HIGH_TEMPERATURE` | 有人且温度高于舒适上限,开风扇 |
| `TEMPERATURE_OK` | 温度在舒适区间 |
| `ROOM_UNOCCUPIED` | 无人,关闭设备 |
| `MANUAL_OVERRIDE_ACTIVE` | 人工接管中,自动动作被拒绝 |
| `STALE_DATA` | 观测数据过期,拒绝自动动作 |
| `INVALID_LIGHT_LEVEL` / `INVALID_FAN_STATE` | 动作超出合法范围 |
| `SHARED_POWER_EXCEEDED` | 联合动作超出共享功率上限 |
| `COMMAND_EXPIRED` / `COMMAND_DUPLICATE` | 命令过期/重复 |

## 9. 当前实现状态

- Topic 常量与消息 schema 已定义(本文 + `backend/app/mqtt/topics.py`);
- 后端启动**默认不连接** Broker;命令收发、回执、去重逻辑在 G3 实现;
- Mosquitto 开发配置已提供(端口仅绑定 127.0.0.1)。
