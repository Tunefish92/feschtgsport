"""Müller Austria (drugstore, perfumery, toys).

mueller.at is a Next.js shop. mueller.de answers plain HTTP clients with a
"403 Client Challenge", so every request here goes through curl_cffi with a
browser TLS fingerprint; should that not be enough, the source reports the
403 and the rest of the run carries on.

* Leaflets: /prospekte/ links the PDFs on dam.prod.ecom.mueller.de with their
  validity printed next to them ("14.12.–19.12.2026").
* Catalogue (experimental): category pages /c/{category}/?page=N. Their
  product data is read from whatever the page embeds: __NEXT_DATA__, the
  React server-component payload (self.__next_f), or schema.org JSON-LD.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date
from typing import Any, AsyncIterator, Iterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource

log = logging.getLogger(__name__)

ORIGIN = "https://www.mueller.at"
HTML = {"accept": "text/html,application/xhtml+xml"}
PDF = re.compile(r"https://dam\.prod\.ecom\.mueller\.de/[^\"'\s<>\\]+?\.pdf")
DATES = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})?\s*(?:[–-]|bis)\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")
CATEGORIES = ["drogerie", "parfuemerie", "naturshop", "tiershop", "haushalt"]  # toys, books, media left out
MAX_PAGES = 80


# ----------------------------------------------------------------------
# Leaflets
# ----------------------------------------------------------------------
def _text(html: str) -> str:
    """The text of a piece of HTML, on one line."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&nbsp;", " ")


def _title_from_pdf(url: str) -> str:
    """A readable title made from the PDF's file name."""
    name = url.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    name = re.sub(r"^[0-9a-f]{32}-", "", name)
    name = re.sub(r"(_at|_at_k|_at-label|_webl|_ansicht)$", "", name)
    words = [w for w in re.split(r"[_\-]+", name) if w and not re.fullmatch(r"d\d+|\d{8}|at|de|k|webl", w)]
    return "Müller " + " ".join(w.upper() if re.fullmatch(r"kw\d+", w) else w.capitalize() for w in words)


def parse_prospekte(html: str) -> list[Leaflet]:
    """Every PDF linked on /prospekte/, with the date range closest before it."""
    out, seen = [], set()
    for m in PDF.finditer(html or ""):
        url = m[0]
        if url in seen:
            continue
        seen.add(url)
        window = _text(html[max(0, m.start() - 1500) : m.start()])
        found = list(DATES.finditer(window))
        starts = ends = None
        if found:
            d = found[-1]
            year_to = int(d[6])
            starts = date(int(d[3] or year_to - (1 if int(d[2]) > int(d[5]) else 0)), int(d[2]), int(d[1]))
            ends = date(year_to, int(d[5]), int(d[4]))
        out.append(
            Leaflet(
                source="mueller-flugblatt",
                chain="mueller",
                id=url.rsplit("/", 1)[-1][:120],
                title=_title_from_pdf(url),
                valid_from=starts,
                valid_to=ends,
                url=url,
                pdf_url=url,
            )
        )
    return out


class MuellerLeaflets(LeafletSource):
    """Leaflets and catalogues of Müller, as PDF."""

    name = "mueller-flugblatt"
    chain = "mueller"
    status = "experimental"
    endpoint = "www.mueller.at/prospekte/ -> dam.prod.ecom.mueller.de/*.pdf"
    description = "Müller leaflets and catalogues (PDF; the view renders them page by page)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet]:
        """Yields the leaflets on the overview page that are not over yet."""
        html = await ctx.http.get_text(f"{ORIGIN}/prospekte/", headers=HTML, impersonate=True)
        today = date.today()
        for leaflet in parse_prospekte(html or ""):
            if leaflet.valid_to and leaflet.valid_to < today:
                continue
            yield leaflet


# ----------------------------------------------------------------------
# Catalogue
# ----------------------------------------------------------------------
def _json_blobs(html: str) -> Iterator[Any]:
    """Every JSON document a Next.js page embeds."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            yield json.loads(m[1])
        except ValueError:
            pass
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            yield json.loads(block)
        except ValueError:
            continue
    # React server components: self.__next_f.push([1,"<escaped chunk>"])
    chunks = []
    for raw in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html):
        try:
            chunks.append(json.loads(f'"{raw}"'))
        except ValueError:
            continue
    flight = "".join(chunks)
    decoder = json.JSONDecoder()
    opener = re.compile(r'[\[{]"')
    pos = 0
    while m := opener.search(flight, pos):
        try:
            obj, end = decoder.raw_decode(flight, m.start())
        except ValueError:
            pos = m.start() + 1
            continue
        pos = end  # skip what was decoded, nested parts included
        if isinstance(obj, (dict, list)):
            yield obj


def _walk(obj: Any) -> Iterator[dict]:
    """Yields every dict inside nested JSON, the outermost first."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _price(value: Any) -> Optional[float]:
    """A price as a number, looked up in the usual fields when it comes as a dict."""
    if isinstance(value, dict):
        for key in ("value", "amount", "current", "price", "formattedValue"):
            if key in value:
                return _price(value[key])
        return None
    return units.money(value)


