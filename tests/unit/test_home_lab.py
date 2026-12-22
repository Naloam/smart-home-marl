from itertools import product

from algorithms.adaptive import OverBudget, candidates, plan
from algorithms.fairness import feedback, service
from algorithms.home_lab import compare
from algorithms.shift import schedule
from simulator.home import Action, Home, example, template


def test_spare_budget_still_optimizes_second_objective():
    h = template(2)
    h.policy, h.budget = "fair", 6
    a, b = h.rooms
    a.light_w, a.temp, a.area, a.target, a.ambient = 1, 25, 100, 600, 0
    a.previous = Action(level=3, fan=False)
    b.temp, b.ambient = 25, 149
    b.previous = Action(level=0, fan=False)
    result = plan(h)
    assert result["demand"] == 6 and result["load"] == 3
    assert result["results"][1]["action"].level == 0


def test_initial_switch_cost_matches_explicit_off():
    h = template(2)
    h.policy, h.budget = "fair", 3
    h.rooms[0].light_w = 0
    b = h.rooms[1]
    b.temp, b.ambient = 25, 149
    initial = plan(h)
    b.previous = Action(level=0, fan=False)
    assert initial == plan(h) and initial["load"] == 0


def test_exact_floor_vs_exhaustive():
    h = template(2)
    h.policy = "fair"
    for h.budget in range(1, 32):
        result = plan(h)
        best = max(
            min(service(r, a, False) for r, a in zip(h.rooms, pair, strict=True))
            for pair in product(*(candidates(r) for r in h.rooms))
            if sum(r.watts(a) for r, a in zip(h.rooms, pair, strict=True)) <= h.budget
        )
        assert min(row["service"] for row in result["results"]) == best
        assert result["load"] <= h.budget


def test_credit_changes_only_on_steps_and_can_break_a_tie():
    rooms = [example("客厅", str(i), i) for i in range(2)]
    for r in rooms:
        r.temp, r.ambient, r.light_w = 31, 0, 0
    h = Home(rooms=rooms, budget=5, policy="fair")
    first = plan(h)
    feedback(h, first, False)
    assert [r.deficit for r in h.rooms] == [0, 0]
    feedback(h, first, True)
    assert sorted(r.deficit for r in h.rooms) == [0, 1]
    assert first["results"][0]["action"] != plan(h)["results"][0]["action"]
    h.scene = "离家"
    feedback(h, plan(h), True)
    assert [r.deficit for r in h.rooms] == [0, 0]


def test_no_mutation_and_matched_recovery():
    h = template(6)
    saved = h.model_dump()
    data = compare(h, 30, 5, True)
    assert h.model_dump() == saved
    assert data["before"] == 48 and data["after"] == 53
    runs = data["runs"]
    assert runs["fair"]["worst"] > runs["rule"]["worst"]
    for r in runs.values():
        assert len(r["trace"]) == 30
        assert max(r["trace"][10:20]) <= 24
        assert max(r["trace"]) <= 48
        assert r["wh"] == round(sum(r["trace"]) / 60, 4)
    assert compare(h, 3, 0)["before"] == data["before"]


def test_manual_and_sleep_constraints():
    h = template(6)
    h.policy = "fair"
    h.scene = "睡眠"
    h.rooms[0].manual = Action(level=3, fan=True)
    out = plan(h)
    assert out["results"][0]["action"] == h.rooms[0].manual
    assert all(not row["action"].level for row in out["results"][1:])
    h.budget = 16
    try:
        plan(h)
    except OverBudget:
        return
    raise AssertionError("locked load must not be silently reduced")


def test_empty_service_and_zero_service():
    h = template(1)
    h.scene = "离家"
    run = compare(h, 3)["runs"]["fair"]
    assert run["jain"] is None and run["worst"] is None
    h.scene = "日常"
    h.budget = 1
    h.rooms[0].temp = 32
    run = compare(h, 3)["runs"]["fair"]
    assert run["jain"] is None and run["worst"] == 0


def test_shift_costs_energy_and_deadline():
    assert schedule(cap=1000)["best"] is None
    assert schedule()["best"]["cost"] == 2.45
    assert schedule()["first"]["cost"] == 3.5
    for deadline in (4, 6, 12, 26):
        for valley in (0, 30, 100):
            data = schedule(3000, deadline, 81, valley)
            best = data["best"]
            if best is None:
                assert not data["choices"]
                continue
            assert best["cost"] <= data["first"]["cost"]
            assert best["heat"] + 2 <= deadline
            assert best["wash"] + 3 <= 26
            assert best["peak"] <= 3000
            assert sum(best["load"]) - sum(data["base"]) == 7000
