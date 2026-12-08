
import pytest

from fastapi import HTTPException

from app.core.rate_limit import LoginRateLimiter


def test_email_limit_is_enforced():
    limiter = LoginRateLimiter(email_limit=5)

    for _ in range(5):
        limiter.check(
            "192.0.2.1",
            "test@example.com",
        )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.1",
            "test@example.com",
        )

    assert exc.value.status_code == 429


def test_ip_limit_is_enforced():
    limiter = LoginRateLimiter(ip_limit=10)

    for i in range(10):
        limiter.check(
            "192.0.2.1",
            f"user{i}@example.com",
        )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.1",
            "another@example.com",
        )

    assert exc.value.status_code == 429


def test_email_normalization():
    limiter = LoginRateLimiter(email_limit=1)

    limiter.check(
        "192.0.2.1",
        "test@example.com",
    )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.2",
            "TEST@example.com",
        )

    assert exc.value.status_code == 429


def test_different_users_are_allowed():
    limiter = LoginRateLimiter(email_limit=1)

    limiter.check(
        "192.0.2.1",
        "first@example.com",
    )

    limiter.check(
        "192.0.2.2",
        "second@example.com",
    )


def test_retry_after_header_is_returned():
    limiter = LoginRateLimiter(email_limit=1)

    limiter.check(
        "192.0.2.1",
        "test@example.com",
    )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.1",
            "test@example.com",
        )

    assert exc.value.status_code == 429
    assert exc.value.headers is not None

    retry_after = int(
        exc.value.headers["Retry-After"]
    )

    assert 1 <= retry_after <= 60


def test_rate_limit_expires(monkeypatch):
    current_time = 100.0

    monkeypatch.setattr(
        "app.core.rate_limit.monotonic",
        lambda: current_time,
    )

    limiter = LoginRateLimiter(
        email_limit=1,
        window_seconds=60,
    )

    limiter.check(
        "192.0.2.1",
        "test@example.com",
    )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.1",
            "test@example.com",
        )

    assert exc.value.status_code == 429

    current_time += 61

    limiter.check(
        "192.0.2.1",
        "test@example.com",
    )


def test_storage_limit_is_enforced():
    limiter = LoginRateLimiter(max_keys=2)

    limiter.check(
        "192.0.2.1",
        "first@example.com",
    )

    with pytest.raises(HTTPException) as exc:
        limiter.check(
            "192.0.2.2",
            "second@example.com",
        )

    assert exc.value.status_code == 429
    assert len(limiter.attempts) <= 2


def test_expired_storage_is_reclaimed(monkeypatch):
    current_time = 100.0

    monkeypatch.setattr(
        "app.core.rate_limit.monotonic",
        lambda: current_time,
    )

    limiter = LoginRateLimiter(
        max_keys=2,
        window_seconds=60,
    )

    limiter.check(
        "192.0.2.1",
        "first@example.com",
    )

    current_time += 61

    limiter.check(
        "192.0.2.2",
        "second@example.com",
    )

    assert len(limiter.attempts) == 2
    assert "ip:192.0.2.1" not in limiter.attempts
    assert "email:first@example.com" not in limiter.attempts
