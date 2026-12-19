"""SPAR, EUROSPAR, INTERSPAR and Maximarkt.

The SPAR app's API serves everything, without a login:
    GET api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public/productworld/productsearch/{page}
        ?query=&smartSearch=false[&filter=inAngebot:true]      (always 32 hits a page, pages from 1)
    GET .../public/catalog                                      (leaflets per province)
An empty query lists the whole assortment (about 43,000 articles, 1,360 pages).
`stattPrice` is the price before a promotion. The leaflets are iPaper
flipbooks (see ipaper.py).

The FactFinder search behind interspar.at, used here until December 2026,
lost its Austrian channel ("Channel 'products_lmos_at' does not exist").

Reference: Samxel/rabatt-mcp (rabatt/chains/spar.py).
"""

from __future__ import annotations

import logging
import re
import weakref
from datetime import date, timedelta
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.regions import province_name
from feschtgsport.sources import pages
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource, OfferSource

log = logging.getLogger(__name__)

APP = "https://api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public"
# What the app sends about itself. The API also answers without (checked in December
# 2026), so when it refuses an app version it no longer supports, the rest of the
# run goes without these headers.
REFUSED_APP = (400, 401, 403, 410, 412, 426)
APP_HEADERS = {
    "sp-app-version": "2.14.0",
    "sp-app-language": "de",
    "sp-device-os-type": "android",
    "sp-device-type": "phone",
    "sp-build": "GooglePlay",
}
MAX_LEAFLET_DAYS = 31  # longer "leaflets" are magazines and the party-service folder


def _app_money(m) -> Optional[float]:
    """An amount of the app's API, which comes as whole euros and cents in separate fields."""
    if not isinstance(m, dict) or m.get("integer") is None:
        return units.money(m) if isinstance(m, (int, float, str)) else None
    value = m["integer"] + (m.get("fraction") or 0) / 100
    return round(-value if m.get("isNegative") else value, 2)


def _find_dates(obj: dict) -> tuple:
    """Validity of a promotion; the app API is not consistent about the key."""
    starts = ends = None
    for key, value in obj.items():
        k = key.lower()
        if starts is None and ("validfrom" in k or "aktionsstart" in k or "startdate" in k):
            starts = units.to_day(value)
        if ends is None and ("validto" in k or "validuntil" in k or "aktionsende" in k or "enddate" in k):
            ends = units.to_day(value)
    return starts, ends


def _badge_text(price: dict) -> Optional[str]:
    """The first worded price badge, e.g. "Mengenvorteil ab 2 Stk. je"; plain "aktion" badges carry no text."""
    for badge in price.get("priceBadges") or []:
        if isinstance(badge, dict) and badge.get("text"):
            return badge["text"]
    return None


def parse_app_item(p: dict) -> Optional[Product]:
    """One article of the app's API as a product, or None without id or price."""
    price = p.get("price") or p.get("storePrice") or {}
    current = _app_money(price.get("calculatedPrice"))
    if current is None or not p.get("id"):
        return None  # pre-order items and ads come without a price
    unit_price, unit = units.per_base(
        _app_money(price.get("comparisonPrice_price")),
        price.get("comparisonPrice_quantity"),
        price.get("comparisonPrice_unit"),
    )
    before = _app_money(price.get("stattPrice"))
    if before is None:
        before = current + (_app_money(price.get("savings")) or 0)
    regular = round(before, 2) if before > current else None
    size_text = p.get("name3") or p.get("quantity")
    quantity, q_unit = units.parse_size(size_text)
    starts, ends = _find_dates(price)
    promo_text = units.clean_text(
        price.get("promotionBadgeText")
        or price.get("aktionsText")
        or price.get("promotionText")
        or _badge_text(price)
        or p.get("badgeText")
    )
    on_promo = (
        bool(price.get("inAngebot") or price.get("hasAktionsPrice") or price.get("isPreisGesenkt"))
        or regular is not None
    )
    brand = units.clean_text(p.get("name1") or p.get("title"))
    name = units.clean_text(p.get("name2") or p.get("description"))
    return Product(
        chain="spar",
        id=str(p["id"]),
        name=name or brand or str(p["id"]),  # some articles carry everything in the brand field
        brand=brand if name else None,
        price=current,
        regular_price=regular,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=on_promo,
        promotion_text=promo_text,
        promotion_from=starts,
        promotion_to=ends,
        image=p.get("imageUrl"),
        raw=p,
    )


_PLAIN: "weakref.WeakSet[object]" = weakref.WeakSet()  # HTTP clients that SPAR refused the app headers


async def app_json(ctx: Context, url: str, params: Optional[dict] = None):
    """One answer of the app's API. When it refuses the app's headers, it is asked again
    without them, and so is every later request of the same collection."""
    if ctx.http not in _PLAIN:
        try:
            return await ctx.http.get_json(url, params=params, headers=APP_HEADERS, ok=(404,))
        except SourceError as exc:
            if exc.status not in REFUSED_APP:
                raise
            log.info("SPAR refused the app headers (HTTP %s), asking without them", exc.status)
            _PLAIN.add(ctx.http)
    return await ctx.http.get_json(url, params=params, ok=(404,))


