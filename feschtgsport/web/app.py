"""The web server: the API below /api and the React page for everything else.

/api/leaflets, /api/offers, /api/products ...   open (public.py)
/api/admin/...                                  behind the admin password (admin.py)
/api/docs                                       the API to read and try out, only from the home network
everything else                                 the built client (client/, `npm run build`)
"""

from __future__ import annotations

import ipaddress
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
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
FRESH_FILES = {"sw.js": "text/javascript", "manifest.webmanifest": "application/manifest+json"}

# The API description and its form answer only inside the home network: a visitor
# who comes through a tunnel or proxy (Cloudflare, a reverse proxy) gets a 404.
DOCS_PATHS = ("/api/docs", "/api/openapi.json", "/swagger/")
FORWARDING_HEADERS = ("cf-connecting-ip", "true-client-ip", "x-real-ip", "x-forwarded-for", "forwarded")
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".intranet", ".localdomain", ".home.arpa", ".box")

# The Android app (a Trusted Web Activity, see android/README.md)
ANDROID_FINGERPRINTS = "FESCHTGSPORT_ANDROID_FINGERPRINTS"
ANDROID_PACKAGE = "FESCHTGSPORT_ANDROID_PACKAGE"
DEFAULT_ANDROID_PACKAGE = "net.tunefishservers.feschtgsport"

DOCS_PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><title>Feschtgsport API</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/swagger/swagger-ui.css"></head>
<body><div id="swagger-ui"></div>
<script src="/swagger/swagger-ui-bundle.js"></script><script src="/swagger/start.js"></script></body></html>
"""


def _private_address(text: str) -> bool:
    """Whether an address (with or without port or brackets) belongs to a home network or this machine."""
    text = text.strip().strip('"')
    if text.startswith("["):
        text = text[1:].split("]")[0]
    elif text.count(":") == 1:
        text = text.split(":")[0]
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_private or address.is_loopback or address.is_link_local


def _local_host(host: str) -> bool:
    """Whether the address the visitor typed is one of the home network: an IP of it,
    a name without a dot ("tower"), or one of the local endings (".local", ".fritz.box")."""
    host = host.strip().lower()
    name = host[1:].split("]")[0] if host.startswith("[") else host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return _private_address(name)
    except ValueError:
        pass
    return name == "localhost" or "." not in name or name.endswith(LOCAL_SUFFIXES)


def from_home_network(request: Request) -> bool:
    """Whether a request comes from inside the home network: from a private address, with no
    forwarding header naming another one, and to an address of the home network, not a public name."""
    addresses = [request.client.host] if request.client else []
    for header in FORWARDING_HEADERS:
        value = request.headers.get(header)
        if not value:
            continue
        if header == "forwarded":  # for=203.0.113.7;proto=https, for="[2001:db8::1]:4711"
            addresses += re.findall(r'for\s*=\s*"?([^;,"]+)', value, re.I)
        else:
            addresses += value.split(",")
    return all(_private_address(address) for address in addresses) and _local_host(request.headers.get("host", ""))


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
    async def docs_at_home(request: Request, call_next) -> Response:
        """Answers the API description only inside the home network; elsewhere it does not exist."""
        if request.url.path.startswith(DOCS_PATHS) and not from_home_network(request):
            return JSONResponse({"detail": "not_found"}, status_code=404)
        return await call_next(request)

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

    @app.get("/.well-known/assetlinks.json", include_in_schema=False)
    def asset_links() -> JSONResponse:
        """Proves that the Android app (android/README.md) belongs to this site, so it opens without an
        address bar. Empty until FESCHTGSPORT_ANDROID_FINGERPRINTS names the signing key."""
        fingerprints = [part.strip().upper() for part in os.environ.get(ANDROID_FINGERPRINTS, "").split(",")]
        fingerprints = [part for part in fingerprints if re.fullmatch(r"([0-9A-F]{2}:){31}[0-9A-F]{2}", part)]
        if not fingerprints:
            return JSONResponse([])
        package = os.environ.get(ANDROID_PACKAGE) or DEFAULT_ANDROID_PACKAGE
        return JSONResponse(
            [
                {
                    "relation": ["delegate_permission/common.handle_all_urls"],
                    "target": {
                        "namespace": "android_app",
                        "package_name": package,
                        "sha256_cert_fingerprints": fingerprints,
                    },
                }
            ]
        )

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
            if path in FRESH_FILES:  # the service worker and the manifest must reach every visitor at once
                return FileResponse(file, media_type=FRESH_FILES[path], headers={"cache-control": "no-cache"})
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
