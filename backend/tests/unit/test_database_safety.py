import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "target",
    [
        "tests",
        "tests/integration",
        "tests/integration/test_auth_database.py::test_unknown_email_is_rejected",
    ],
)
@pytest.mark.parametrize("unsafe", ["development", "missing", "host", "query"])
def test_integration_guard_rejects_unsafe_config_before_connection(
    target, unsafe, tmp_path
):
    marker = tmp_path / "socket-used"
    (tmp_path / "sitecustomize.py").write_text(
        "import socket\n"
        f"marker = {str(marker)!r}\n"
        "def blocked(*args, **kwargs):\n"
        "    open(marker, 'w').close()\n"
        "    raise RuntimeError('unexpected network connection')\n"
        "socket.socket.connect = blocked\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [str(tmp_path), str(Path(__file__).resolve().parents[2])]
    )
    env["APP_ENV"] = "development" if unsafe == "development" else "testing"
    env["DATABASE_URL"] = "postgresql+psycopg://dev:placeholder@db/development"
    env["JWT_SECRET_KEY"] = "test-only-" + "x" * 40
    env["TEST_DATABASE_URL"] = (
        "postgresql+psycopg://fleet_test:placeholder@fleet-test-db/"
        "vibetech_fleet_test"
    )
    if unsafe == "missing":
        env.pop("TEST_DATABASE_URL")
    elif unsafe == "host":
        env["TEST_DATABASE_URL"] = env["TEST_DATABASE_URL"].replace(
            "fleet-test-db", "db"
        )
    elif unsafe == "query":
        env["TEST_DATABASE_URL"] += "?host=db"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--collect-only", target],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "Integration tests require APP_ENV=testing" in result.stdout + result.stderr
    assert not marker.exists()
