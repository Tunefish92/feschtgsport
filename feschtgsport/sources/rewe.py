"""The REWE Austria shop platform behind shop.billa.at and www.penny.at.

Both shops answer the same product-discovery API without a login:

  GET {origin}/api/product-discovery/categories/{slug}/child-properties
  GET {origin}/api/product-discovery/categories/{slug}/products?page=0&pageSize=500
  GET {origin}/api/product-discovery/products?term=milch&pageSize=48&offset=0

Prices are integer cents. A search or category answers at most 1000 hits,
so the catalogue is walked category by category, down to the leaves.

References: badlogic/heissepreise (stores/billa.js), Samxel/rabatt-mcp
(rabatt/chains/billa.py), roehrbacher/grocery-deals-android (ReweSource).
"""

from __future__ import annotations

import logging
import re
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Offer, Product
from feschtgsport.sources.base import CatalogSource, Context, OfferSource

log = logging.getLogger(__name__)

PAGE_SIZE = 500  # more is a 400
SEARCH_CAP = 1000  # hits one category or search can return

# Top level of shop.billa.at, used when the category page cannot be read.
BILLA_FALLBACK = [
    "obst-und-gemuese-13751",
    "brot-und-gebaeck-15520",
    "getraenke-13784",
    "kuehlwaren-15416",
    "tiefkuehl-15415",
    "vorratsschrank-15012",
    "suesses-und-salziges-15159",
    "drogerie-und-kosmetik-15274",
    "kueche-haushalt-und-garten-15320",
    "haustier-15672",
    "wurst-schinken-und-speck-15572",
    "baby-und-kleinkind-15671",
    "fisch-und-meeresfruechte-15573",
    "schnelle-kueche-15389",
    "fleisch-15571",
    "fleisch-wurst-und-fisch-ersatz-15215",
]

_CATEGORY_LINK = re.compile(r'/kategorie/([a-z0-9][a-z0-9-]*-\d+)(?=["/?#])')


