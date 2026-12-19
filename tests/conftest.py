import pytest


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.app.services.history.DB", tmp_path / "lab.db")
