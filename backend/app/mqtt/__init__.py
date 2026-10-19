"""MQTT 接入层。

后端启动默认**不连接** Broker(须显式设置 SMARTHOME_MQTT_ENABLED=true)。
命令收发、回执与去重在 G3 实现;当前先集中定义 Topic 常量,
禁止在多个模块散落硬编码(见 docs/mqtt_protocol.md)。
"""
