"""Owner authentication: PIN hashing, server-side sessions and brute-force throttling."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from typing import Callable

import config


def hash_pin(pin: str, *, iterations: int = config.PBKDF2_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, stored: str) -> bool:
    """Constant-time check. Always performs a hash so timing does not reveal format errors."""
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            raise ValueError
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        rounds = int(iterations)
    except ValueError:
        hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), b"\0" * 16, config.PBKDF2_ITERATIONS)
        return False
    actual = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(actual, expected)


class SessionManager:
    """In-memory owner sessions with sliding idle expiry and per-IP login lockout."""

    def __init__(
        self,
        *,
        idle_seconds: int = config.SESSION_IDLE_SECONDS,
        max_failures: int = config.LOGIN_MAX_FAILURES,
        lock_seconds: int = config.LOGIN_LOCK_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._idle = idle_seconds
        self._max_failures = max_failures
        self._lock_seconds = lock_seconds
        self._clock = clock
        self._mutex = threading.Lock()
        self._sessions: dict[str, float] = {}
        self._failures: dict[str, tuple[int, float]] = {}

    # --- sessions -----------------------------------------------------
    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._mutex:
            self._purge_locked()
            self._sessions[token] = self._clock() + self._idle
        return token

    def is_owner(self, token: str | None, *, touch: bool = True) -> bool:
        """True while the session is valid. `touch=False` checks without renewing the idle window."""
        if not token:
            return False
        with self._mutex:
            expires = self._sessions.get(token)
            now = self._clock()
            if expires is None or expires <= now:
                self._sessions.pop(token, None)
                return False
            if touch:
                self._sessions[token] = now + self._idle  # sliding expiry
            return True

    def destroy(self, token: str | None) -> None:
        if token:
            with self._mutex:
                self._sessions.pop(token, None)

    def _purge_locked(self) -> None:
        now = self._clock()
        for key in [k for k, exp in self._sessions.items() if exp <= now]:
            del self._sessions[key]
        for key in [k for k, (_, until) in self._failures.items() if until <= now and until != 0.0]:
            del self._failures[key]

    # --- brute-force throttling ----------------------------------------
    def lock_remaining(self, client: str) -> int:
        with self._mutex:
            count, until = self._failures.get(client, (0, 0.0))
            remaining = until - self._clock()
            return int(remaining) + 1 if remaining > 0 else 0

    def register_failure(self, client: str) -> None:
        with self._mutex:
            count, until = self._failures.get(client, (0, 0.0))
            if until and until <= self._clock():
                count = 0  # previous lock expired
            count += 1
            until = self._clock() + self._lock_seconds if count >= self._max_failures else 0.0
            self._failures[client] = (count, until)

    def register_success(self, client: str) -> None:
        with self._mutex:
            self._failures.pop(client, None)
