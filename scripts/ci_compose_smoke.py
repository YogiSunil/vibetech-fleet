from __future__ import annotations

import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
FIXTURE = ROOT / "backend" / "tests" / "seed_browser_fixture.py"
PROJECT_PREFIX = "vibetech-ci-"
BACKEND_SUITES = (
    "rate-calculator",
    "dashboard",
    "customer-fleet",
    "loads",
    "invoices",
    "expenses",
    "settings",
)


def redact(value: str, secrets_to_redact: tuple[str, ...]) -> str:
    for secret in secrets_to_redact:
        if secret:
            value = value.replace(secret, "[REDACTED]")
    return re.sub(
        r"(?i)(postgresql\+psycopg://[^:/@\s]+:)[^@\s]+(@)",
        r"\1[REDACTED]\2",
        value,
    )


def available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def http_status(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=5) as response:
            return response.status, response.read(4096).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read(4096).decode("utf-8", "replace")


class ComposeRun:
    def __init__(self) -> None:
        self.project = f"{PROJECT_PREFIX}{secrets.token_hex(6)}"
        self.database_password = secrets.token_hex(24)
        self.user_password = secrets.token_hex(24)
        self.jwt_secret = secrets.token_hex(32)
        self.browser_password = secrets.token_urlsafe(24)
        self.backend_port = available_port()
        self.frontend_port = available_port()
        while self.frontend_port == self.backend_port:
            self.frontend_port = available_port()
        self.secrets_to_redact = (
            self.database_password,
            self.user_password,
            self.jwt_secret,
            self.browser_password,
        )
        self.env_file: Path | None = None
        self.compose_env = os.environ.copy()
        self.started = False

    def create_env_file(self) -> None:
        handle, name = tempfile.mkstemp(
            prefix="vibetech-ci-",
            suffix=".env",
            text=True,
        )
        self.env_file = Path(name)
        allowed_origin = f"http://127.0.0.1:{self.frontend_port}"
        database_url = (
            "postgresql+psycopg://ci_fleet:"
            f"{self.user_password}@db:5432/vibetech_fleet_ci"
        )
        values = {
            "APP_NAME": "VibeTech Fleet CI",
            "APP_ENV": "testing",
            "ALLOWED_ORIGINS": allowed_origin,
            "POSTGRES_DB": "vibetech_fleet_ci",
            "POSTGRES_USER": "ci_fleet_admin",
            "POSTGRES_PASSWORD": self.database_password,
            "DATABASE_URL": database_url,
            "JWT_SECRET_KEY": self.jwt_secret,
            "BACKEND_HOST_PORT": str(self.backend_port),
            "FRONTEND_HOST_PORT": str(self.frontend_port),
        }
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            for key, value in values.items():
                file.write(f"{key}={value}\n")
        self.env_file.chmod(0o600)
        self.compose_env["APP_ENV_FILE"] = str(self.env_file)

    def command(
        self,
        args: list[str],
        *,
        input_text: str | None = None,
        check: bool = True,
        timeout: int = 900,
    ) -> str:
        result = subprocess.run(
            args,
            cwd=ROOT,
            env=self.compose_env,
            input=input_text,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        output = result.stdout or ""
        if check and result.returncode:
            rendered = redact(output[-12000:], self.secrets_to_redact)
            raise RuntimeError(
                f"Command failed with exit code {result.returncode}: "
                f"{' '.join(args[:5])}\n{rendered}"
            )
        return output

    def compose(
        self,
        *args: str,
        input_text: str | None = None,
        check: bool = True,
        timeout: int = 900,
    ) -> str:
        if self.env_file is None:
            raise RuntimeError("The temporary Compose environment is unavailable.")
        return self.command(
            [
                "docker",
                "compose",
                "--project-name",
                self.project,
                "--env-file",
                str(self.env_file),
                *args,
            ],
            input_text=input_text,
            check=check,
            timeout=timeout,
        )

    def wait_healthy(self, service: str, timeout: int = 150) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            container_id = self.compose("ps", "-q", service, check=False).strip()
            if container_id:
                status = self.command(
                    [
                        "docker",
                        "inspect",
                        "--format",
                        "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
                        container_id,
                    ],
                    check=False,
                    timeout=30,
                ).strip()
                if status == "healthy":
                    return
                if status == "unhealthy" or status == "exited":
                    break
            time.sleep(2)
        raise RuntimeError(f"Compose service {service} did not become healthy.")

    def provision_database_role(self) -> None:
        sql = (
            "CREATE ROLE ci_fleet LOGIN "
            f"PASSWORD '{self.user_password}' "
            "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;\n"
            "ALTER DATABASE vibetech_fleet_ci OWNER TO ci_fleet;\n"
        )
        self.compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "ci_fleet_admin",
            "-d",
            "vibetech_fleet_ci",
            input_text=sql,
        )
        print("Created the isolated non-superuser browser-test role.")

    def verify_application(self) -> None:
        backend_url = f"http://127.0.0.1:{self.backend_port}"
        frontend_url = f"http://127.0.0.1:{self.frontend_port}"
        for path in ("/health", "/ready"):
            status, _ = http_status(f"{backend_url}{path}")
            if status != 200:
                raise RuntimeError(f"Backend {path} returned HTTP {status}.")

        status, body = http_status(f"{frontend_url}/frontend-health")
        if status != 200 or "healthy" not in body.lower():
            raise RuntimeError("Frontend health endpoint did not return healthy.")

        status, _ = http_status(f"{frontend_url}/api/v1/invoices")
        if status != 401:
            raise RuntimeError(
                f"Frontend API proxy returned HTTP {status}; expected 401."
            )
        print("Backend health/readiness and frontend health/API proxy passed.")

        self.compose(
            "exec",
            "-T",
            "backend",
            "python",
            "-c",
            (
                "from app.services.invoice_pdf_service import render_invoice_pdf; "
                "assert callable(render_invoice_pdf)"
            ),
        )
        print("Backend invoice PDF module import passed.")

    def verify_migrations(self) -> None:
        self.compose("exec", "-T", "backend", "alembic", "upgrade", "head")
        heads = self.compose("exec", "-T", "backend", "alembic", "heads")
        revisions = re.findall(r"^([0-9a-f]{8,}) \(head\)$", heads, re.MULTILINE)
        if len(revisions) != 1:
            raise RuntimeError("Expected exactly one Alembic head.")
        current = self.compose("exec", "-T", "backend", "alembic", "current")
        if revisions[0] not in current:
            raise RuntimeError("Alembic current does not match the migration head.")
        self.compose("exec", "-T", "backend", "alembic", "check")
        print("Alembic upgrade, current head, and schema check passed.")

    def seed_fixtures(self) -> None:
        self.compose(
            "exec",
            "-T",
            "-e",
            f"BROWSER_PASSWORD={self.browser_password}",
            "backend",
            "python",
            "-",
            input_text=FIXTURE.read_text(encoding="utf-8"),
        )

    def run_browser_suite(self, suite: str, browser_env: dict[str, str]) -> None:
        if suite != BACKEND_SUITES[0]:
            self.compose("restart", "backend")
            self.wait_healthy("backend")

        result = subprocess.run(
            f"npm run test:browser -- {suite}.spec.ts",
            cwd=FRONTEND,
            env=browser_env,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            check=False,
        )
        output = redact(result.stdout or "", self.secrets_to_redact)
        print(output, end="" if output.endswith("\n") else "\n")
        if result.returncode:
            raise RuntimeError(
                f"Playwright suite {suite} failed with exit code {result.returncode}."
            )

    def run_group(
        self,
        suites: tuple[str, ...],
        *,
        build: bool,
    ) -> None:
        self.started = True
        self.compose("up", "-d", "db")
        self.wait_healthy("db")
        self.provision_database_role()

        if build:
            self.compose("build", "backend", "frontend", timeout=1800)
            print("Backend and frontend Docker images built.")

        self.compose("up", "-d", "backend", "frontend")
        for service in ("db", "backend", "frontend"):
            self.wait_healthy(service)
        self.verify_migrations()
        self.verify_application()
        self.seed_fixtures()

        browser_env = os.environ.copy()
        browser_env.update(
            {
                "E2E_BASE_URL": f"http://127.0.0.1:{self.frontend_port}",
                "E2E_ADMIN_EMAIL": "admin@example.com",
                "E2E_EMPLOYEE_EMAIL": "employee@example.com",
                "E2E_TEST_PASSWORD": self.browser_password,
            }
        )
        browser_env.pop("E2E_SCREENSHOTS", None)
        if os.name == "nt":
            chrome_paths = (
                Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            )
            for chrome_path in chrome_paths:
                if chrome_path.is_file():
                    browser_env["CHROME_PATH"] = str(chrome_path)
                    break

        for suite in suites:
            self.run_browser_suite(suite, browser_env)
        self.compose("down", "--volumes", "--remove-orphans")
        self.started = False

    def diagnostics(self) -> None:
        if not self.started:
            return
        output = self.compose(
            "logs",
            "--no-color",
            "--tail",
            "80",
            check=False,
            timeout=60,
        )
        interesting = [
            line
            for line in redact(output, self.secrets_to_redact).splitlines()
            if re.search(r"ERROR|Traceback|Exception|failed|CRITICAL", line, re.I)
        ]
        if interesting:
            print(
                "Sanitized disposable-stack diagnostics:\n"
                + "\n".join(interesting[-40:]),
                file=sys.stderr,
            )

    def cleanup(self) -> None:
        if self.started and self.project.startswith(PROJECT_PREFIX):
            output = self.compose(
                "down",
                "--volumes",
                "--remove-orphans",
                check=True,
                timeout=120,
            )
            if output:
                print(redact(output, self.secrets_to_redact))
            self.started = False
        if self.env_file is not None:
            self.env_file.unlink(missing_ok=True)


def main() -> int:
    run = ComposeRun()
    failure: str | None = None
    try:
        if not run.project.startswith(PROJECT_PREFIX):
            raise RuntimeError("Unexpected disposable Compose project name.")
        run.create_env_file()
        run.compose("config", "--quiet")
        run.run_group(BACKEND_SUITES, build=True)
        run.run_group(("final-integration",), build=False)
        print(
            "Isolated Docker Compose smoke checks and all eight browser suites passed."
        )
    except Exception as error:
        failure = redact(str(error), run.secrets_to_redact)
        run.diagnostics()
    finally:
        try:
            run.cleanup()
        except Exception as error:
            cleanup_error = redact(str(error), run.secrets_to_redact)
            failure = (
                f"{failure}\nCleanup failed: {cleanup_error}"
                if failure
                else cleanup_error
            )

    if failure:
        print(f"CI Compose smoke failed:\n{failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
