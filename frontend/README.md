# 栖衡控制台

Vue 3 + TypeScript + Vite。运行 npm ci 后用 npm run dev 开发，代理 /api 到本机 8000。npm run build 生成 dist，FastAPI 启动时可直接托管构建结果。

交互数据来自 /api/v1/lab 的仿真会话，偏好和事件使用后端 SQLite。策略对比先实时计算当前参数下的整场结果，下方另列指定代码版本的历史测试集快照。下方快照来自 experiments/study.py 生成的 study.json。仅在核对实验口径后替换 src/study.json 并更新说明。旧版单次训练报告数据保留在 src/benchmark.json。

演示启动器始终只控制本机仿真。单独启用设备网关时会多出实物联调页，按键可下发设备指令。
