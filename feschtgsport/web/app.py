"""The web view: current leaflets to flip through, and current offers.

  GET /                                   the page (static/index.html)
  GET /api/leaflets                       current and upcoming leaflets with their page images
  GET /api/leaflets/{source}/{id}/offers  the products printed in one leaflet
  GET /api/offers?q=&chain=               current offers
  GET /api/pdf/{source}/{id}              a leaflet's PDF, fetched by the server (PDF hosts send no CORS headers)
  GET /api/page/{source}/{id}/{n}         one page image through the server, for hosts that refuse hotlinking
  GET /api/cover/{source}/{id}            the first page of a PDF-only leaflet as a JPEG, rendered once and kept

Only URLs stored by the collector are ever fetched, so this is no open proxy.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import tempfile
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from feschtgsport.http import BROWSER_HEADERS
from feschtgsport.regions import PROVINCES
from feschtgsport.storage import Store, default_path

STATIC = Path(__file__).parent / "static"

CHAIN_NAMES = {
    "billa": "BILLA",
    "billa-plus": "BILLA PLUS",
    "spar": "SPAR",
    "hofer": "HOFER",
    "lidl": "LIDL",
    "penny": "PENNY",
    "mpreis": "MPREIS",
    "tundg": "T&G",
    "mueller": "Müller",
    "bipa": "BIPA",
    "dm": "dm",
    "gurkerl": "Gurkerl",
    "adeg": "ADEG",
    "nahundfrisch": "Nah&Frisch",
    "unimarkt": "Unimarkt",
    "metro": "METRO",
    "norma": "NORMA",
    "sutterluety": "Sutterlüty",
    "kastner": "Kastner",
    "transgourmet": "Transgourmet",
    "etsan": "ETSAN",
    "denns": "denn's",
}


REGION_NAMES = {**PROVINCES, "osttirol": "Osttirol"}
MAX_PDF = 250 * 1024 * 1024
FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><path d="M4 9l9-6h15v26H13l-9-6z" '
    'fill="#FFD23F"/><circle cx="10" cy="16" r="2.5" fill="#1F2A2E"/></svg>'
)


def chain_name(slug: str) -> str:
    return CHAIN_NAMES.get(slug, slug.replace("-", " ").title())


def display_title(title: str, chain: str) -> str:
    """ "BILLA PLUS Flugblatt KW 51" under a BILLA PLUS heading reads "Flugblatt KW 51"."""
    name = chain_name(chain)
    for prefix in (name, name.replace("&", " & "), chain):
        if title.lower().startswith(prefix.lower()):
            rest = re.sub(r"^[\s:–-]+", "", title[len(prefix) :])
            if rest:
                return rest[0].upper() + rest[1:]
    return title


def render_cover(pdf_path: str, target: Path) -> None:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(pdf_path)
    try:
        page = pdf[0]
        image = page.render(scale=640 / page.get_width()).to_pil()
        target.parent.mkdir(parents=True, exist_ok=True)
        image.convert("RGB").save(target, "JPEG", quality=80)
    finally:
        pdf.close()


def create_app(db_path: Optional[str] = None) -> FastAPI:
    path = db_path or default_path()
    covers = Path(path).resolve().parent / "covers"
    cover_locks: dict[str, asyncio.Lock] = {}
    http: dict[str, httpx.AsyncClient] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        http["client"] = httpx.AsyncClient(follow_redirects=True, timeout=60, headers=BROWSER_HEADERS)
        Store(path).close()  # create or migrate the database once
        yield
        await http["client"].aclose()

    app = FastAPI(title="Feschtgsport", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def store() -> Store:
        return Store(path)

    def store_session():
        """Provide a request-scoped SQLite store and always close it afterward."""
        session = store()
        try:
            yield session
        finally:
            session.close()

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html", headers={"cache-control": "no-cache"})

    @app.get("/api/leaflets")
    def leaflets(chain: Optional[str] = None, s: Store = Depends(store_session)):
        today = date.today()
        rows = s.current_leaflets(chain, today)
        counts = {
            (r["source"], r["leaflet_id"]): r["n"]
            for r in s.db.execute(
                "SELECT source, leaflet_id, COUNT(*) n FROM offers WHERE leaflet_id IS NOT NULL GROUP BY 1, 2"
            )
        }
        out = []
        for r in rows:
            images = json.loads(r["page_images"]) if r["page_images"] else []
            starts = date.fromisoformat(r["valid_from"]) if r["valid_from"] else None
            cover = r["cover"]
            if not cover and r["pdf_url"]:
                cover = f"/api/cover/{r['source']}/{r['id']}"
            out.append(
                {
                    "source": r["source"],
                    "id": r["id"],
                    "chain": r["chain"],
                    "chainName": chain_name(r["chain"]),
                    "title": display_title(r["title"], r["chain"]),
                    "fullTitle": r["title"],
                    "validFrom": r["valid_from"],
                    "validTo": r["valid_to"],
                    "upcoming": bool(starts and starts > today),
                    "url": r["url"],
                    "pdf": bool(r["pdf_url"]),
                    "pages": r["pages"] or (len(images) or None),
                    "cover": cover,
                    "pageImages": images,
                    "region": REGION_NAMES.get(r["region"] or "", r["region"]),
                    "offers": counts.get((r["source"], r["id"]), 0),
                    "isNew": r["first_seen"] >= (today - timedelta(days=1)).isoformat(),
                }
            )
        out.sort(
            key=lambda leaflet: (
                leaflet["upcoming"],
                leaflet["chainName"].lower(),
                leaflet["validFrom"] or "",
            )
        )
        return {"today": today.isoformat(), "leaflets": out}

    @app.get("/api/leaflets/{source}/{lid}/offers")
    def leaflet_offers(source: str, lid: str, s: Store = Depends(store_session)):
        rows = [dict(r) for r in s.leaflet_offers(source, lid)]
        return {"offers": rows}

    @app.get("/api/offers")
    def offers(
        q: Optional[str] = None,
        chain: Optional[str] = None,
        limit: int = Query(200, le=1000),
        s: Store = Depends(store_session),
    ):
        rows = [{**dict(r), "chainName": chain_name(r["chain"])} for r in s.current_offers(q, chain, limit=limit)]
        return {"offers": rows}

    @app.get("/api/chains")
    def chains(s: Store = Depends(store_session)):
        out = [{"slug": c, "name": chain_name(c)} for c in s.chains()]
        return {"chains": out}

    async def relay(url: str, media_type: str, max_age: int) -> StreamingResponse:
        client = http["client"]
        request = client.build_request("GET", url)
        upstream = await client.send(request, stream=True)
        if upstream.status_code >= 400:
            await upstream.aclose()
            raise HTTPException(502, f"the leaflet host answered HTTP {upstream.status_code}")

        async def body():
            try:
                async for chunk in upstream.aiter_bytes(1 << 16):
                    yield chunk
            finally:
                await upstream.aclose()

        headers = {"cache-control": f"public, max-age={max_age}"}
        if upstream.headers.get("content-length"):
            headers["content-length"] = upstream.headers["content-length"]
        return StreamingResponse(body(), media_type=upstream.headers.get("content-type", media_type), headers=headers)

    @app.get("/api/pdf/{source}/{lid}")
    async def pdf(source: str, lid: str, s: Store = Depends(store_session)):
        row = s.leaflet(source, lid)
        if not row or not row["pdf_url"]:
            raise HTTPException(404, "this leaflet has no PDF")
        return await relay(row["pdf_url"], "application/pdf", 86400)

    @app.get("/api/page/{source}/{lid}/{n}")
    async def page(source: str, lid: str, n: int, s: Store = Depends(store_session)):
        row = s.leaflet(source, lid)
        images = json.loads(row["page_images"]) if row and row["page_images"] else []
        if not 0 <= n < len(images):
            raise HTTPException(404, "no such page")
        return await relay(images[n], "image/jpeg", 7 * 86400)

    @app.get("/api/cover/{source}/{lid}")
    async def cover(source: str, lid: str, s: Store = Depends(store_session)):
        row = s.leaflet(source, lid)
        if not row or not row["pdf_url"]:
            raise HTTPException(404, "this leaflet has no PDF")
        key = hashlib.sha1(row["pdf_url"].encode()).hexdigest()
        target = covers / f"{key}.jpg"
        async with cover_locks.setdefault(key, asyncio.Lock()):
            if not target.exists():
                with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
                    size = 0
                    async with http["client"].stream("GET", row["pdf_url"]) as upstream:
                        if upstream.status_code >= 400:
                            raise HTTPException(502, f"the leaflet host answered HTTP {upstream.status_code}")
                        async for chunk in upstream.aiter_bytes(1 << 20):
                            size += len(chunk)
                            if size > MAX_PDF:
                                raise HTTPException(413, "the PDF is too large for a cover")
                            tmp.write(chunk)
                    tmp.flush()
                    await run_in_threadpool(render_cover, tmp.name, target)
        return FileResponse(target, media_type="image/jpeg", headers={"cache-control": "public, max-age=604800"})

    @app.get("/favicon.svg", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(FAVICON, media_type="image/svg+xml", headers={"cache-control": "public, max-age=604800"})

    @app.get("/healthz", include_in_schema=False)
    def health():
        return Response("ok", media_type="text/plain")

    return app
