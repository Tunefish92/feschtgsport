"""dm drogerie markt Austria.

The product search for programs answers without a login:
  GET product-search.services.dmtech.com/at/search/crawl?pageSize=60&currentPage=0&allCategories.id=010000
Articles are keyed by GTIN (as Heisse Preise did, so its history joins up).
It allows about two calls in a row before it answers 429, so calls are spaced
(see http.HOST_GAP) and 429s are waited out. The catalogue is read one top
category at a time. dm runs no promotions in its prices ("Dauerpreise").

References: Samxel/rabatt-mcp (rabatt/chains/dm.py, current answer shape),
badlogic/heissepreise (stores/dm.js, older answer shape and categories).
"""

from __future__ import annotations

from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.models import Product
from feschtgsport.sources.base import CatalogSource, Context

SEARCH = "https://product-search.services.dmtech.com/at/search/crawl"
PRODUCT_URL = "https://www.dm.at/p/d/{dan}"
PAGE = 60
# dm's top categories: make-up, care, health, baby, home, food, pets
TOP_CATEGORIES = ["010000", "020000", "030000", "040000", "050000", "060000", "070000"]


def parse_product(p: dict) -> Optional[Product]:
    dan = p.get("dan")
    gtin = p.get("gtin")
    tile = p.get("tileData") or {}
    if tile:  # the answer shape since 2025
        price_box = tile.get("price") or {}
        price = units.money(((price_box.get("price") or {}).get("current") or {}).get("value"))
        previous = units.money(((price_box.get("price") or {}).get("previous") or {}).get("value"))
        info = (price_box.get("tileInfos") or [None])[0]
        size_text = info.split("(")[0].strip() if info else None
        unit_price, unit = units.parse_unit_price(info)
        quantity, q_unit = units.parse_size(size_text)
        name = p.get("title") or (tile.get("title") or {}).get("headline")
        image = ((tile.get("images") or [{}])[0] or {}).get("src") if tile.get("images") else None
    else:     # the older shape
        price = units.money((p.get("price") or {}).get("value"))
        previous = None
        quantity, q_unit = units.normalize(p.get("netQuantityContent") or p.get("basePriceQuantity"),
                                           p.get("contentUnit") or p.get("basePriceUnit"))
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
        chain="dm", id=str(gtin or dan), name=name.strip(), brand=brand, price=price,
        regular_price=previous if previous and previous > price else None,
        unit_price=unit_price, unit=unit, quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text, on_promotion=bool(previous and previous > price),
        gtin=str(gtin) if gtin else None,
        bio=True if brand == "dmBio" or name.startswith(("Bio ", "Bio-")) else None,
        url=PRODUCT_URL.format(dan=dan) if dan else None, image=image, raw=p,
    )


class DmCatalog(CatalogSource):
    name = "dm"
    chain = "dm"
    endpoint = "product-search.services.dmtech.com/at/search/crawl"
    description = "Full dm Austria assortment with prices and GTIN barcodes (slow: dm rate-limits)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        n, seen = 0, set()
        for category in TOP_CATEGORIES:
            page, read = 0, 0
            while True:
                data = await ctx.http.get_json(SEARCH, params={"pageSize": PAGE, "currentPage": page,
                                                               "allCategories.id": category}, ok=(400, 404))
                products = (data or {}).get("products") or []
                total = (data or {}).get("count") or 0
                for raw in products:
                    prod = parse_product(raw)
                    if prod and prod.id not in seen:
                        seen.add(prod.id)
                        yield prod
                        n += 1
                        if ctx.limit and n >= ctx.limit:
                            return
                read += len(products)
                page += 1
                if not products or read >= total:
                    break

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        data = await ctx.http.get_json(SEARCH, params={"query": query, "pageSize": min(limit, PAGE),
                                                       "currentPage": 0})
        return [p for raw in (data or {}).get("products") or [] if (p := parse_product(raw))][:limit]
