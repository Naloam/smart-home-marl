# deployment — 本地开发依赖

## 启动 MQTT Broker

```bash
docker compose -f deployment/docker-compose.yml up -d
# 验证(需要本地安装了 mosquitto 客户端):
mosquitto_sub -h 127.0.0.1 -t "home/v1/#" -v
```

- 端口仅绑定 `127.0.0.1:1883`,不会暴露到局域网或公网;
- 匿名访问仅限回环开发,严禁用于公网或生产网络(见 mosquitto.conf 头部警告);
- 当前后端默认**不连接** Broker(`SMARTHOME_MQTT_ENABLED=false`),启动后端无需
  先启动 Mosquitto;联调时设置 `SMARTHOME_MQTT_ENABLED=true`。

## Topic 与消息格式

见 `docs/mqtt_protocol.md`。
