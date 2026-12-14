"""The password for the admin page.

Reading leaflets, offers and prices is open to everyone who can reach the
server. Everything below /api/admin needs the password from
FESCHTGSPORT_ADMIN_PASSWORD; without one, the admin page stays switched off.

The login is a signed cookie that lasts 30 days. Its key is made from a random
file next to the database and the password, so it survives a restart and ends
when the password changes.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Request, Response

COOKIE = "feschtgsport_admin"
HEADER = "x-feschtgsport"  # other sites can't send it, which keeps them from pressing buttons here
LIFETIME = 30 * 86400
MAX_FAILURES = 10
FAILURE_WINDOW = 15 * 60


def _random_key(folder: Path) -> bytes:
    """The random half of the signing key, created on first use, readable by the app only."""
    path = folder / "session.key"
    try:
        return path.read_bytes()
    except FileNotFoundError:
        folder.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as file:
        file.write(key)
    return key


class Auth:
    """Checks the password, hands out the cookie and slows down guessing."""

    def __init__(self, password: Optional[str], folder: Path):
        """Takes the admin password; without one nobody can log in.

        The key for the login cookies depends on the password, so a new password ends
        all logins. Its random part lies in ``folder``.
        """
        self._password = (password or "").encode()
        self._key = hashlib.sha256(_random_key(folder) + self._password).digest() if self._password else b""
        self._failures: dict[str, list[float]] = {}

    @property
    def enabled(self) -> bool:
        """Whether a password is set at all."""
        return bool(self._password)

    def _sign(self, expires: str) -> str:
        """The signature of a cookie that ends at `expires`."""
        return hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()

    def signed_in(self, request: Request) -> bool:
        """Whether the request carries a valid, unexpired cookie."""
        expires, _, signature = request.cookies.get(COOKIE, "").partition(".")
        if not self.enabled or not expires.isascii() or not expires.isdigit():
            return False
        return hmac.compare_digest(signature.encode(), self._sign(expires).encode()) and int(expires) > time.time()

    def sign_in(self, password: str, request: Request, response: Response) -> None:
        """Sets the cookie for the right password. Ten wrong ones lock the address out for 15 minutes."""
        if not self.enabled:
            raise HTTPException(503, "admin_disabled")
        address = request.client.host if request.client else ""
        now = time.monotonic()
        recent = [moment for moment in self._failures.get(address, []) if now - moment < FAILURE_WINDOW]
        if len(recent) >= MAX_FAILURES:
            raise HTTPException(429, "too_many_attempts")
        if not hmac.compare_digest(password.encode(), self._password):
            self._failures[address] = [*recent, now]
            raise HTTPException(401, "wrong_password")
        self._failures.pop(address, None)
        expires = str(int(time.time()) + LIFETIME)
        response.set_cookie(
            COOKIE,
            f"{expires}.{self._sign(expires)}",
            max_age=LIFETIME,
            path="/api",
            httponly=True,
            samesite="strict",
            secure=request.url.scheme == "https",
        )

    def require(self, request: Request) -> None:
        """Dependency of every admin endpoint: signed in, and for changes sent by our own page."""
        if not self.enabled:
            raise HTTPException(503, "admin_disabled")
        if not self.signed_in(request):
            raise HTTPException(401, "sign_in_required")
        require_header(request)


def require_header(request: Request) -> None:
    """Refuses a change that does not come from our own page (cross-site request forgery)."""
    if request.method not in ("GET", "HEAD") and not request.headers.get(HEADER):
        raise HTTPException(403, "header_missing")
