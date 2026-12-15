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
import ipaddress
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
# Through a Cloudflare Tunnel every visitor comes from the tunnel's address, so the lockout goes by
# the visitor's address Cloudflare names; this cap on the tunnel's own address still stops someone
# at home who sends made-up headers.
MAX_FAILURES_PER_PEER = 100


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


def _private(address: str) -> bool:
    """Whether an address is one of the home network or the machine itself (a tunnel runs there)."""
    try:
        return ipaddress.ip_address(address).is_private
    except ValueError:
        return False


def visitor(request: Request) -> str:
    """The address a login attempt counts against: the visitor's own address that Cloudflare names
    when the request comes through a tunnel at home, otherwise the address the request comes from."""
    peer = request.client.host if request.client else ""
    named = request.headers.get("cf-connecting-ip", "").strip()
    if named and _private(peer):
        return named
    return peer


def came_by_https(request: Request) -> bool:
    """Whether the browser used HTTPS, also when a tunnel or proxy passed the request on as HTTP."""
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return request.url.scheme == "https" or forwarded == "https"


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
        """Sets the cookie for the right password. Ten wrong ones lock the visitor out for 15 minutes
        (see `visitor`), a hundred from one address lock out that address."""
        if not self.enabled:
            raise HTTPException(503, "admin_disabled")
        peer = request.client.host if request.client else ""
        keys = [f"visitor:{visitor(request)}", f"peer:{peer}"]
        limits = [MAX_FAILURES, MAX_FAILURES_PER_PEER]
        now = time.monotonic()
        recent = {
            key: [moment for moment in self._failures.get(key, []) if now - moment < FAILURE_WINDOW] for key in keys
        }
        for key, limit in zip(keys, limits, strict=True):
            if len(recent[key]) >= limit:
                raise HTTPException(429, "too_many_attempts")
        if not hmac.compare_digest(password.encode(), self._password):
            for key in keys:
                self._failures[key] = [*recent[key], now]
            raise HTTPException(401, "wrong_password")
        self._failures.pop(keys[0], None)
        expires = str(int(time.time()) + LIFETIME)
        response.set_cookie(
            COOKIE,
            f"{expires}.{self._sign(expires)}",
            max_age=LIFETIME,
            path="/api",
            httponly=True,
            samesite="strict",
            secure=came_by_https(request),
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
