# 栖衡 2.1 · 多户型智能家居实验平台

**新增调度实验室**　全屋页可选择「公平协同」。在纯模拟户型点击「调度实验室」，对比四种策略、测试预算减半、查看增加功率后的房间变化，或运行独立的家电错峰仿真。见 [队内简报与复现实验](docs/fair-lab.md)。拉取后请重建前端并重启服务。

新增长期回报策略、六个生活场景、按成员与房间区分的偏好、决策解释和模拟电量对照。详见 [使用方式与连续调度实验](docs/comfort.md)。

首页是全屋调度，支持动态编辑 1 至 12 个区域。双区实验、策略对比、事件记录保留原版口径。参阅 [多户型架构与实验](docs/adaptive-homes.md)。从旧版升级请先退出旧服务并执行 `npm --prefix frontend run build`。

![六区调度](docs/全屋调度.png)

攀登杯预选本地演示版。初次使用先读 [两分钟演示提纲](docs/攀登杯演示.md)。工程决策、实验口径和待验证项目见 [ADR 0002](docs/decisions/0002-presentation.md)。原始规划保留供对照。

## 在本机启动

Windows 双击 `start-demo.cmd`，或在已有依赖和前端构建产物时执行 `.venv\Scripts\python.exe demo.py`。浏览器访问 http://127.0.0.1:8765 。再次启动会尝试打开已运行的控制台。演示入口强制关闭 MQTT，并只监听本机。控制台运行实际的仿真环境，与原有 Mock API 分开。正常退出可在服务终端按 Ctrl+C。

## 新环境安装

需要 Python 3.11、uv、Node.js 20 或更高版本。第一次安装和重新训练需要联网获取依赖。下列命令在仓库根目录执行。

```sh
uv sync --frozen --extra rl
npm --prefix frontend ci
npm --prefix frontend run build
uv run --no-sync python experiments/train.py --algo independent_q --seed 42 --episodes 200 --out experiments/results/independent_q
uv run --no-sync python experiments/train.py --algo qmix --seed 42 --episodes 96 --out experiments/results/qmix
uv run --no-sync python demo.py
```

不装 rl 时可使用 `uv sync --frozen` 并跳过训练。全屋共享网络随仓库提供轻量 JSON 权重，推理无需 PyTorch。双区的额外学习策略从上述目录的 policy.json 和 policy.pt 载入，缺少模型或 PyTorch 时相应策略隐藏。双区训练输出目录必须不存在，如要另外实验可换 --out 目录。已装好 rl 后避免用不带 --extra rl 的普通 uv sync 移除其依赖。

## 复现与测试

```sh
uv run --no-sync pytest -q
uv run --no-sync ruff check .
npm --prefix frontend run build
uv run --no-sync python experiments/evaluate.py --all
```

默认批量评估读取 experiments/configs/rule_baseline.yaml。不加 --all 时仅跑独立规则。每次生成独立目录，包含参数、模型哈希、代码版本、逐分钟事件、各回合 CSV、分场景均值与样本标准差。只运行训练与评估脚本不会改动控制台的历史快照。

- 控制台支持 22 个场景、不同功率预算、照度偏好、限时人工接管、故障注入、单步和多倍速。现场对比重新运行整场，临时接管不计入该对比。
- 事件和偏好写入本机 demo.sqlite3。重启后仍保留。后端为单进程演示设计，最多保留最近 32 个仿真会话。
- 开发时分别启动 `uv run --no-sync uvicorn backend.app.main:app --host 127.0.0.1 --port 8000` 和 `npm --prefix frontend run dev`。开发模式不会自动刷新已构建的 dist。
- 固件、硬件模式和 MQTT 联调参见 [房间节点说明](firmware/room_node/README.md)。仅供低压实验，未接入市电。未实测能耗与网络指标。负责人已确认本阶段保持私有，不添加开源许可证，见 ADR 0003。

## 最终评估与实物准备

- [多种子实验与消融小结](docs/实验小结.md) 记录 20 份独立模型、3 个固定策略和 2,530 次评估。复跑用 `uv run --extra rl python experiments/study.py --workers 4`，无需覆盖演示模型。控制台已保存 study.json 快照。
- `uv run --extra rl --with amqtt==0.12.2 python experiments/bench.py` 在随机回环端口启动独立代理，验证双合成节点、人工接管、重试和冻结推理。不会连接实物。演示模型不存在时只测可用策略。
- 默认启动入口只运行仿真。只有手动配置设备模式和 MQTT 的网关才显示实物联调页。真正的双节点、功耗、网络和故障验收见 [#10](https://github.com/Naloam/smart-home-marl/issues/10)。
