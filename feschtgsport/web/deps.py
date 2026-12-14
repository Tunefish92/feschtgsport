"""What endpoints ask for: the database of this request, and a signed-in admin."""

from __future__ import annotations

from typing import Iterator

from fastapi import Depends, Request

from feschtgsport.storage import Store


def store_session(request: Request) -> Iterator[Store]:
    """Provide a request-scoped SQLite store and always close it afterward."""
    with Store(request.app.state.db_path) as store:
        yield store


def require_admin(request: Request) -> None:
    """Lets the request through only with the admin login."""
    request.app.state.auth.require(request)


StoreDep = Depends(store_session)
AdminDep = Depends(require_admin)
