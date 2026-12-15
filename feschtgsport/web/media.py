"""Leaflet pictures: small covers kept on disk, and single pages or PDFs passed
through for hosts that refuse other sites.

Only addresses the collector has stored are ever fetched, so this is no open
proxy, and only pictures and PDFs are passed on, so nothing a chain's server
sends can run as a page of this one.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse

from feschtgsport.http import BROWSER_HEADERS
from feschtgsport.sources import ipaper

COVER_WIDTH = 480
COVER_DAYS = 60  # covers of leaflets nobody has looked at for this long are deleted
MAX_IMAGE = 40 * 1024 * 1024
MAX_PDF = 250 * 1024 * 1024


def page_images(leaflet: sqlite3.Row) -> list[str]:
    """The stored page pictures of a leaflet, in reading order.

    A list that names one picture twice came from a viewer that showed its cover on every
    page (Publitas before December 2026); it is not used, so the reader turns to the PDF
    instead of showing the title page again and again. The next collection replaces it."""
    images = json.loads(leaflet["page_images"]) if leaflet["page_images"] else []
    return images if len(set(images)) == len(images) else []


def _shrink_image(source: str, target: Path) -> None:
    """Saves a small copy of a picture; runs in a worker thread."""
    from PIL import Image

    with Image.open(source) as image:
        image.draft("RGB", (COVER_WIDTH * 2, COVER_WIDTH * 4))
        picture = image.convert("RGB")
        picture.thumbnail((COVER_WIDTH, COVER_WIDTH * 3))
        _save(picture, target)


def _render_pdf(source: str, target: Path) -> None:
    """Saves the first page of a PDF as a small picture; runs in a worker thread."""
    import pypdfium2

    pdf = pypdfium2.PdfDocument(source)
    try:
        page = pdf[0]
        _save(page.render(scale=COVER_WIDTH / page.get_width()).to_pil().convert("RGB"), target)
    finally:
        pdf.close()


def _save(picture, target: Path) -> None:
    """Writes the cover under a temporary name first, so a half-written file is never served."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    picture.save(partial, "WEBP", quality=72)
    partial.replace(target)


