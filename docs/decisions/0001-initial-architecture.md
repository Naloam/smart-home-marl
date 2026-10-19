# ADR 0001:初始技术架构选择

- 状态:已接受(2026-10-19)
- 决策人:项目负责人(团队评审)
- 影响范围:全仓库

## 背景

项目需要在 2026-10 至 2028-03 内,由 4 人本科团队完成两区域智能家居的安全约束
多智能体协同控制研究:规则基线 vs 独立 Q 学习 vs QMIX,先仿真后低压硬件部署。
约束:成员技能以 Python/Web/嵌入式为主;经费与设备有限;必须可复现、可测试、
安全边界明确。

## 决策

| 项 | 选择 |
|----|------|
| 语言 | Python 3.11(全后端统一) |
| 依赖管理 | `pyproject.toml` + `uv` 锁定(`uv.lock`) |
| 后端 | FastAPI + Pydantic(v2) |
| 通信 | MQTT(Mosquitto 本地开发,Docker Compose 启动) |
| 仿真 | Gymnasium 风格单文件环境,双智能体接口参考 PettingZoo Parallel 语义 |
| RL | PyTorch,放 `rl` 可选依赖组,初始化阶段不安装 |
| 前端 | Vue 3 + TypeScript + Vite |
| 数据 | SQLite/CSV/JSONL(按需引入,不先建完整数据库) |
| 质量 | pytest + Ruff + GitHub Actions |
| 硬件 | ESP32 + 低压传感器/执行器,固件框架 G3 前评估 |

## 备选方案与放弃原因

- **Flask/Django**:FastAPI 原生 async + Pydantic schema 校验更契合 IoT 网关;
  Django 过重。
- **ROS/ROS2**:机器人生态对两房间控制场景过重,学习与部署成本高。
- **单智能体集中控制**:无法研究多智能体协同与共享约束仲裁,不满足研究主线。
- **venv + requirements.txt**:可用但跨平台锁定弱于 `uv.lock`;若团队环境不支持
  uv,再统一降级并在本 ADR 追加记录。
- **云平台(Blynk/Home Assistant)**:引入云端依赖与黑盒逻辑,违反"本地、可控、
  可复现"原则;Home Assistant 可作为后期对照演示,不作主线。
- **React**:团队现有经验偏 Vue,Vue 3 组合式 API 足够。

## 代价与风险

- FastAPI/MQTT 生态更新快,需用锁文件抑制意外升级;
- 仿真器为教学级简化模型,G3 需与实测对比并保留版本化参数;
- PyTorch 放可选组意味着 CI 默认不覆盖 RL 代码,RL 实现时需单独加 CI job。

## 重新评估条件

- 团队环境无法安装 uv(降级 venv + requirements 方案);
- 需要接入超出两区域/低压范围的新硬件(重新评审安全边界);
- RL 训练需要分布式或 GPU 集群(重新评审训练架构);
- 前端复杂度显著上升(重新评估图表与状态管理方案)。
