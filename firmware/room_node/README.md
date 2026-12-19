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
- POST /api/v1/commands 接受 JSON，例如 `{"room_id":"living_room","light_level":1,"fan_on":false}`。单进程串行下发，1.5 秒未确认用同一编号重试一次，3 秒无有效回执时阻止紧接着的新命令。只允许实验环境通过本机 API 手动操作，未开启无人值守自动控制。