class Media:
    """Fetches leaflet pictures for the page."""

    def __init__(self, folder: Path, transport: Optional[httpx.AsyncBaseTransport] = None):
        """Keeps covers below ``folder``; tests pass a transport with prepared answers."""
        self._covers = folder / "covers"
        self._transport = transport
        self._client: Optional[httpx.AsyncClient] = None
        self._locks: dict[str, asyncio.Lock] = {}
        self._slots = asyncio.Semaphore(4)
        self._flipbooks: dict[str, tuple[float, ipaper.Flipbook]] = {}

    @property
    def client(self) -> httpx.AsyncClient:
        """The shared client, created on first use inside the running event loop."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                follow_redirects=True, timeout=60, headers=BROWSER_HEADERS, transport=self._transport
            )
        return self._client

    def delete_old_covers(self) -> None:
        """Removes covers that nobody has asked for in two months."""
        limit = time.time() - COVER_DAYS * 86400
        for path in self._covers.glob("*"):
            if path.is_file() and path.stat().st_mtime < limit:
                path.unlink(missing_ok=True)

    async def close(self) -> None:
        """Closes the connections when the app stops."""
        if self._client:
            await self._client.aclose()

    async def _address(self, leaflet: sqlite3.Row, url: str) -> str:
        """The address to fetch. SPAR's flipbooks only hand out a page with a
        policy that lasts a day, so it is read from the flipbook and kept until it ends."""
        if not ipaper.is_image(url) or not leaflet["url"]:
            return url
        known = self._flipbooks.get(leaflet["url"])
        if not known or known[0] < time.time():
            async with self._locks.setdefault(leaflet["url"], asyncio.Lock()):
                known = self._flipbooks.get(leaflet["url"])
                if not known or known[0] < time.time():
                    response = await self._get(leaflet["url"])
                    flipbook = ipaper.parse(response.text)
                    if not flipbook:
                        raise HTTPException(502, "leaflet_unreadable")
                    known = (max(flipbook.expires - 600, time.time() + 60), flipbook)
                    self._flipbooks[leaflet["url"]] = known
        return f"{url}?{known[1].policy}" if url.startswith(known[1].base) else url

    async def _get(self, url: str) -> httpx.Response:
        """A small answer read at once; the chain's errors become a 502."""
        try:
            response = await self.client.get(url)
        except httpx.HTTPError as exc:
            raise HTTPException(502, "leaflet_host_unreachable") from exc
        if response.status_code >= 400:
            raise HTTPException(502, "leaflet_host_refused")
        return response

    async def relay(
        self, leaflet: sqlite3.Row, url: str, allowed: str, max_age: int, part: Optional[str] = None
    ) -> StreamingResponse:
        """Passes a file through while it arrives. `allowed` is the start of the only content type
        let through; `part` is the visitor's Range header, so a PDF can be read page by page."""
        # a part of a compressed answer would be useless, so the file is asked for as it is
        headers = {"accept-encoding": "identity", **({"range": part} if part else {})}
        request = self.client.build_request("GET", await self._address(leaflet, url), headers=headers)
        try:
            upstream = await self.client.send(request, stream=True)
        except httpx.HTTPError as exc:
            raise HTTPException(502, "leaflet_host_unreachable") from exc
        content_type = upstream.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type in ("", "application/octet-stream", "binary/octet-stream"):
            content_type = "application/pdf" if allowed == "application/pdf" else "image/jpeg"
        if upstream.status_code >= 400 or not content_type.startswith(allowed) or "svg" in content_type:
            await upstream.aclose()
            raise HTTPException(502, "leaflet_host_refused")

        async def body():
            """The file in pieces; the connection is closed when the visitor leaves."""
            try:
                async for chunk in upstream.aiter_bytes(1 << 16):
                    yield chunk
            finally:
                await upstream.aclose()

        answer = {"cache-control": f"public, max-age={max_age}"}
        if not upstream.headers.get("content-encoding"):
            for name in ("content-length", "content-range", "accept-ranges"):
                if upstream.headers.get(name):
                    answer[name] = upstream.headers[name]
        status = 206 if upstream.status_code == 206 else 200
        return StreamingResponse(body(), status_code=status, media_type=content_type, headers=answer)

    async def cover(self, leaflet: sqlite3.Row) -> FileResponse:
        """A small picture of the first page, made once and kept."""
        images = page_images(leaflet)
        url = images[0] if images else leaflet["cover"] or leaflet["pdf_url"]
        if not url:
            raise HTTPException(404, "no_cover")
        is_pdf = not images and not leaflet["cover"]
        key = hashlib.sha256(url.encode()).hexdigest()[:40]
        target = self._covers / f"{key}.webp"
        async with self._locks.setdefault(key, asyncio.Lock()):
            if not target.exists():
                async with self._slots:
                    await self._make_cover(await self._address(leaflet, url), target, is_pdf)
            else:
                target.touch()  # still looked at, so not deleted as old
        return FileResponse(target, media_type="image/webp", headers={"cache-control": "public, max-age=604800"})

    async def _make_cover(self, url: str, target: Path, is_pdf: bool) -> None:
        """Downloads the picture or PDF to a temporary file and shrinks it."""
        with tempfile.NamedTemporaryFile(suffix=".pdf" if is_pdf else ".img") as file:
            await self._download(url, file, MAX_PDF if is_pdf else MAX_IMAGE)
            try:
                await run_in_threadpool(_render_pdf if is_pdf else _shrink_image, file.name, target)
            except Exception as exc:  # whatever the picture library makes of a broken file
                raise HTTPException(502, "cover_unreadable") from exc

    async def _download(self, url: str, file, limit: int) -> None:
        """Writes the answer to the file and gives up when it is larger than the limit."""
        size = 0
        try:
            async with self.client.stream("GET", url) as upstream:
                if upstream.status_code >= 400:
                    raise HTTPException(502, "leaflet_host_refused")
                async for chunk in upstream.aiter_bytes(1 << 20):
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(502, "file_too_large")
                    file.write(chunk)
        except httpx.HTTPError as exc:
            raise HTTPException(502, "leaflet_host_unreachable") from exc
        file.flush()
