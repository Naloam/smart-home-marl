# smart-home-marl — 基于多智能体的智能家居系统

本科创新训练项目研究原型:两区域(客厅/卧室)智能家居中的**安全约束多智能体协同控制**。
比较规则控制、独立 Q 学习和 QMIX 三类方法;先在仿真中训练,冻结策略后部署到低压硬件
(ESP32 + 低压 LED + 低压风扇)。

- 项目周期:2026-10 至 2028-03,团队 4 人
- 仓库可见性:Private
- 安全边界:第一版**不控制 220V 市电,不改装真实空调**,只使用低压演示设备

## 当前实现状态

| 模块 | 状态 | 说明 |
|------|------|------|
| 两区域确定性仿真器 | 已实现(最小版) | `reset`/`step`/指标/场景,简化热-光模型 |
| 规则控制基线 | 已实现 | 可解释规则 + `reason_code`,经安全监督器检查 |
| 安全监督器 | 已实现(最小版) | 档位/状态校验、人工接管、过期数据、共享功率 |
| FastAPI 后端 | 已实现(Mock) | `/health`、`/api/v1/status`、`/api/v1/events` |
| 前端控制台 | 已实现(Mock) | Vue 3 页面展示两房间,显式 `MOCK DATA` 标识 |
| MQTT 开发配置 | 已实现 | Mosquitto 本地配置 + Docker Compose(仅回环) |
| 独立 Q 学习 / QMIX | 计划实现 | 只定义了接口与后续任务,未实现训练 |
| 真实硬件接入 | 计划实现 | 固件目录目前只有说明文档 |
| 真实用户认证/数据库 | 非目标(第一版) | 见 `docs/requirements.md` |

## 技术栈

Python 3.11 · FastAPI · MQTT/Mosquitto · Gymnasium 风格仿真(双智能体参考 PettingZoo
Parallel 语义) · PyTorch(可选 `rl` 依赖组,初始化阶段不安装) · Vue 3 + TypeScript +
Vite · SQLite/CSV/JSONL(计划) · pytest · Ruff · GitHub Actions

## 快速启动

前置:Python 3.11 与 [uv](https://docs.astral.sh/uv/),Node.js ≥ 20,Docker(可选,仅 MQTT)。

```bash
# 1. 安装 Python 依赖(自动创建 .venv 并生成/使用 uv.lock)
uv sync

# 2. 启动后端(默认 Mock 模式,不连接 MQTT/硬件)
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000

# 3. 启动前端(另开终端)
cd frontend
npm install
npm run dev          # http://localhost:5173,通过代理访问后端

# 4. 启动本地 MQTT Broker(可选,当前后端默认不连接)
docker compose -f deployment/docker-compose.yml up -d
```

环境变量示例见 `.env.example`(仅非秘密占位值)。真实设备接入必须显式配置
`SMARTHOME_DATA_SOURCE=device` 且 `SMARTHOME_MQTT_ENABLED=true`,默认一律为 Mock。

## 测试与静态检查

```bash
uv run pytest                 # 单元 + 集成测试
uv run ruff check .           # lint
cd frontend && npm run build  # 前端类型检查 + 构建
```

## 运行规则基线评估

```bash
uv run python experiments/evaluate.py --config experiments/configs/rule_baseline.yaml
```

结果(指标 + metadata)写入 `experiments/results/<run_id>/`,原始结果不提交 Git。

## 目录说明

```text
config/        房间/安全/奖励 YAML 配置
docs/          需求、架构、MQTT 协议、实验协议、硬件接线、决策记录
firmware/      ESP32 房间节点固件(当前仅说明)
simulator/     两区域确定性仿真环境(Gymnasium 风格)
algorithms/    策略接口与规则基线(Q 学习/QMIX 为后续任务)
backend/       FastAPI 应用(api/schemas/state/safety/mqtt/services)
frontend/      Vue 3 + TS + Vite 控制台
deployment/    Mosquitto 配置与 docker-compose
experiments/   实验配置、评估脚本、结果目录(结果不入库)
tests/         pytest 单元与集成测试
```

## 安全边界与隐私

- 算法不直接操作 GPIO;所有候选动作必须经过独立安全监督器。
- 人工接管优先于任何自动策略;数据过期时禁止依赖过期状态自动动作。
- 不采集真实家庭身份信息;实验使用合成或匿名化数据。
- 禁止提交 `.env`、密钥、模型权重、私人原始数据(见 `.gitignore`)。

## 许可证

待项目负责人确认后添加。在确认之前,本仓库及其代码不对外授权使用。
