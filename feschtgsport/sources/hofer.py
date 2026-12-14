"""HOFER (ALDI SÜD Austria).

* Catalogue and promotions: the ALDI SÜD commerce API the HOFER app uses.
    GET asl.api.hofer.at/commerce/v3/product-search?serviceType=walk-in&offset=0&limit=60
        [&q=milch] [&promotionKey=2026-12-14]
    GET asl.api.hofer.at/commerce/v2/promotion-tree      promotion weeks, also upcoming ones
  Prices are cents; `limit` must be one of 12, 16, 24, 30, 32, 48 or 60.
  HOFER is the only chain that publishes its promotions, with prices, before
  they start.
* Leaflets: the ALDI CMS lists the current flipbooks on katalog.hofer.at,
  which is Publitas (see publitas.py).
    GET publish.prod.emea.cms.aldi.cx/content/aldi/emea/at/web/main/de/flugblatt.content.v1.api/content.json

References: Samxel/rabatt-mcp (rabatt/chains/hofer.py), FaserF/ha-aldi.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources import publitas
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource, OfferSource

BASE = "https://asl.api.hofer.at/commerce"
WALK_IN = {"serviceType": "walk-in"}
PAGE = 60
CMS = "https://publish.prod.emea.cms.aldi.cx/content/aldi/emea/at/web/main/de/flugblatt.content.v1.api/content.json"
FLIPBOOK = re.compile(r"https://katalog\.hofer\.at/flipbook_kw(\d+)_(\d+)_(\d+)")


def parse_product(p: dict) -> Optional[Product]:
    """One article of the app's API as a product, or None without number, name or price."""
    price = p.get("price") or {}
    amount = price.get("amount")
    sku = str(p.get("sku") or "")
    if not sku or not p.get("name") or not isinstance(amount, (int, float)):
        return None
    current = units.cents(amount)
    unit_price, unit = units.parse_unit_price(price.get("comparisonDisplay"))
    was = units.money(price.get("wasPriceDisplay"))
    size_text = p.get("sellingSize")
    quantity, q_unit = units.parse_size(size_text)
    if (quantity is None or q_unit != unit) and unit_price:
        quantity, q_unit = round(current / unit_price, 3), unit
    slug = p.get("urlSlugText")
    asset = ((p.get("assets") or [{}])[0] or {}).get("url")
    starts = units.to_day(p.get("onSaleDate"))
    cats = p.get("categories") or []
    return Product(
        chain="hofer",
        id=sku.lstrip("0") or sku,
        name=p["name"].strip(),
        brand=p.get("brandName") or None,
        price=current,
        regular_price=was if was and was > current else None,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=bool(was and was > current) or bool(p.get("promotionKey")),
        promotion_from=starts,
        category=" / ".join(c.get("name", "") for c in cats if isinstance(c, dict) and c.get("name")) or None,
        url=f"https://www.hofer.at/produkt/{slug}-{sku.zfill(18)}" if slug else None,
        image=asset.replace("{width}", "600").replace("{slug}", slug or "p") if asset else None,
        raw=p,
    )


async def product_pages(ctx: Context, params: dict, limit: Optional[int] = None) -> AsyncIterator[dict]:
    """Yields the raw articles of a product search, page by page."""
    offset = 0
    while True:
        data = await ctx.http.get_json(
            f"{BASE}/v3/product-search", params={**WALK_IN, **params, "offset": offset, "limit": PAGE}
        )
        items = (data or {}).get("data") or []
        total = (((data or {}).get("meta") or {}).get("pagination") or {}).get("totalCount") or 0
        for item in items:
            yield item
        offset += len(items)
        if not items or offset >= total or (limit and offset >= limit):
            return


