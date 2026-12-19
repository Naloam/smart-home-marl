import pytest

from algorithms.independent_q import IndependentQ
from simulator.episode import Episode


def test_independent_update(tmp_path):
    p = IndependentQ()
    e = Episode("normal_day")
    obs = e.obs
    p.update(obs, {"bedroom": 3}, {"bedroom": 2}, obs, True)
    path = tmp_path / "policy.json"
    p.save(path)
    p = IndependentQ.load(path)
    assert p.act(obs["bedroom"]).fan_on
    assert not p.act(obs["living_room"]).fan_on


def test_mixer(tmp_path):
    torch = pytest.importorskip("torch")
    from algorithms.qmix import Learner, QMix

    p = Learner(0)
    state = torch.randn(12, 2, 7)
    q = torch.randn(12, 2)
    assert (p.mix(q + torch.rand_like(q), state) >= p.mix(q, state) - 1e-6).all()
    path = tmp_path / "policy.pt"
    p.save(path)
    obs = Episode("evening").obs["bedroom"]
    assert QMix.load(path).act(obs) == p.act(obs)
