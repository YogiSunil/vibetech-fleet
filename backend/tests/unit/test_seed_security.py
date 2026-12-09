import pytest

from app.scripts import seed_demo


def test_seed_refuses_production_before_database_access(monkeypatch):
    monkeypatch.setattr(seed_demo.settings, "APP_ENV", "production")
    monkeypatch.setattr(seed_demo, "SessionLocal", lambda: pytest.fail("Database must not be accessed"))
    with pytest.raises(SystemExit, match="only in development"):
        seed_demo.seed_demo()
