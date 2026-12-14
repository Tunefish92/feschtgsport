"""dm drogerie markt Austria.

The product search for programs answers without a login:
  GET product-search.services.dmtech.com/at/search/crawl?pageSize=1000&currentPage=0&allCategories.id=010000
Articles are keyed by GTIN (as Heisse Preise did, so its history joins up).
It allows about seven calls a minute before it answers 429, but up to 1000
articles per call, so calls are large and spaced (see http.HOST_GAP). The catalogue is read one top
category at a time. dm runs no promotions in its prices ("Dauerpreise").

References: Samxel/rabatt-mcp (rabatt/chains/dm.py, current answer shape),
badlogic/heissepreise (stores/dm.js, older answer shape and categories).
"""

from __future__ import annotations

import logging
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Product
from feschtgsport.sources.base import CatalogSource, Context

log = logging.getLogger(__name__)

SEARCH = "https://product-search.services.dmtech.com/at/search/crawl"
PRODUCT_URL = "https://www.dm.at/p/d/{dan}"
PAGE = 1000  # the most one answer holds
# dm's top categories: make-up, care, health, baby, home, food, pets
TOP_CATEGORIES = ["010000", "020000", "030000", "040000", "050000", "060000", "070000"]


def _size_from_title(title: Optional[str]) -> Optional[str]:
    """dm ends its titles with the size ("Profifeile sortiert, 1 St"); most articles print it nowhere else."""
    tail = (title or "").rpartition(",")[2].strip()
    return tail if units.parse_size(tail)[0] else None


def parse_product(p: dict) -> Optional[Product]:
    """One search result as a product, in the current or the older answer shape."""
    dan = p.get("dan")
    gtin = p.get("gtin")
    tile = p.get("tileData") or {}
    if tile:  # the answer shape since 2025
        price_box = tile.get("price") or {}
        price = units.money(((price_box.get("price") or {}).get("current") or {}).get("value"))
        previous = units.money(((price_box.get("price") or {}).get("previous") or {}).get("value"))
        info = (price_box.get("tileInfos") or [None])[0]
        size_text = info.split("(")[0].strip() if info else _size_from_title(p.get("title"))
        unit_price, unit = units.parse_unit_price(info)
        quantity, q_unit = units.parse_size(size_text)
        if unit_price is None:
            unit_price, unit = units.unit_price_of(price, quantity, q_unit), q_unit
        name = p.get("title") or (tile.get("title") or {}).get("tileHeadline")
        first_image = (tile.get("images") or [{}])[0] or {}
        image = first_image.get("tileSrc") or first_image.get("src")
    else:  # the older shape
        price = units.money((p.get("price") or {}).get("value"))
        previous = None
        quantity, q_unit = units.normalize(
            p.get("netQuantityContent") or p.get("basePriceQuantity"), p.get("contentUnit") or p.get("basePriceUnit")
        )
        size_text = " ".join(str(x) for x in (p.get("netQuantityContent"), p.get("contentUnit")) if x) or None
        unit_price, unit = (units.unit_price_of(price, quantity, q_unit), q_unit) if quantity else (None, None)
        name = p.get("title") or p.get("name")
        image = (p.get("imageUrlTemplates") or [None])[0]
        if image:
            image = image.replace("{transformations}", "f_auto,q_auto,w_600")
    if not dan and not gtin or price is None or not name:
        return None
    brand = p.get("brandName")
    return Product(
        chain="dm",
        id=str(gtin or dan),
        name=name.strip(),
        brand=brand,
        price=price,
        regular_price=previous if previous and previous > price else None,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=bool(previous and previous > price),
        gtin=str(gtin) if gtin else None,
        bio=True if brand == "dmBio" or name.startswith(("Bio ", "Bio-")) else None,
        url=PRODUCT_URL.format(dan=dan) if dan else None,
        image=image,
        raw=p,
    )


async def _category(ctx: Context, category: str) -> AsyncIterator[Product]:
    """Every article of one top category."""
    page, read = 0, 0
    while True:
        data = await ctx.http.get_json(
            SEARCH, params={"pageSize": PAGE, "currentPage": page, "allCategories.id": category}, ok=(400, 404)
        )
        records = (data or {}).get("products") or []
        for record in records:
            if product := parse_product(record):
                yield product
        read += len(records)
        page += 1
        if not records or read >= ((data or {}).get("count") or 0):
            return


class DmCatalog(CatalogSource):
    """The dm Austria assortment, one top category after the other."""

    name = "dm"
    chain = "dm"
    endpoint = "product-search.services.dmtech.com/at/search/crawl"
    description = "Full dm Austria assortment with prices and GTIN barcodes (slow: dm rate-limits)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Reads all categories. One that fails is skipped; the error is raised at the end, so the run shows it."""
        seen: set[str] = set()
        failure: Optional[SourceError] = None
        for category in TOP_CATEGORIES:
            try:
                async for product in _category(ctx, category):
                    if product.id in seen:
                        continue
                    seen.add(product.id)
                    yield product
                    if ctx.limit and len(seen) >= ctx.limit:
                        return
            except SourceError as exc:
                log.warning("dm: category %s stopped: %s", category, exc)
                failure = exc
        if failure:
            raise failure

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """A live search in dm's shop."""
        data = await ctx.http.get_json(SEARCH, params={"query": query, "pageSize": min(limit, PAGE), "currentPage": 0})
        return [product for raw in (data or {}).get("products") or [] if (product := parse_product(raw))][:limit]
