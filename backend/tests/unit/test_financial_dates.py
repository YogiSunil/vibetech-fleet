from datetime import datetime, timezone

from app.models import Organization
from app.schemas.financial import business_date


def test_business_date_uses_organization_timezone(monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 2, 0, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("app.schemas.financial.datetime", FrozenDateTime)
    assert business_date(Organization(timezone="America/Los_Angeles")).isoformat() == "2026-01-01"
    assert business_date(Organization(timezone="Asia/Tokyo")).isoformat() == "2026-01-02"


def test_invalid_timezone_falls_back_to_utc(monkeypatch, caplog):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 1, 2, 0, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("app.schemas.financial.datetime", FrozenDateTime)
    assert business_date(Organization(timezone="not/a-zone")).isoformat() == "2026-01-02"
    assert "using UTC" in caplog.text
