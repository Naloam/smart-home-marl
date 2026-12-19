"""控制台和离线实验共用同一个逐分钟执行器。"""

from dataclasses import replace

from algorithms.dispatch import Timer, allocate
from algorithms.registry import MODELS, frozen
from algorithms.rule_based import RuleBasedPolicy
from backend.app.safety import SafetyContext, SafetySupervisor
from simulator import DeviceAction, SmartHomeEnv, get_scenario
from simulator.state import ROOM_IDS

OFF = DeviceAction(0, False)
FAULTS = {
    "stale": "数据过期",
    "offline": "节点离线",
    "missing": "传感缺测",
    "abnormal": "异常读数",
    "timeout": "回执超时",
    "disconnect": "通信中断",
    "manual": "场景接管",
    "duplicate": "重复命令已去重",
}
NAMES = {"living_room": "客厅", "bedroom": "卧室"}
POLICIES = {"cooperative": "协同调度", "rule_based": "独立规则", "timer": "定时控制"}


class Episode:
    def __init__(
        self,
        key,
        seed=42,
        mode="cooperative",
        limit=30,
        policy=None,
        targets=None,
        fan_mode="auto",
        quiet_window=(0, 0),
    ):
        self.scene = get_scenario(key)
        self.env = SmartHomeEnv(scenario=self.scene, max_steps=self.scene.duration)
        self.targets = targets
        self.fan_mode = fan_mode
        self.quiet_window = quiet_window
        self.manual_steps = 0
        self.seed = seed
        self.mode = mode
        if policy is None and mode in MODELS:
            policy = frozen(mode)
        self.policy = policy or (Timer() if mode == "timer" else RuleBasedPolicy())
        self.limit = limit
        self.safety = SafetySupervisor()
        if not 1 <= limit <= self.safety.config.shared_power_limit_w:
            raise ValueError("预算超出安全配置")
        self.safety.config = replace(self.safety.config, shared_power_limit_w=limit)
        self.obs = self.env.reset(seed)
        self.last_commands = {}
        self.duplicates = 0
        self.actions = {r: DeviceAction(o.light_level, o.fan_on) for r, o in self.obs.items()}
        self.manual = {}
        self.t = 0
        self.conflicts = self.rejects = self.interventions = 0
        self.reward = 0.0
        self.peak = 0.0
        self.prepare()

    def deliver(self, room, key, action):
        """单步顺序仿真。相同编号只更新设备一次。"""
        if self.last_commands.get(room) == key:
            self.duplicates += 1
            return
        self.last_commands[room] = key
        self.actions[room] = action

    def prepare(self):
        scene = self.scene
        quiet = scene.quiet[0] <= self.t < scene.quiet[1]
        start, end = self.quiet_window
        t = self.t % 1440
        self.preference_quiet = start <= t < end if start <= end else t >= start or t < end
        quiet = quiet or self.preference_quiet
        self.env.quiet = quiet
        change = scene.change
        values = self.targets or (change[1:] if change and self.t >= change[0] else scene.target)
        targets = dict(zip(ROOM_IDS, values, strict=True))
        self.env.config = replace(self.env.config, target_illuminance_lux=targets)
        self.obs = {r: replace(o, target_lux=targets[r], quiet=quiet) for r, o in self.obs.items()}

    def step(self, candidates=None):
        if self.t >= self.scene.duration:
            raise ValueError("场景结束")
        obs = self.obs
        power = self.safety.power_of
        hints = (
            {r: self.policy.act(o) for r, o in obs.items()} if candidates is None else candidates
        )
        requests = {r: c.action for r, c in hints.items()}
        if self.preference_quiet or self.fan_mode != "auto":
            requests = {
                r: DeviceAction(
                    a.light_level,
                    self.fan_mode == "occupied" and not obs[r].quiet and obs[r].occupancy,
                )
                for r, a in requests.items()
            }
        fault, start, end = self.scene.fault
        fault = fault if start <= self.t < end else ""
        room = "bedroom"
        manual = {r: a for r, (a, until) in self.manual.items() if until > self.t}
        if fault == "manual":
            manual.setdefault(room, DeviceAction(1, False))
        self.manual_steps += len(manual)
        requests.update(manual)
        locked = set(manual)
        if fault in ("missing", "abnormal", "stale", "timeout", "offline", "disconnect"):
            locked.add(room)
            requests[room] = OFF if fault in ("offline", "disconnect") else self.actions[room]
        demand = sum(map(power, requests.values()))
        conflict = demand > self.limit
        self.conflicts += int(conflict)
        proposed = requests
        if self.mode == "cooperative" or manual:
            proposed = allocate(requests, obs, locked, self.safety, self.env.config.fan_relief_c)
        ages = {room: 999} if fault in ("missing", "abnormal", "stale") else {}
        ctx = SafetyContext(current=self.actions, data_age_seconds=ages)
        decisions = self.safety.evaluate(proposed, ctx)
        actual = {r: proposed[r] if d.approved else self.actions[r] for r, d in decisions.items()}
        load = sum(map(power, actual.values()))
        if load > self.limit:
            raise RuntimeError("功率校验失败")
        self.peak = max(self.peak, load)
        # 先释放负载，随后增载。离线回退由节点执行。
        for r in sorted(actual, key=lambda r: power(actual[r]) - power(self.actions[r])):
            if not decisions[r].approved or (r == room and fault == "timeout"):
                continue
            key = f"{self.t}-{r}"
            self.deliver(r, key, actual[r])
            if fault == "duplicate" and r == room:
                self.deliver(r, key, actual[r])
        self.obs, rewards, _, _, _ = self.env.step(self.actions)
        self.reward += sum(rewards.values())
        rows = []
        for r, a in actual.items():
            local = fault if r == room else ""
            d = decisions[r]
            self.rejects += int(not d.approved)
            changed = proposed[r] != requests[r]
            self.interventions += int(changed)
            reason = (
                "人工接管"
                if r in manual
                else "功率保护"
                if not d.approved
                else "协同降载"
                if changed
                else "静音偏好"
                if self.preference_quiet
                else "通风偏好"
                if self.fan_mode != "auto"
                else "定时执行"
                if self.mode == "timer"
                else "学习策略"
                if self.mode in MODELS
                else "无人休眠"
                if not obs[r].occupancy
                else "静音时段"
                if obs[r].quiet
                else "照明与送风"
                if a.fan_on and a.light_level
                else "高温送风"
                if a.fan_on
                else "按需补光"
                if a.light_level
                else "自然光充足"
            )
            o = self.obs[r]
            invalid = local in ("missing", "abnormal", "stale", "offline", "disconnect")
            rows.append(
                dict(
                    id=r,
                    name=NAMES[r],
                    temp=None if invalid else round(o.temperature_c, 1),
                    humidity=None if invalid else round(o.relative_humidity_pct),
                    lux=None if invalid else round(o.illuminance_lux),
                    target=obs[r].target_lux,
                    occupied=None if invalid else obs[r].occupancy,
                    level=a.light_level,
                    fan=a.fan_on,
                    want=power(requests[r]),
                    power=power(a),
                    manual=r in manual,
                    remaining=max(0, self.manual[r][1] - self.t - 1)
                    if r in self.manual
                    else (end - self.t - 1 if r in manual else 0),
                    reason=FAULTS.get(local, reason),
                    fault=local,
                    decision=d.reason_code,
                    policy_reason=hints[r].reason_code,
                )
            )
        self.t += 1
        self.prepare()
        return dict(
            t=self.t,
            demand=demand,
            load=load,
            rooms=rows,
            conflict=conflict,
            fault=fault,
            rewards=rewards,
        )

    def metrics(self):
        return dict(
            **self.env.metrics()["total"],
            peak=self.peak,
            duplicates=self.duplicates,
            conflicts=self.conflicts,
            manual_room_steps=self.manual_steps,
            manual_rate=self.manual_steps / (2 * self.t) if self.t else None,
            rejection_rate=self.rejects / (2 * self.t) if self.t else None,
            rejected=self.rejects,
            adjusted=self.interventions,
            candidates=2 * self.t,
            reward=round(self.reward, 3),
            steps=self.t,
        )