async def app_search(
    ctx: Context, query: str, *, on_sale: bool = False, limit: Optional[int] = None
) -> AsyncIterator[dict]:
    """Yields the raw articles of a search in the app, page by page."""
    params: dict = {"query": query, "smartSearch": "false"}
    if on_sale:
        params["filter"] = "inAngebot:true"
    page, seen = 1, 0
    while True:
        data = await app_json(ctx, f"{APP}/productworld/productsearch/{page}", params=params) or {}
        items = data.get("items") or []
        total = data.get("totalHits") or 0
        for item in items:
            yield item
        seen += len(items)
        page += 1
        if not items or seen >= total or (limit and seen >= limit):
            return


class SparCatalog(CatalogSource):
    """The whole SPAR and INTERSPAR assortment, as the SPAR app lists it."""

    name = "spar"
    chain = "spar"
    endpoint = "api-scp.spar-ics.com (app API)"
    description = "Full SPAR/INTERSPAR assortment with today's prices (about 43,000 articles, takes 15 minutes)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Reads every page of the app's product list."""
        seen: set[str] = set()
        async for item in app_search(ctx, ""):
            product = parse_app_item(item)
            if not product or product.id in seen:
                continue
            seen.add(product.id)
            yield product
            if ctx.limit and len(seen) >= ctx.limit:
                return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the app's articles for a text."""
        out = []
        async for item in app_search(ctx, query, limit=limit):
            if p := parse_app_item(item):
                out.append(p)
            if len(out) >= limit:
                break
        return out


class SparOffers(OfferSource):
    """Articles on promotion in the SPAR app."""

    name = "spar-aktionen"
    chain = "spar"
    endpoint = "api-scp.spar-ics.com (app API, inAngebot:true)"
    description = "Every SPAR article on promotion, from the SPAR app's API."

    async def _promotions(self, ctx: Context) -> AsyncIterator[dict]:
        """All promoted items: an empty query lists everything; should the API
        ever insist on a term, "*" is tried instead."""
        for query in ("", "*"):
            found = False
            async for item in app_search(ctx, query, on_sale=True):
                found = True
                yield item
            if found:
                return

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Yields the articles on promotion as offers."""
        n = 0
        async for item in self._promotions(ctx):
            prod = parse_app_item(item)
            if not prod:
                continue
            yield Offer(
                source=self.name,
                chain="spar",
                id=prod.id,
                title=prod.name,
                brand=prod.brand,
                price=prod.price,
                regular_price=prod.regular_price,
                unit_price=prod.unit_price,
                unit=prod.unit,
                size_text=prod.size_text,
                valid_from=prod.promotion_from,
                valid_to=prod.promotion_to,
                conditions=prod.promotion_text,
                product_id=prod.id,
                image=prod.image,
                raw=item,
            )
            n += 1
            if ctx.limit and n >= ctx.limit:
                return


def parse_catalog(data: dict, province: Optional[str]) -> list[Leaflet]:
    """The leaflets of a province (all of them without one), each once.

    Leaflets valid for unusually long are left out; they are catalogues.
    """
    out, seen = [], set()
    for region in (data or {}).get("regions") or []:
        if province and region.get("name") not in (province, None):
            continue
        for kind in region.get("types") or []:
            for leaflet in kind.get("leaflets") or []:
                url = leaflet.get("url")
                starts, ends = units.to_day(leaflet.get("validFrom")), units.to_day(leaflet.get("validTo"))
                if not url or url in seen:
                    continue
                if starts and ends and (ends - starts) > timedelta(days=MAX_LEAFLET_DAYS):
                    continue
                seen.add(url)
                chain_name = (kind.get("name") or "SPAR").strip()
                out.append(
                    Leaflet(
                        source="spar-flugblatt",
                        chain="spar",
                        id=re.sub(r"\W+", "-", url.split("//")[-1]).strip("-")[:120],
                        title=f"{chain_name}: {leaflet.get('name') or 'Flugblatt'}",
                        valid_from=starts,
                        valid_to=ends,
                        url=url,
                        pdf_url=leaflet.get("pdfUrl") or leaflet.get("pdf"),
                        pages=leaflet.get("pageCount"),
                        region=region.get("name"),
                        cover=next(
                            (
                                c
                                for c in (leaflet.get("previewImage"), leaflet.get("imageUrl"), leaflet.get("image"))
                                if isinstance(c, str)
                            ),
                            None,
                        ),
                        raw=leaflet,
                    )
                )
    return out


class SparLeaflets(LeafletSource):
    """Leaflets of SPAR, EUROSPAR and INTERSPAR."""

    name = "spar-flugblatt"
    chain = "spar"
    endpoint = "api-scp.spar-ics.com …/public/catalog"
    description = "Current and upcoming SPAR, EUROSPAR and INTERSPAR leaflets for your province."

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet]:
        """Yields the leaflets that are not over yet, with their page pictures."""
        data = await app_json(ctx, f"{APP}/catalog")
        today = date.today()
        for leaflet in parse_catalog(data, province_name(ctx.plz)):
            if leaflet.valid_to and leaflet.valid_to < today:
                continue
            if leaflet.url and not leaflet.page_images:
                images, pdf = await pages.resolve(ctx, leaflet.url, leaflet.cover)
                leaflet.page_images = images or None
                leaflet.pdf_url = leaflet.pdf_url or pdf
                leaflet.pages = leaflet.pages or (len(images) if images else None)
            yield leaflet
