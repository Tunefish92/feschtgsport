"""Müller Austria (drugstore, perfumery, toys).

mueller.at is a Next.js shop. Its robots.txt allows everything but cart,
checkout and account. The shop has answered requests that pretend to be a
browser with a "403 Client Challenge", while it serves the same pages to a
client that says what it is. So these sources say who they are (FESCHTGSPORT
in the user agent), send no browser fingerprint, ask slowly, and when the shop
still answers with a challenge, they report it and stop; nothing is tried to
get around it.

* Leaflets: /prospekte/ links the PDFs on dam.prod.ecom.mueller.de with their
  validity printed next to them ("14.12. - 19.12.2026").
* Catalogue (experimental): the category pages are landing pages without
  articles (checked December 2026), but the search lists 60 articles a page:
  /search/?q={word}&page={n}. A sweep over drugstore words collects the
  assortment. Articles are read from whatever the page embeds (__NEXT_DATA__,
  the React server-component payload self.__next_f, schema.org JSON-LD), or
  else from the article tiles: a link /p/{name}-IPN{number}/, the prices and
  the "Grundpreis" ("2,99 € / 440 MILLILITER") after it.

Müller's leaflet offers also come through marktguru (see marktguru.py).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import date
from typing import Any, AsyncIterator, Iterator, Optional

from feschtgsport import __version__, units
from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource

log = logging.getLogger(__name__)

ORIGIN = "https://www.mueller.at"
HTML = {
    "accept": "text/html,application/xhtml+xml",
    "user-agent": f"Feschtgsport/{__version__} (price comparison for private use; +https://github.com/Tunefish92/feschtgsport)",
}
PDF = re.compile(r"https://dam\.prod\.ecom\.mueller\.de/[^\"'\s<>\\]+?\.pdf")
DATES = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})?\s*(?:[–-]|bis)\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")
# drugstore, perfumery, health food, pets and household; toys, books and media are left out
SWEEP = [
    "shampoo",
    "spülung",
    "duschgel",
    "seife",
    "deo",
    "zahnpasta",
    "zahnbürste",
    "mundspülung",
    "creme",
    "bodylotion",
    "gesichtspflege",
    "sonnenschutz",
    "rasierer",
    "rasierklingen",
    "haarfarbe",
    "haarspray",
    "make-up",
    "lippenstift",
    "mascara",
    "nagellack",
    "parfum",
    "eau de toilette",
    "windeln",
    "feuchttücher",
    "babynahrung",
    "binden",
    "tampons",
    "watte",
    "pflaster",
    "vitamine",
    "tee",
    "kaffee",
    "müsli",
    "nüsse",
    "schokolade",
    "waschmittel",
    "weichspüler",
    "spülmittel",
    "geschirrspültabs",
    "reiniger",
    "toilettenpapier",
    "küchenrolle",
    "taschentücher",
    "müllbeutel",
    "katzenfutter",
    "hundefutter",
    "katzenstreu",
]
MAX_PAGES = 25  # 60 articles each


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
        html = await _page(ctx, f"{ORIGIN}/prospekte/")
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


_TILE = re.compile(r'href="(?:https://www\.mueller\.at)?(/p/([a-z0-9][a-z0-9\-]*?)-(ipn\d+|\d{5,})/?)"', re.I)
_EURO = re.compile(r"(\d{1,4},\d{2})\s*€")
_BASE_PRICE = re.compile(r"(\d{1,4},\d{2})\s*€\s*/\s*(\d+(?:[.,]\d+)?)?\s*([A-Za-zÄÖÜäöü]+)")
_ATTR_NAME = re.compile(r'(?:alt|title|aria-label)="([^"]{3,200})"')


def tiles_in(html: str) -> list[Product]:
    """The articles of a listing read off its tiles, for when the page embeds no product data.
    A tile runs from its article link to the link of the next article."""
    links = list(_TILE.finditer(html or ""))
    out: dict[str, Product] = {}
    for position, link in enumerate(links):
        pid = link[3].upper()
        if pid in out:
            continue
        end = next((m.start() for m in links[position + 1 :] if m[3].upper() != pid), len(html))
        tile = html[link.start() : min(end, link.start() + 6000)]
        text = _text(tile).replace("&euro;", "€").replace("&#8364;", "€")
        base = _BASE_PRICE.search(text)
        amounts = [units.money(m[1]) for m in _EURO.finditer(_BASE_PRICE.sub(" ", text))]
        amounts = [amount for amount in amounts if amount and amount > 0]
        if not amounts:
            continue
        named = [m[1].strip() for m in _ATTR_NAME.finditer(tile) if not _EURO.search(m[1])]
        name = max(named, key=len) if named else link[2].replace("-", " ").title()
        price = min(amounts)
        regular = max(amounts) if max(amounts) > price else None
        unit_price, unit, quantity = None, None, None
        if base:  # the price of a stated amount: "2,99 € / 440 MILLILITER" or "6,80 € / 1 LITER"
            amount = units.money(base[1])
            unit_price, unit = units.per_base(amount, base[2] or 1, base[3])
            if base[2] and amount is not None and abs(amount - price) < 0.011:
                quantity = units.normalize(base[2], base[3])[0]  # the package itself
            elif unit_price:
                quantity = round(price / unit_price, 3)
        out[pid] = Product(
            chain="mueller",
            id=pid,
            name=units.clean_text(name) or pid,
            price=price,
            regular_price=regular,
            unit_price=unit_price,
            unit=unit,
            quantity=quantity,
            size_text=f"{base[2]} {base[3].lower()}"
            if base and base[2] and quantity == units.normalize(base[2], base[3])[0]
            else None,
            on_promotion=regular is not None,
            url=ORIGIN + link[1],
            image=_tile_image(tile),
        )
    return list(out.values())


def _tile_image(tile: str) -> Optional[str]:
    """The article picture of a tile: the first https picture in it."""
    m = re.search(r'(?:src|srcset)="(https://[^"\s,]+?\.(?:jpe?g|png|webp)[^"\s,]*)', tile, re.I)
    return m[1] if m else None


def products_in(html: str) -> list[Product]:
    """All products a page shows, each once: from the JSON it embeds, else from its tiles."""
    found: dict[str, Product] = {}
    for blob in _json_blobs(html or ""):
        for d in _walk(blob):
            prod = product_from(d)
            if prod and prod.id not in found:
                found[prod.id] = prod
    return list(found.values()) or tiles_in(html or "")


async def _page(ctx: Context, url: str, params: Optional[dict] = None) -> Optional[str]:
    """One page of the shop. A challenge instead of the page ends the source with a clear message."""
    try:
        html = await ctx.http.get_text(url, params=params, headers=HTML, ok=(404,))
    except SourceError as exc:
        if exc.status == 403:
            raise SourceError("mueller.at answers with a challenge page (HTTP 403); not tried around it", 403) from exc
        raise
    if html and "Client Challenge" in html[:5000]:
        raise SourceError("mueller.at answers with a challenge page; not tried around it", 403)
    return html


class MuellerCatalog(CatalogSource):
    """Articles of mueller.at; those on promotion come out as offers as well."""

    name = "mueller"
    chain = "mueller"
    status = "experimental"
    endpoint = "www.mueller.at/search/?q={word}&page=N (tiles or embedded Next.js data)"
    description = "Müller drugstore, perfumery, pet and household articles found by a sweep of searches; promotions come out as offers too."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product | Offer]:
        """Searches every sweep word page by page; a page without new articles ends a word."""
        n, seen = 0, set()
        for word in list(dict.fromkeys([*ctx.terms, *SWEEP])):
            for page in range(1, MAX_PAGES + 1):
                html = await _page(ctx, f"{ORIGIN}/search/", {"q": word, **({"page": page} if page > 1 else {})})
                new = [p for p in products_in(html or "") if p.id not in seen]
                if not new:
                    break  # past the last page, or the page carries no articles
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
        return products_in(await _page(ctx, f"{ORIGIN}/search/", {"q": query}) or "")[:limit]
