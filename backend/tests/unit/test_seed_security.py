import pytest

from app.scripts import seed_demo
from app.scripts import bootstrap_admin


def test_seed_refuses_production_before_database_access(monkeypatch):
    monkeypatch.setattr(seed_demo.settings, "APP_ENV", "production")
    monkeypatch.setattr(seed_demo, "SessionLocal", lambda: pytest.fail("Database must not be accessed"))
    with pytest.raises(SystemExit, match="only in development"):
        seed_demo.seed_demo()


def test_bootstrap_refuses_nonproduction_before_database_access(monkeypatch):
    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "development")
    monkeypatch.setattr(bootstrap_admin, "SessionLocal", lambda: pytest.fail("Database must not be accessed"))
    with pytest.raises(SystemExit, match="requires APP_ENV=production"):
        bootstrap_admin.bootstrap_admin()


def test_bootstrap_creates_admin_only_in_empty_database(monkeypatch):
    from unittest.mock import MagicMock

    from app.models import Organization, User

    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "production")
    answers = iter(["Fleet", "Jane", "Doe", "JANE@example.com"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(bootstrap_admin, "getpass", lambda _: "a-secure-password")
    db = MagicMock()
    db.scalar.return_value = None
    db.__enter__.return_value = db
    monkeypatch.setattr(bootstrap_admin, "SessionLocal", lambda: db)
    monkeypatch.setattr(bootstrap_admin, "hash_password", lambda _: "hashed")
    bootstrap_admin.bootstrap_admin()
    objects = [call.args[0] for call in db.add.call_args_list]
    assert isinstance(objects[0], Organization)
    assert isinstance(objects[1], User)
    assert objects[1].email == "jane@example.com"
    assert objects[1].password_hash == "hashed"
    assert objects[1].role == "admin"
    db.commit.assert_called_once()


def test_bootstrap_refuses_existing_data(monkeypatch):
    from unittest.mock import MagicMock

    monkeypatch.setattr(bootstrap_admin.settings, "APP_ENV", "production")
    answers = iter(["Fleet", "Jane", "Doe", "jane@example.com"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(bootstrap_admin, "getpass", lambda _: "a-secure-password")
    db = MagicMock()
    db.scalar.return_value = "existing"
    db.__enter__.return_value = db
    monkeypatch.setattr(bootstrap_admin, "SessionLocal", lambda: db)
    with pytest.raises(SystemExit, match="Database is not empty"):
        bootstrap_admin.bootstrap_admin()
    db.add.assert_not_called()
    db.commit.assert_not_called()
