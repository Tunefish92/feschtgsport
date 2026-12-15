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
from typing import Iterable, Optional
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


def publitas_image(html: str, base: str, used: Iterable[str] = ()) -> Optional[str]:
    """The page image a Publitas page HTML names, in its largest size.

    Its own image_src or og:image comes first, then every other page picture in the HTML in
    the order it appears. Pictures in `used` (those of earlier pages) are passed over, since
    some pages name the cover or list every page of the publication."""
    taken = {_picture_key(url) for url in used}
    order: list[str] = []
    sizes: dict[str, tuple[int, str]] = {}
    found = []
    for tag in OG_IMAGE.findall(html or ""):
        m = CONTENT.search(tag)
        if m:
            found += list(PUBLITAS_IMAGE.finditer(m[1].strip()))
    found += list(PUBLITAS_IMAGE.finditer(html or ""))
    for m in found:
        key, size = _picture_key(m[0]), int(m[1])
        if key not in sizes:
            order.append(key)
        if key not in sizes or size > sizes[key][0]:
            sizes[key] = (size, m[0])
    for key in order:
        if key not in taken:
            return _absolute(sizes[key][1], base)
    return None


def _picture_key(url: str) -> str:
    """One page picture whatever its size: the address without "-at1600.jpg"."""
    return re.sub(r"-at\d+\.\w+$", "", url.split("?")[0]).rsplit("/", 1)[-1]


def _largest(sizes: dict) -> Optional[str]:
    """The address of the largest picture in Publitas' {"at600": ..., "at1600": ...}."""
    best: tuple[int, str] | None = None
    for key, url in sizes.items():
        m = re.fullmatch(r"at(\d+)", str(key))
        if m and isinstance(url, str) and (best is None or int(m[1]) > best[0]):
            best = (int(m[1]), url)
    return best[1] if best else None


def publitas_data_images(data: dict, base: str) -> list[str]:
    """The page pictures that a publication's data.json lists, in page order.

    data.json carries them per spread ({"spreads": [{"pages": [{"number": 1, "images": {"at1600": ...}}]}]})
    or as one list of pages; either way every page has its own picture."""
    found: list[tuple[int, int, str]] = []
    pages_lists = [spread.get("pages") for spread in data.get("spreads") or [] if isinstance(spread, dict)]
    pages_lists.append(data.get("pages"))
    position = 0
    for pages_list in pages_lists:
        for page in pages_list or []:
            if not isinstance(page, dict):
                continue
            images = page.get("images")
            url = _largest(images) if isinstance(images, dict) else None
            if url:
                number = page.get("number") if isinstance(page.get("number"), int) else position + 1
                found.append((number, position, _absolute(url, base + "/")))
                position += 1
    found.sort()
    out = list(dict.fromkeys(url for _, _, url in found))
    return out if len(out) == len(found) else []  # one picture for two pages: the list is not to be trusted


async def publitas_pages(ctx: Context, base: str, num_pages: int, data: Optional[dict] = None) -> list[str]:
    """The picture of every page of a Publitas leaflet.

    data.json names them when it has them. Otherwise each page's HTML is read; a page that
    names a picture an earlier page had already, passes it over (see publitas_image), so no page
    shows the title page again."""
    listed = publitas_data_images(data or {}, base)
    if listed:
        return listed[:MAX_PAGES]
    images: list[str] = []
    for n in range(1, min(num_pages, MAX_PAGES) + 1):
        try:
            html = await ctx.http.get_text(f"{base}/page/{n}", headers={"accept": "text/html"}, ok=(403, 404))
        except SourceError as exc:
            log.info("%s page %d: %s", base, n, exc)
            html = None
        image = publitas_image(html or "", base, images)
        if not image:
            break  # pages must stay in order; a gap ends the list
        images.append(image)
    return images if len(images) > 1 or num_pages <= 1 else []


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


async def resolve(ctx: Context, url: str, first_page: Optional[str] = None) -> tuple[list[str], Optional[str]]:
    """(page images, pdf url) of a leaflet web page, as far as they can be found.
    `first_page` is a picture of page 1 that the chain named, if any."""
    try:
        html = await ctx.http.get_text(url, headers={"accept": "text/html"}, ok=(403, 404)) or ""
    except SourceError as exc:
        log.info("leaflet page %s unreadable: %s", url, exc)
        return [], None
    flipbook = ipaper.parse(html)
    if flipbook:
        return flipbook.images()[:MAX_PAGES], None
    count = ipaper.page_count(html)
    if count and ipaper.is_numbered(first_page):
        return ipaper.numbered(first_page, min(count, MAX_PAGES)), None
    pdf = next(iter(PDF_LINK.findall(html)), None)
    if PUBLITAS_IMAGE.search(html):
        base = re.sub(r"/page/\d+/?$", "", url.split("?")[0].rstrip("/"))
        data = await ctx.http.get_json(f"{base}/data.json", ok=(403, 404))
        if data and data.get("numPages"):
            return await publitas_pages(ctx, base, data["numPages"], data), pdf or (data.get("config") or {}).get(
                "downloadPdfUrl"
            )
    for image in meta_images(html, url):
        if re.search(r"_1\.(?:jpg|png|webp)$", image):
            return await numbered_images(ctx, image), pdf
    return [], pdf
