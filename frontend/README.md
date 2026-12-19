# 栖衡控制台

Vue 3 + TypeScript + Vite。运行 npm ci 后用 npm run dev 开发，代理 /api 到本机 8000。npm run build 生成 dist，FastAPI 启动时可直接托管构建结果。

交互数据来自 /api/v1/lab 的仿真会话，偏好和事件使用后端 SQLite。策略对比先实时计算当前参数下的整场结果，下方另列指定代码版本的历史测试集快照。执行 experiments/report.py 可以从批量结果生成 src/benchmark.json，更新快照时需复核页面结论。

演示界面始终控制本机仿真，不向硬件发送指令。
