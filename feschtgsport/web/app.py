"""The web server: the API below /api and the React page for everything else.

/api/leaflets, /api/offers, /api/products ...   open (public.py)
/api/admin/...                                  behind the admin password (admin.py)
/api/docs                                       the API to read and try out
everything else                                 the built client (client/, `npm run build`)
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from feschtgsport import __version__
from feschtgsport.http import Http
from feschtgsport.runner import Runner
from feschtgsport.storage import Store, default_path
from feschtgsport.web import admin, public
from feschtgsport.web.auth import Auth
from feschtgsport.web.media import Media

DIST = Path(__file__).parent / "dist"

# Leaflet pages and article pictures come straight from the chains, so pictures
# may load from any https address; everything that runs comes from here.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' https: data: blob:",
        "script-src 'self' 'wasm-unsafe-eval'",
        "style-src 'self' 'unsafe-inline'",
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = {
    "content-security-policy": CONTENT_SECURITY_POLICY,
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
}
BINARY_PATHS = ("/api/cover/", "/api/page/", "/api/pdf/")

DOCS_PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Feschtgsport API</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/swagger/swagger-ui.css"></head>
<body><div id="swagger-ui"></div>
<script src="/swagger/swagger-ui-bundle.js"></script><script src="/swagger/start.js"></script></body></html>
"""


class _Compress(GZipMiddleware):
    """Compresses answers, except pictures and PDFs, which are compressed already."""

    async def __call__(self, scope, receive, send) -> None:
        """Passes pictures and PDFs straight to the app."""
        if scope["type"] == "http" and scope["path"].startswith(BINARY_PATHS):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)


def create_app(
    db_path: Optional[str] = None,
    *,
    collect_daily: bool = False,
    admin_password: Optional[str] = None,
    http_factory: Callable[[], Http] = Http,
    media_transport: Optional[httpx.AsyncBaseTransport] = None,
    dist: Path = DIST,
) -> FastAPI:
    """Builds the app. The password comes from FESCHTGSPORT_ADMIN_PASSWORD unless
    one is given; the factories let tests answer instead of the chains."""
    path = db_path or default_path()
    folder = Path(path).resolve().parent
    password = admin_password if admin_password is not None else os.environ.get("FESCHTGSPORT_ADMIN_PASSWORD")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Creates or upgrades the database once, then runs the schedule while the app is up."""
        Store(path).close()
        app.state.media.delete_old_covers()
        if collect_daily:
            await app.state.runner.start_schedule()
        yield
        await app.state.runner.shutdown()
        await app.state.media.close()

    app = FastAPI(
        title="Feschtgsport",
        version=__version__,
        description="Austrian supermarket prices, offers and leaflets. Endpoints below /api/admin need the admin login.",
        lifespan=lifespan,
        openapi_url="/api/openapi.json",
        docs_url=None,
        redoc_url=None,
    )
    app.state.db_path = path
    app.state.http_factory = http_factory
    app.state.auth = Auth(password, folder)
    app.state.media = Media(folder, media_transport)
    app.state.runner = Runner(path, http_factory)
    app.add_middleware(_Compress, minimum_size=1000)

    @app.middleware("http")
    async def security_headers(request: Request, call_next) -> Response:
        """Adds the headers that limit what a page may load and who may embed it."""
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    app.include_router(public.router)
    app.include_router(admin.session_router)
    app.include_router(admin.router)

    @app.get("/api/docs", include_in_schema=False)
    def docs() -> HTMLResponse:
        """The API with a form for every endpoint; its files are part of the client, nothing comes from a CDN."""
        return HTMLResponse(DOCS_PAGE)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
    def unknown_endpoint(path: str) -> None:
        """Keeps a mistyped API address from answering with the page."""
        raise HTTPException(404, "not_found")

    _serve_client(app, dist)
    return app


def _serve_client(app: FastAPI, dist: Path) -> None:
    """Serves the built client. Addresses like /preise belong to the client's own
    router, so every path without a file gets index.html."""
    root = dist.resolve()
    if (root / "assets").is_dir():
        app.mount("/assets", _Immutable(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def client(path: str) -> Response:
        """A file of the client, or its start page."""
        file = (root / path).resolve()
        if path and file.is_relative_to(root) and file.is_file():
            return FileResponse(file, headers={"cache-control": "public, max-age=86400"})
        if not (root / "index.html").is_file():
            return Response("The web client is not built yet: run `npm install && npm run build`.", 503)
        if "." in path.rpartition("/")[2] and path.startswith(("swagger/", "pdfjs/")):
            raise HTTPException(404, "not_found")
        return FileResponse(root / "index.html", headers={"cache-control": "no-cache"})


class _Immutable(StaticFiles):
    """Files with a hash in their name never change, so browsers may keep them for good."""

    def file_response(self, *args, **kwargs) -> Response:
        """The file with a cache time of one year."""
        response = super().file_response(*args, **kwargs)
        response.headers["cache-control"] = "public, max-age=31536000, immutable"
        return response
