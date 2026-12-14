"""Finding the page images of a leaflet, so the web view can flip through it.

* Publitas (BILLA, BILLA PLUS, HOFER): every page has its own HTML page,
  {base}/page/{n}, whose image_src meta tag names the page image
  {host}/{account}/{publication}/pages/{uuid}-at1600.jpg.
* Numbered images (MPREIS/T&G brochures): docs/{file}.pdf_{n}.jpg, counted
  by asking for the next one until it is missing.
* iPaper (SPAR, EUROSPAR, INTERSPAR): the page lists its page numbers and the
  image address (see ipaper.py).
* Anything else: the leaflet's web page is read for a PDF link, Publitas
  images or a list of page images.
"""

from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import urljoin

from feschtgsport.http import SourceError
from feschtgsport.sources import ipaper
from feschtgsport.sources.base import Context

log = logging.getLogger(__name__)

PUBLITAS_IMAGE = re.compile(r"""(?:https?://[^"'\s<>]+)?/\d+/\d+/pages/[0-9a-f-]{20,}-at(\d+)\.(?:jpg|png|webp)""")
PDF_LINK = re.compile(r"""https?://[^"'\s<>]+?\.pdf(?:\?[^"'\s<>]*)?""", re.I)
OG_IMAGE = re.compile(
    r"""<meta[^>]+(?:property|name)=["'](?:og:image|image_src|twitter:image(?::src)?)["'][^>]*>""", re.I
)
CONTENT = re.compile(r"""content=["']([^"']+)["']""", re.I)
MAX_PAGES = 120


def _absolute(url: str, base: str) -> str:
    """The full address of a link found on the page ``base``."""
    return url if url.startswith("http") else urljoin(base, url)


def publitas_image(html: str, base: str) -> Optional[str]:
    """The page image a Publitas page HTML names, preferring the largest size."""
    best: tuple[int, str] | None = None
    for m in PUBLITAS_IMAGE.finditer(html or ""):
        size = int(m[1])
        if best is None or size > best[0]:
            best = (size, m[0])
    return _absolute(best[1], base) if best else None


async def publitas_pages(ctx: Context, base: str, num_pages: int) -> list[str]:
    """The picture of every page of a Publitas leaflet; the first missing one ends the list."""
    images: list[str] = []
    for n in range(1, min(num_pages, MAX_PAGES) + 1):
        try:
            html = await ctx.http.get_text(f"{base}/page/{n}", headers={"accept": "text/html"}, ok=(403, 404))
        except SourceError as exc:
            log.info("%s page %d: %s", base, n, exc)
            html = None
        image = publitas_image(html or "", base)
        if not image:
            break  # pages must stay in order; a gap ends the list
        images.append(image)
    return images


async def numbered_images(ctx: Context, first: str, pattern: str = r"_(\d+)(\.(?:jpg|png|webp))$") -> list[str]:
    """first = ".../file.pdf_1.jpg" -> every existing ".../file.pdf_{n}.jpg"."""
    m = re.search(pattern, first)
    if not m:
        return [first]
    head, tail = first[: m.start(1)], first[m.end(1) :]
    images = [first]
    for n in range(int(m[1]) + 1, MAX_PAGES + 1):
        url = f"{head}{n}{tail}"
        if not await ctx.http.exists(url):
            break
        images.append(url)
    return images


def meta_images(html: str, base: str) -> list[str]:
    """The preview pictures a page names in its ``og:image`` tags, each once."""
    out = []
    for tag in OG_IMAGE.findall(html or ""):
        m = CONTENT.search(tag)
        if m:
            out.append(_absolute(m[1].strip(), base))
    return list(dict.fromkeys(out))


async def resolve(ctx: Context, url: str) -> tuple[list[str], Optional[str]]:
    """(page images, pdf url) of a leaflet web page, as far as they can be found."""
    try:
        html = await ctx.http.get_text(url, headers={"accept": "text/html"}, ok=(403, 404)) or ""
    except SourceError as exc:
        log.info("leaflet page %s unreadable: %s", url, exc)
        return [], None
    flipbook = ipaper.parse(html)
    if flipbook:
        return flipbook.images()[:MAX_PAGES], None
    pdf = next(iter(PDF_LINK.findall(html)), None)
    if PUBLITAS_IMAGE.search(html):
        base = re.sub(r"/page/\d+/?$", "", url.split("?")[0].rstrip("/"))
        data = await ctx.http.get_json(f"{base}/data.json", ok=(403, 404))
        if data and data.get("numPages"):
            return await publitas_pages(ctx, base, data["numPages"]), pdf or (data.get("config") or {}).get(
                "downloadPdfUrl"
            )
    for image in meta_images(html, url):
        if re.search(r"_1\.(?:jpg|png|webp)$", image):
            return await numbered_images(ctx, image), pdf
    return [], pdf
