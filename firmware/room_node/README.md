# ESP32 房间节点

参考板 ESP32 DevKit，PlatformIO + Arduino。没有 local.h 时编译为不联网、输出关闭的配置。未在实物上验证，禁止接市电。先核对实际模块、驱动和引脚，参见项目硬件文档。

- SHT31 地址 0x44 与 BH1750 共用默认 I²C，PIR 引脚 27。LED PWM 引脚 25，风扇开关引脚 26。默认驱动高电平有效。
- 两节点需分别配置 living_room 和 bedroom。私有文件 src/local.h 已加入 Git 忽略，内容形如

```cpp
#define ROOM "living_room"
#define WIFI_NAME "replace"
#define WIFI_SECRET "replace"
#define BROKER_URI "mqtt://broker.local:1883"
#define TIME_SERVER "ntp.local"
```

- 在本目录运行 `pio run` 编译。不要提交真实配置或编译产物。使用局域网可达的授权 Broker 和可用时间源。开发用回环 Broker 只能供本机测试。不要将匿名服务开放给外网。
- 每 5 秒上报遥测和实际输出状态，每 30 秒心跳。失联、时钟未同步或 30 秒没有新命令时关闭输出。命令使用 UTC 秒精度，重复 ID 不重复改写输出。节点状态表示控制引脚的目标档位，未通过功率计证实物理设备已工作。
- 设备模式需同时设置 SMARTHOME_DATA_SOURCE=device 和 SMARTHOME_MQTT_ENABLED=true，另设 SMARTHOME_MQTT_HOST、SMARTHOME_MQTT_PORT。单进程启动 uvicorn backend.app.main:app。首次手动命令需两个节点都已有最新状态。不要使用演示启动脚本控制实物。
- POST /api/v1/commands 接受 JSON，例如 `{"room_id":"living_room","light_level":1,"fan_on":false}`。单进程串行下发，1.5 秒未确认用同一编号重试一次，3 秒无有效回执时阻止紧接着的新命令。仅在受控实验环境使用本机 API。设备页支持人工操作与明确触发的单轮推理，未开启无人值守自动控制。

如已安装并核验 INA219，可在私有 local.h 中加 `#define ENABLE_INA219`。未启用或读取失败时不上传功率。测得功率只用于报告，保护仍按档位功率表核算，使用前需核对实际负载。设备页按相邻样本梯形积分，无连续样本不报能耗。连续样本间隔大于 10 秒的缺口不计。设备上报没有用户身份数据。

POST /api/v1/commands/cycle 仅接受单次策略请求，例如 `{"policy":"cooperative"}`。也可用 rule_based 或已加载的 independent_q、qmix。必须有双房间有效遥测和状态，按先降载后增载的顺序逐个等待确认。手动指令默认锁定该房间 30 秒，自动操作跳过接管房间。接管结束后仍需手动触发下一次推理。网关重启会丢失内存中的接管、回执和积分统计，请先核验设备状态。

GET /api/v1/device/metrics 返回最近 1,000 个已发命令的确认数、成功率、成功命令 P95 以及本次进程的实测能耗和有效秒数。超时与状态不一致计为失败，重发沿用同一 ID。不要以仿真或回环数据替代实物报告。
