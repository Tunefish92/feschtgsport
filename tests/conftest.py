"""A fake internet: every test registers the answers its source should get,
keyed by host + path prefix, and checks what was asked."""

from __future__ import annotations

import json
import os
from typing import Any, Callable

import httpx
import pytest

from feschtgsport.http import Http
from feschtgsport.sources import Context


class Router:
    def __init__(self) -> None:
        self.routes: list[tuple[str, Any]] = []
        self.calls: list[httpx.Request] = []

    def on(self, prefix: str, answer: Any) -> "Router":
        """`answer` is JSON-able data, a str (sent as text), an int (a bare
        status), a list of those (one per call, the last repeating) or a
        function(request) returning one of those."""
        self.routes.insert(0, (prefix, answer))
        return self

    def sent(self, prefix: str) -> list[httpx.Request]:
        return [r for r in self.calls if (r.url.host + r.url.path).startswith(prefix)]

    def params(self, prefix: str) -> list[dict]:
        return [dict(r.url.params) for r in self.sent(prefix)]

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        key = request.url.host + request.url.path
        for prefix, answer in self.routes:
            if key.startswith(prefix):
                if isinstance(answer, list) and answer and getattr(answer, "_sequence", False):
                    answer = answer.pop(0) if len(answer) > 1 else answer[0]
                if callable(answer):
                    answer = answer(request)
                if isinstance(answer, httpx.Response):
                    return answer
                if isinstance(answer, int):
                    return httpx.Response(answer, text="")
                if isinstance(answer, str):
                    return httpx.Response(200, text=answer, headers={"content-type": "text/html"})
                return httpx.Response(200, text=json.dumps(answer), headers={"content-type": "application/json"})
        return httpx.Response(404, text="no route")


class Seq(list):
    """Answers given one per call."""

    _sequence = True


@pytest.fixture
def router() -> Router:
    return Router()


@pytest.fixture
async def ctx(router):
    http = Http(transport=httpx.MockTransport(router.handle))
    yield Context(http=http, plz="9020")
    await http.close()


async def collect_all(gen) -> list:
    return [x async for x in gen]


Answer = Callable[[httpx.Request], Any]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Removes every FESCHTGSPORT_ variable, so tests start from the defaults."""
    for name in list(os.environ):
        if name.startswith("FESCHTGSPORT_"):
            monkeypatch.delenv(name)