# ----------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------
def _int(value) -> Optional[int]:
    """A whole number from a number or text; None for anything else."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
        return int(value)
    return None


def parse_product(p: dict, chain: str, origin: str) -> Optional[Product]:
    """One article of the REWE shop API as a product; None without a price (sold out)."""
    price = p.get("price") or {}
    regular = price.get("regular") or {}
    current = _int(regular.get("value"))
    if current is None or current < 0 or not p.get("sku") or not p.get("name"):
        return None  # sold out or a placeholder without a price
    standard = _int((price.get("standard") or {}).get("value"))
    crossed = _int(price.get("crossed"))
    reference = max([c for c in (standard, crossed) if c is not None], default=None)
    loyalty = _int((price.get("loyalty") or {}).get("value"))

    unit_price, unit = units.per_base(
        units.cents(_int(regular.get("perStandardizedQuantity"))),
        price.get("basePriceFactor") or 1,
        price.get("baseUnitShort"),
    )
    size_text = " ".join(str(x) for x in (p.get("amount"), p.get("volumeLabelShort")) if x) or None
    quantity, q_unit = units.normalize(p.get("amount"), p.get("volumeLabelShort"))
    if quantity is None and unit:
        # weighed goods and packs without a size: derive the size from the
        # non-promotional price and its unit price, which a multi-buy offer does not skew
        std = price.get("standard") or {}
        pair = (_int(std.get("value")), _int(std.get("perStandardizedQuantity")))
        if not all(pair):
            pair = (current, _int(regular.get("perStandardizedQuantity")))
        factor = units.number(price.get("basePriceFactor")) or 1
        if all(pair):
            quantity, q_unit = units.normalize(round(pair[0] / pair[1] * factor, 3), price.get("baseUnitShort"))
    if q_unit and unit and q_unit != unit:
        quantity = None  # "6 Stück" priced per kg: the size says nothing about the unit price

    promo_text = units.clean_text(regular.get("promotionText"))
    starts, ends = units.to_day(price.get("validityStart")), units.to_day(price.get("validityEnd"))
    on_promotion = (
        bool(p.get("inPromotion"))
        or (reference is not None and reference > current)
        or bool(promo_text)
        or bool(starts or ends)
    )
    trail = (p.get("parentCategories") or [[]])[0] or []
    images = p.get("images") or []
    image = images[0] if images and isinstance(images[0], str) else None
    badges = p.get("badges") or []
    return Product(
        chain=chain,
        id=str(p["sku"]),
        name=p["name"].strip(),
        brand=((p.get("brand") or {}).get("name") or None),
        price=units.cents(current),
        regular_price=units.cents(reference) if reference is not None and reference > current else None,
        loyalty_price=units.cents(loyalty) if loyalty is not None and loyalty < current else None,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity,
        size_text=size_text,
        on_promotion=on_promotion,
        promotion_text=promo_text,
        promotion_from=starts,
        promotion_to=ends,
        category=" / ".join(c.get("name", "") for c in trail if c.get("name")) or None,
        bio=("pp-bio" in badges) or None,
        url=f"{origin}/produkte/{p['slug']}" if p.get("slug") else None,
        image=image,
        raw=p,
    )


def product_to_offer(prod: Product, source: str) -> Offer:
    """A product on promotion as an offer; the jö price counts where there is one."""
    conditions = prod.promotion_text
    if prod.loyalty_price is not None:
        conditions = "; ".join(x for x in (conditions, "Preis mit jö") if x)
    return Offer(
        source=source,
        chain=prod.chain,
        id=prod.id,
        title=prod.name,
        brand=prod.brand,
        price=prod.loyalty_price if prod.loyalty_price is not None else prod.price,
        regular_price=prod.regular_price or (prod.price if prod.loyalty_price is not None else None),
        unit_price=prod.unit_price,
        unit=prod.unit,
        size_text=prod.size_text,
        valid_from=prod.promotion_from,
        valid_to=prod.promotion_to,
        conditions=conditions,
        requires_loyalty=prod.loyalty_price is not None,
        product_id=prod.id,
        category=prod.category,
        url=prod.url,
        image=prod.image,
        raw=prod.raw,
    )


# ----------------------------------------------------------------------
# Walking the shop
# ----------------------------------------------------------------------
class ReweShop:
    """The product API that BILLA and PENNY share, for one of the two shops."""

    def __init__(self, chain: str, origin: str, fallback_categories: list[str]):
        """Names the chain, the shop's address and the categories to use when its page is unreadable."""
        self.chain, self.origin, self.fallback = chain, origin, fallback_categories
        self.api = f"{origin}/api/product-discovery"

    async def top_categories(self, ctx: Context) -> list[str]:
        """The main categories linked on the shop's page, else the built-in list."""
        try:
            html = await ctx.http.get_text(f"{self.origin}/kategorie", headers={"accept": "text/html"})
        except SourceError as exc:
            log.warning("%s: category page unreadable (%s), using the built-in list", self.chain, exc)
            html = None
        found = list(dict.fromkeys(_CATEGORY_LINK.findall(html or "")))
        return found or list(self.fallback)

    async def children(self, ctx: Context, slug: str) -> list[str]:
        """The categories directly below one; empty at the bottom."""
        data = await ctx.http.get_json(f"{self.api}/categories/{slug}/child-properties", ok=(400, 404))
        if not isinstance(data, list):
            return []
        return [c["slug"] for c in data if isinstance(c, dict) and c.get("slug") and c["slug"] != slug]

    async def leaf_categories(self, ctx: Context) -> list[str]:
        """Every category one level below the top, or the top one itself when
        it has none. Deeper levels are only walked when a category is full."""
        leaves: list[str] = []
        for top in await self.top_categories(ctx):
            kids = await self.children(ctx, top)
            leaves += kids or [top]
        return list(dict.fromkeys(leaves))

    async def category_products(
        self, ctx: Context, slug: str, params: Optional[dict] = None, depth: int = 0
    ) -> AsyncIterator[dict]:
        """Yields the raw articles of a category.

        The API stops after a fixed number of results, so a category larger than that is
        read through its children.
        """
        page, seen = 0, 0
        while True:
            data = await ctx.http.get_json(
                f"{self.api}/categories/{slug}/products",
                params={"page": page, "pageSize": PAGE_SIZE, **(params or {})},
                ok=(400, 404),
            )
            results = (data or {}).get("results") or []
            total = (data or {}).get("total") or (data or {}).get("count") or 0
            if page == 0 and total >= SEARCH_CAP and depth < 2:
                kids = await self.children(ctx, slug)
                if kids:  # too big for one listing: walk the subcategories instead
                    for kid in kids:
                        async for p in self.category_products(ctx, kid, params, depth + 1):
                            yield p
                    return
            for p in results:
                yield p
            seen += len(results)
            page += 1
            if not results or len(results) < PAGE_SIZE or seen >= min(total or SEARCH_CAP, SEARCH_CAP):
                return

    async def listing(self, ctx: Context, params: Optional[dict] = None) -> AsyncIterator[dict]:
        """The plain product listing without a category: capped at 1000 hits,
        the fallback when no category can be found."""
        for page in range(SEARCH_CAP // PAGE_SIZE):
            data = await ctx.http.get_json(
                f"{self.api}/products", params={"page": page, "pageSize": PAGE_SIZE, **(params or {})}, ok=(400, 404)
            )
            results = (data or {}).get("results") or []
            for p in results:
                yield p
            if len(results) < PAGE_SIZE:
                return

    async def crawl(self, ctx: Context, params: Optional[dict] = None) -> AsyncIterator[dict]:
        """Yields every raw article of all categories once."""
        seen: set[str] = set()
        leaves = await self.leaf_categories(ctx)
        if not leaves:
            log.warning("%s: no categories found, reading the capped product listing", self.chain)
        streams = [self.category_products(ctx, slug, params) for slug in leaves] or [self.listing(ctx, params)]
        for stream in streams:
            async for p in stream:
                sku = p.get("sku")
                if sku and sku not in seen:
                    seen.add(sku)
                    yield p

    async def search(self, ctx: Context, term: str, limit: int) -> list[dict]:
        """The raw results for a search text, at most ``limit``."""
        out: list[dict] = []
        offset = 0
        while len(out) < limit:
            data = await ctx.http.get_json(
                f"{self.api}/products", params={"term": term, "pageSize": 48, "offset": offset}, ok=(400, 404)
            )
            results = (data or {}).get("results") or []
            out += results
            if len(results) < 48:
                break
            offset += 48
        return out[:limit]


class ReweCatalog(CatalogSource):
    """Articles of a shop with the REWE API; subclasses name the shop."""

    shop: ReweShop

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Yields the articles of all categories."""
        n = 0
        async for raw in self.shop.crawl(ctx):
            prod = parse_product(raw, self.chain, self.shop.origin)
            if prod:
                yield prod
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the shop for a text."""
        return [
            p
            for raw in await self.shop.search(ctx, query, limit)
            if (p := parse_product(raw, self.chain, self.shop.origin))
        ]


class ReweOffers(OfferSource):
    """Promotions of a shop with the REWE API; subclasses name the shop."""

    shop: ReweShop

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Yields the articles with a lower price or a jö price."""
        n = 0
        async for raw in self.shop.crawl(ctx, params={"inPromotion": "true"}):
            prod = parse_product(raw, self.chain, self.shop.origin)
            if prod and (prod.on_promotion or prod.loyalty_price is not None):
                yield product_to_offer(prod, self.name)
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return
