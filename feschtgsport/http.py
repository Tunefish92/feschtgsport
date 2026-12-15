"""One HTTP client for every source: retries, waiting out rate limits, a
polite gap between calls to the same host, and browser TLS impersonation
(curl_cffi) for the APIs that check it."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import time
from contextvars import ContextVar
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)

# What the chains' shop APIs are built to answer: a mobile browser.
USER_AGENT = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Mobile Safari/537.36"
)
BROWSER_HEADERS = {"user-agent": USER_AGENT, "accept-language": "de-AT,de;q=0.9,en;q=0.7"}

RETRYABLE = {500, 502, 503, 504}
MAX_RETRIES = 3
MAX_WAIT = 120.0  # longest Retry-After we sit out; collecting is not interactive

# Minimum seconds between two requests to one host. dm's search allows about
# seven calls a minute, SPAR locks out bursts; the rest get a short gap.
HOST_GAP = {
    "product-search.services.dmtech.com": 10.0,
    "api-scp.spar-ics.com": 0.6,
    "search-spar.spar-ics.com": 0.6,
    "api.marktguru.at": 0.4,
    "www.mueller.at": 2.5,
}
DEFAULT_GAP = 0.15
# Hosts that lock a client out for a while after a burst: a "busy" answer without
# Retry-After waits at least this long (times the attempt) before the next try.
HOST_COOLDOWN = {
    "api-scp.spar-ics.com": 30.0,
    "www.mueller.at": 30.0,
}

# How many requests the current source has sent. Sources share one client and
# run side by side, so the client's own total can't tell them apart.
source_requests: ContextVar[Optional[list[int]]] = ContextVar("source_requests", default=None)


class SourceError(Exception):
    """A chain's API failed in a way retrying does not fix."""

    def __init__(self, message: str, status: Optional[int] = None):
        """Keeps the HTTP status next to the message, or None when there was no answer."""
        super().__init__(message)
        self.status = status


class Http:
    """The one HTTP client all sources share.

    It asks each host one request at a time with a gap in between, tries again after
    errors that pass, and counts the requests.
    """

    def __init__(self, transport: Optional[httpx.AsyncBaseTransport] = None, timeout: float = 30.0):
        """Opens the client; tests pass a transport with prepared answers, which also turns all waiting off."""
        http2 = transport is None and importlib.util.find_spec("h2") is not None
        self._mocked = transport is not None
        self.client = httpx.AsyncClient(
            http2=http2, timeout=timeout, follow_redirects=True, headers=BROWSER_HEADERS, transport=transport
        )
        self._curl = None
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}
        self.requests = 0

    async def close(self) -> None:
        """Closes the connections of both clients."""
        await self.client.aclose()
        if self._curl:
            await self._curl.close()

    async def __aenter__(self) -> "Http":
        """Returns the client itself, for ``async with``."""
        return self

    async def __aexit__(self, *exc) -> None:
        """Closes the client at the end of ``async with``."""
        await self.close()

    # ------------------------------------------------------------------
    async def get_json(
        self,
        url: str,
        *,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
        ok: tuple[int, ...] = (),
        impersonate: bool = False,
    ) -> Any:
        """GET and decode JSON. Statuses in `ok` come back as None ("nothing here")."""
        text = await self.get_text(
            url,
            params=params,
            headers={"accept": "application/json", **(headers or {})},
            ok=ok,
            impersonate=impersonate,
        )
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError as exc:
            raise SourceError(f"{_host(url)} answered with something that is not JSON") from exc

    async def get_text(
        self,
        url: str,
        *,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
        ok: tuple[int, ...] = (),
        impersonate: bool = False,
    ) -> Optional[str]:
        """Fetches a page as text, waiting for the host's gap and trying again when it is busy.

        Status codes listed in ``ok`` give None instead of a SourceError. ``impersonate``
        sends the request with a browser's TLS fingerprint where curl_cffi is installed.
        """
        host = _host(url)
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:  # one request at a time per host, with a gap
            for attempt in range(MAX_RETRIES + 1):
                await self._pace(host)
                try:
                    status, body, retry_after = await self._send(url, params, headers, impersonate)
                except (httpx.TransportError, OSError) as exc:
                    if attempt == MAX_RETRIES:
                        raise SourceError(f"could not reach {host} ({type(exc).__name__})") from exc
                    await self._wait(1.5 * (attempt + 1))
                    continue
                if status in ok:
                    return None
                if status == 429 or status in RETRYABLE:
                    # without a Retry-After, a host with a long gap also needs longer to forgive
                    wait = (
                        max(2.0 * (2**attempt), 3 * HOST_GAP.get(host, 0), HOST_COOLDOWN.get(host, 0) * (attempt + 1))
                        if retry_after is None
                        else retry_after
                    )
                    if attempt == MAX_RETRIES or wait > MAX_WAIT:
                        raise SourceError(f"{host} answered HTTP {status}", status)
                    log.info("%s: HTTP %s, waiting %.0fs", host, status, wait)
                    await self._wait(wait)
                    continue
                if status >= 400:
                    raise SourceError(f"{host} rejected the request (HTTP {status}): {body[:200]!r}", status)
                return body
        return None  # pragma: no cover

    async def exists(self, url: str, *, headers: Optional[dict] = None) -> bool:
        """HEAD a URL: True for 2xx (used to count leaflet page images)."""
        host = _host(url)
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            await self._pace(host)
            try:
                r = await self.client.head(url, headers=headers)
            except (httpx.TransportError, OSError):
                return False
            if r.status_code == 405:  # some servers refuse HEAD
                r = await self.client.get(url, headers={**(headers or {}), "range": "bytes=0-0"})
            return 200 <= r.status_code < 300

    # ------------------------------------------------------------------
    async def _wait(self, seconds: float) -> None:
        """Pauses before another try; does nothing in tests."""
        if not self._mocked:  # tests run against a fake transport and need not wait
            await asyncio.sleep(seconds)

    async def _pace(self, host: str) -> None:
        """Waits until the host's gap since the last request is over, and counts the request."""
        gap = HOST_GAP.get(host, DEFAULT_GAP)
        wait = gap - (time.monotonic() - self._last.get(host, 0.0))
        if wait > 0 and not self._mocked:
            await asyncio.sleep(wait)
        self._last[host] = time.monotonic()
        self.requests += 1
        counter = source_requests.get()
        if counter is not None:
            counter[0] += 1

    async def _send(self, url, params, headers, impersonate) -> tuple[int, str, Optional[float]]:
        """Sends one request and returns status, text and the seconds the server asks to wait."""
        if impersonate and not self._mocked:
            curl = self._curl_session()
            if curl is not None:
                r = await curl.get(url, params=params, headers=headers, timeout=30)
                return r.status_code, r.text, _retry_after(r.headers.get("retry-after"))
        r = await self.client.get(url, params=params, headers=headers)
        return r.status_code, r.text, _retry_after(r.headers.get("retry-after"))

    def _curl_session(self):
        """The curl_cffi session, opened on first use, or None when the package is missing."""
        if self._curl is None:
            try:
                from curl_cffi.requests import AsyncSession
            except ImportError:
                log.warning("curl_cffi is not installed; some APIs may refuse plain httpx requests")
                self._curl = False
                return None
            self._curl = AsyncSession(impersonate="chrome")
        return self._curl or None


def _host(url: str) -> str:
    """The host a URL belongs to, as the key for gaps and locks."""
    return urlsplit(url).hostname or url


def _retry_after(value: Optional[str]) -> Optional[float]:
    """The seconds of a Retry-After header; None when it is missing or a date."""
    try:
        return float(value) if value else None
    except ValueError:
        return None
