
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request, status


class LoginRateLimiter:

    def __init__(
        self,
        ip_limit: int = 10,
        email_limit: int = 5,
        window_seconds: int = 60,
        max_keys: int = 10000,
        message: str = "Too many login attempts. Try again later.",
    ):
        self.ip_limit = ip_limit
        self.email_limit = email_limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self.message = message

        self.attempts: dict[str, deque[float]] = {}
        self.lock = Lock()

    def check(self, ip_address: str, email: str) -> None:

        keys = [
            (f"ip:{ip_address}", self.ip_limit),
            (f"email:{email.strip().lower()}", self.email_limit),
        ]

        with self.lock:

            now = monotonic()
            cutoff = now - self.window_seconds

            # Remove expired attempts.
            for key in list(self.attempts):
                timestamps = self.attempts[key]

                while timestamps and timestamps[0] <= cutoff:
                    timestamps.popleft()

                if not timestamps:
                    del self.attempts[key]

            # Prevent unbounded memory growth.
            new_keys = sum(
                key not in self.attempts
                for key, _ in keys
            )

            if len(self.attempts) + new_keys > self.max_keys:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=self.message,
                    headers={
                        "Retry-After": str(self.window_seconds)
                    },
                )

            # Check both limits before recording the attempt.
            retry_after = 0

            for key, limit in keys:
                timestamps = self.attempts.get(key)

                if timestamps and len(timestamps) >= limit:
                    retry_after = max(
                        retry_after,
                        ceil(
                            timestamps[0]
                            + self.window_seconds
                            - now
                        ),
                    )

            if retry_after > 0:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=self.message,
                    headers={
                        "Retry-After": str(retry_after)
                    },
                )

            # Record the accepted attempt.
            for key, _ in keys:
                self.attempts.setdefault(
                    key, deque()
                ).append(now)


login_rate_limiter = LoginRateLimiter()


def enforce_login_rate_limit(
    request: Request,
    email: str,
) -> None:

    ip_address = (
        request.client.host
        if request.client
        else "unknown"
    )

    login_rate_limiter.check(ip_address, email)