class HoferCatalog(CatalogSource):
    """Articles HOFER shows in its app."""

    name = "hofer"
    chain = "hofer"
    endpoint = "asl.api.hofer.at/commerce/v3/product-search"
    description = "HOFER assortment with today's prices, from the HOFER app's API."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Yields every article of the search without a search text, each once."""
        n, seen = 0, set()
        async for raw in product_pages(ctx, {}):
            prod = parse_product(raw)
            if prod and prod.id not in seen:
                seen.add(prod.id)
                yield prod
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the app's articles for a text."""
        out = []
        async for raw in product_pages(ctx, {"q": query}, limit=limit):
            if p := parse_product(raw):
                out.append(p)
        return out[:limit]


def parse_promotion_tree(data: dict) -> list[dict]:
    """The promotion weeks with their key, first day and themes."""
    promotions = ((data or {}).get("data") or {}).get("promotions") or []
    return [
        {
            "key": p.get("key"),
            "starts": units.to_day(p.get("onSaleDateFrom") or p.get("key")),
            "themes": [t.get("title") for t in p.get("themes") or [] if t.get("title")],
        }
        for p in promotions
        if p.get("key")
    ]


class HoferOffers(OfferSource):
    """HOFER's weekly promotions."""

    name = "hofer-aktionen"
    chain = "hofer"
    endpoint = "asl.api.hofer.at/commerce/v2/promotion-tree + product-search?promotionKey"
    description = "HOFER promotions of the current and coming weeks, with prices before they start."

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Yields the articles of every promotion week the app lists."""
        weeks = parse_promotion_tree(await ctx.http.get_json(f"{BASE}/v2/promotion-tree"))
        n = 0
        for week in weeks:
            async for raw in product_pages(ctx, {"promotionKey": week["key"]}):
                prod = parse_product(raw)
                if not prod:
                    continue
                yield Offer(
                    source=self.name,
                    chain="hofer",
                    id=f"{week['key']}:{prod.id}",
                    title=prod.name,
                    brand=prod.brand,
                    price=prod.price,
                    regular_price=prod.regular_price,
                    unit_price=prod.unit_price,
                    unit=prod.unit,
                    size_text=prod.size_text,
                    valid_from=week["starts"] or prod.promotion_from,
                    valid_to=None,
                    conditions=", ".join(week["themes"]) or None,
                    product_id=prod.id,
                    url=prod.url,
                    image=prod.image,
                    raw=raw,
                )
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return


def flipbooks(cms: dict) -> list[tuple[str, int, int]]:
    """(base url, week, year) of every flipbook the CMS mentions, newest week last."""
    text = re.sub(r"\\+/", "/", json.dumps(cms or {}))  # URLs may sit escaped inside HTML strings
    found = {}
    for m in FLIPBOOK.finditer(text):
        found[m[0]] = (m[0], int(m[1]), 2000 + int(m[2]) if int(m[2]) < 100 else int(m[2]))
    return sorted(found.values(), key=lambda f: (f[2], f[1], f[0]))


class HoferLeaflets(LeafletSource):
    """Leaflets of HOFER."""

    name = "hofer-flugblatt"
    chain = "hofer"
    endpoint = "publish.prod.emea.cms.aldi.cx + katalog.hofer.at (Publitas)"
    description = "HOFER leaflets (current and next week) with page images."

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet | Offer]:
        """Reads the leaflets hofer.at links to and leaves out weeks that are over."""
        cms = await ctx.http.get_json(CMS, ok=(404,))
        today = date.today()
        n = 0
        for url, week, year in flipbooks(cms):
            try:
                monday = date.fromisocalendar(year, week, 1)
            except ValueError:
                continue
            if monday + timedelta(days=6) < today:
                continue  # an old one still linked somewhere
            async for rec in publitas.read_publication(
                ctx,
                url,
                source=self.name,
                chain="hofer",
                leaflet_id=url.rsplit("/", 1)[-1],
                title=f"HOFER Flugblatt KW {week}",
                valid_from=monday,
                valid_to=monday + timedelta(days=5),
            ):
                yield rec
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return