def product_from(d: dict) -> Optional[Product]:
    """A product-like object of any of the embedded shapes, or None."""
    if d.get("@type") == "Product":  # schema.org
        offers = d.get("offers") or {}
        offers = offers[0] if isinstance(offers, list) and offers else offers
        price = units.money((offers or {}).get("price"))
        pid = d.get("sku") or d.get("gtin13") or d.get("productID")
        brand = d.get("brand")
        brand = brand.get("name") if isinstance(brand, dict) else brand
        if not pid or price is None or not d.get("name"):
            return None
        return Product(
            chain="mueller",
            id=str(pid),
            name=d["name"],
            brand=brand,
            price=price,
            gtin=d.get("gtin13") or d.get("gtin"),
            url=d.get("url"),
            image=d["image"][0] if isinstance(d.get("image"), list) else d.get("image"),
            raw=d,
        )
    pid = d.get("productId") or d.get("articleNumber") or d.get("sku") or d.get("code")
    name = d.get("name") or d.get("productName") or d.get("title")
    price = _price(d.get("price") or d.get("currentPrice") or d.get("salesPrice"))
    if not pid or not isinstance(name, str) or price is None or price <= 0:
        return None
    old = _price(d.get("oldPrice") or d.get("strikePrice") or d.get("originalPrice") or d.get("previousPrice"))
    size_text = d.get("quantityOfContent") or d.get("contentText") or d.get("basePriceText")
    unit_price, unit = units.parse_unit_price(
        d.get("basePrice") if isinstance(d.get("basePrice"), str) else d.get("basePriceText")
    )
    brand = d.get("brand")
    brand = brand.get("name") if isinstance(brand, dict) else brand
    url = d.get("productUrl") or d.get("url")
    if isinstance(url, str) and url.startswith("/"):
        url = ORIGIN + url
    image = d.get("imageUrl") or d.get("image")
    return Product(
        chain="mueller",
        id=str(pid),
        name=name.strip(),
        brand=brand if isinstance(brand, str) else None,
        price=price,
        regular_price=old if old and old > price else None,
        unit_price=unit_price,
        unit=unit,
        size_text=size_text if isinstance(size_text, str) else None,
        quantity=units.parse_size(size_text)[0] if isinstance(size_text, str) else None,
        on_promotion=bool(old and old > price),
        gtin=d.get("ean") or d.get("gtin"),
        url=url if isinstance(url, str) else None,
        image=image if isinstance(image, str) else None,
        raw=d,
    )


def products_in(html: str) -> list[Product]:
    """All products in the JSON embedded in a page, each once."""
    found: dict[str, Product] = {}
    for blob in _json_blobs(html or ""):
        for d in _walk(blob):
            prod = product_from(d)
            if prod and prod.id not in found:
                found[prod.id] = prod
    return list(found.values())


class MuellerCatalog(CatalogSource):
    """Articles of mueller.at; those on promotion come out as offers as well."""

    name = "mueller"
    chain = "mueller"
    status = "experimental"
    endpoint = "www.mueller.at/c/{category}/?page=N (embedded Next.js data)"
    description = "Müller drugstore, perfumery, pet and household assortment; promotions come out as offers too."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product | Offer]:
        """Walks the categories page by page; a 403 ends the run, since the shop refuses us then."""
        n, seen = 0, set()
        for category in CATEGORIES:
            for page in range(1, MAX_PAGES + 1):
                try:
                    html = await ctx.http.get_text(
                        f"{ORIGIN}/c/{category}/", params={"page": page}, headers=HTML, ok=(404,), impersonate=True
                    )
                except SourceError as exc:
                    if exc.status == 403:
                        raise SourceError("mueller.at refuses this client (403 challenge)", 403) from exc
                    raise
                new = [p for p in products_in(html or "") if p.id not in seen]
                if not new:
                    break  # past the last page, or the page carries no product data
                for prod in new:
                    seen.add(prod.id)
                    yield prod
                    if prod.on_promotion:
                        yield Offer.from_product(prod, self.name)
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the shop for a text."""
        html = await ctx.http.get_text(f"{ORIGIN}/search/", params={"q": query}, headers=HTML, impersonate=True)
        return products_in(html or "")[:limit]
