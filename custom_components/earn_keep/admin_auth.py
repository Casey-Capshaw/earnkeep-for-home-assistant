# EarnKeep - admin sessions
#
# The admin PIN never leaves the server, and is stored only as a salted
# PBKDF2 hash. A correct PIN earns a short-lived random token that the panel
# sends with every admin command; wrong guesses are throttled so a 4-digit PIN
# can't be brute-forced through the API.
#
# Deliberately free of Home Assistant imports so it can be unit-tested
# without HA installed (see tests/test_admin_auth.py).

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Callable

SESSION_TTL = 30 * 60  # seconds; sliding — every admin command renews it
MAX_SESSIONS = 16
FREE_TRIES = 5  # wrong PINs allowed before throttling starts
LOCKOUT_BASE = 30  # seconds; doubles with each further wrong PIN
LOCKOUT_MAX = 15 * 60


DEFAULT_PIN = "1234"  # used only when setup gave no PIN; the panel warns
PIN_HASH_SCHEME = "pbkdf2_sha256"
PIN_HASH_ITERATIONS = 120_000


def hash_pin(pin: str, *, iterations: int = PIN_HASH_ITERATIONS) -> str:
    """Hash a PIN with a fresh random salt.

    Returns ``pbkdf2_sha256$<iterations>$<salt hex>$<hash hex>``.
    """
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations)
    return f"{PIN_HASH_SCHEME}${iterations}${salt.hex()}${digest.hex()}"


def is_pin_hash(value: object) -> bool:
    """True if `value` looks like a hash from hash_pin()."""
    return isinstance(value, str) and value.startswith(PIN_HASH_SCHEME + "$") and value.count("$") == 3


def pin_matches(entered: str, stored_hash: str) -> bool:
    """Check a PIN against a stored hash, comparing in constant time."""
    try:
        scheme, iterations, salt_hex, digest_hex = stored_hash.split("$")
        if scheme != PIN_HASH_SCHEME:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        rounds = int(iterations)
    except (AttributeError, ValueError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", entered.encode(), salt, rounds)
    return hmac.compare_digest(actual, expected)


class AdminSessions:
    """Issues, checks and expires admin tokens; throttles wrong PINs."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._tokens: dict[str, float] = {}  # token -> expiry
        self._failures = 0
        self._locked_until = 0.0

    # --- PIN attempts -------------------------------------------------

    def retry_after(self) -> float:
        """Seconds until another PIN attempt is allowed (0 = now)."""
        return max(0.0, self._locked_until - self._clock())

    def attempt(self, entered: str, stored_hash: str) -> str | None:
        """Check a PIN against its stored hash.

        Returns a new token, or None if wrong or throttled.
        """
        if self.retry_after() > 0:
            return None
        return self.record(pin_matches(entered, stored_hash))

    def record(self, correct: bool) -> str | None:
        """Count one PIN attempt whose result is already known.

        For callers that check the hash off the event loop. They must check
        retry_after() first and serialise attempts, as attempt() does.
        """
        if correct:
            self._failures = 0
            self._locked_until = 0.0
            return self._issue()
        self._failures += 1
        if self._failures >= FREE_TRIES:
            extra = self._failures - FREE_TRIES
            self._locked_until = self._clock() + min(LOCKOUT_MAX, LOCKOUT_BASE * 2**extra)
        return None

    # --- tokens -------------------------------------------------------

    def _issue(self) -> str:
        self._prune()
        if len(self._tokens) >= MAX_SESSIONS:
            oldest = min(self._tokens, key=self._tokens.get)
            del self._tokens[oldest]
        token = secrets.token_urlsafe(24)
        self._tokens[token] = self._clock() + SESSION_TTL
        return token

    def check(self, token: str | None) -> bool:
        """True if the token is live; renews it."""
        if not token:
            return False
        self._prune()
        for known in self._tokens:
            if hmac.compare_digest(known, token):
                self._tokens[known] = self._clock() + SESSION_TTL
                return True
        return False

    def revoke(self, token: str | None) -> None:
        if token:
            self._tokens.pop(token, None)

    def revoke_others(self, keep: str | None) -> None:
        """Log out every session except `keep` (after the PIN changes)."""
        expiry = self._tokens.get(keep) if keep else None
        self._tokens.clear()
        if keep and expiry is not None:
            self._tokens[keep] = expiry

    def revoke_all(self) -> None:
        """Log every session out (e.g. after the PIN changes)."""
        self._tokens.clear()

    def _prune(self) -> None:
        now = self._clock()
        for t in [t for t, exp in self._tokens.items() if exp <= now]:
            del self._tokens[t]
