import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest


_INTEGRATION_DIR = Path(__file__).parent / "integration"
_configured = False


def pytest_collectstart(collector: pytest.Collector) -> None:
    global _configured
    path = Path(str(collector.path)).resolve()
    if _configured or not path.is_relative_to(_INTEGRATION_DIR.resolve()):
        return

    url = os.environ.get("TEST_DATABASE_URL", "")
    try:
        parsed = urlsplit(url)
        safe = (
            os.environ.get("APP_ENV") == "testing"
            and parsed.scheme == "postgresql+psycopg"
            and parsed.hostname == "fleet-test-db"
            and parsed.port in (None, 5432)
            and parsed.username == "fleet_test"
            and bool(parsed.password)
            and parsed.path == "/vibetech_fleet_test"
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        safe = False
    if not safe:
        raise pytest.UsageError(
            "Integration tests require APP_ENV=testing and an explicit "
            "TEST_DATABASE_URL for fleet_test@fleet-test-db:5432/"
            "vibetech_fleet_test; provision an isolated disposable database."
        )
    if "app.core.config" in sys.modules or "app.db.session" in sys.modules:
        raise pytest.UsageError(
            "Integration test database must be configured before application "
            "settings or the database engine are imported."
        )
    os.environ["DATABASE_URL"] = url
    _configured = True
