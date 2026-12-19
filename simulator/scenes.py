"""场景和成员形成当轮有效配置，原始房间设置可随时恢复。"""

from simulator.home import Home


def resolve(home: Home):
    rooms = [r.model_copy() for r in home.rooms]
    auto = [r for r in rooms if not r.node and not r.manual]
    scene = home.scene
    preferences = {p.id: p for p in home.members}
    if scene == "离家":
        for r in auto:
            r.occupied = False
    elif scene != "日常" and auto:
        kinds = {"回家": "客厅", "阅读": "书房", "观影": "客厅", "睡眠": "卧室"}
        focus = next((r for r in auto if r.kind == kinds[scene]), auto[0])
        for r in auto:
            r.occupied = r is focus or (scene == "睡眠" and r.kind == "卧室")
            if r.occupied:
                if scene == "阅读":
                    r.target = max(r.target, 450)
                    r.priority = 5
                elif scene == "睡眠":
                    r.target = 30
                elif scene == "观影":
                    r.target = 60
    for r in auto:
        if r.member and r.occupied:
            pref = preferences[r.member]
            r.target = max(30, min(600, r.target + pref.lux_bias))
            r.threshold = max(16, min(35, r.threshold + pref.heat_bias))
    return home.model_copy(update={"rooms": rooms})
