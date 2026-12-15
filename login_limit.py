from collections.abc import Callable
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException


class LoginRateLimiter:
    def __init__(
        self, limit: int = 5, window: int = 60, clock: Callable[[], float] = monotonic
    ):
        self.limit = limit
        self.window = window
        self.clock = clock
        self.attempts: dict[str, list[float]] = {}
        self.lock = Lock()

    def check(self, ip: str) -> None:
        with self.lock:
            now = self.clock()
            # Удаляем устаревшие попытки, в том числе для других IP.
            for key, times in list(self.attempts.items()):
                recent = [t for t in times if now - t < self.window]
                if recent:
                    self.attempts[key] = recent
                else:
                    del self.attempts[key]

            times = self.attempts.setdefault(ip, [])
            if len(times) >= self.limit:
                retry_after = ceil(self.window - (now - times[0]))
                raise HTTPException(
                    status_code=429,
                    detail="Слишком много попыток входа. Попробуйте позже",
                    headers={"Retry-After": str(retry_after)},
                )
            times.append(now)
