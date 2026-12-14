"""Gurkerl.at (Rohlik group online supermarket).

The Rohlik platform answers these without an account (the reference
clients log in only for cart and orders):
  GET www.gurkerl.at/api/v1/categories/sales/products?page=0&size=100      ids of sale items
  GET www.gurkerl.at/api/v1/products/card?products=1&products=2&categoryType=sales
  GET www.gurkerl.at/services/frontend-service/search-metadata?search=milch&offset=0&limit=20&companyId=1

References: dvejsada/rohlik_api_python, tomaspavlin/rohlik-mcp.
"""

from __future__ import annotations

import json
from typing import Any, AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Offer, Product
from feschtgsport.sources.base import CatalogSource, Context, OfferSource

ORIGIN = "https://www.gurkerl.at"
CDN = "https://cdn.gurkerl.at"
HEADERS = {"accept-language": "de-AT,de;q=0.9", "referer": ORIGIN + "/", "origin": ORIGIN}
CARD_BATCH = 50


def _amount(value: Any) -> Optional[float]:
    """12.99, "12.99", {"amount": 12.99} or {"full": 12.99}."""
    if isinstance(value, dict):
        value = value.get("amount", value.get("full", value.get("value")))
    return units.money(value)


def _image(path: Optional[str]) -> Optional[str]:
    """The full address of a picture, which the API often gives without the host."""
    if not path:
        return None
    return path if path.startswith("http") else CDN + ("" if path.startswith("/") else "/") + path


def parse_card(card: dict) -> Optional[Product]:
    """A product card of the category API as a product, or None without id, name or price."""
    pid = card.get("productId") or card.get("id")
    name = card.get("name") or card.get("productName")
    prices = card.get("prices") or {}
    sale = _amount(prices.get("salePrice"))
    original = _amount(prices.get("originalPrice"))
    price = sale if sale is not None else original
    if not pid or not name or price is None:
        return None
    image = card.get("image")
    unit_price = _amount(prices.get("unitPrice"))
    unit = units.base_unit(card.get("unit"))
    return Product(
        chain="gurkerl",
        id=str(pid),
        name=name.strip(),
        brand=card.get("brand") or None,
        price=price,
        regular_price=original if sale is not None and original and original > sale else None,
        unit_price=unit_price,
        unit=unit[0] if unit else None,
        size_text=card.get("textualAmount"),
        quantity=units.parse_size(card.get("textualAmount"))[0],
        on_promotion=sale is not None,
        promotion_to=units.to_day(prices.get("saleValidTill")),
        url=f"{ORIGIN}/{pid}",
        image=_image(image.get("path") if isinstance(image, dict) else image or card.get("imgPath")),
        raw=card,
    )


def parse_search_product(p: dict) -> Optional[Product]:
    """A search result as a product, or None without id, name or price."""
    pid, name = p.get("productId"), p.get("productName")
    price = _amount(p.get("price"))
    if not pid or not name or price is None:
        return None
    sale = next((s for s in p.get("sales") or [] if s.get("active")), None)
    sale_price = _amount(sale.get("price")) if sale else None
    return Product(
        chain="gurkerl",
        id=str(pid),
        name=name.strip(),
        brand=p.get("brand") or None,
        price=sale_price if sale_price is not None else price,
        regular_price=_amount(sale.get("originalPrice")) if sale else None,
        unit_price=_amount(p.get("pricePerUnit")),
        size_text=p.get("textualAmount"),
        on_promotion=sale is not None,
        url=f"{ORIGIN}/{pid}",
        image=_image(p.get("imgPath")),
        raw=p,
    )


class GurkerlOffers(OfferSource):
    """Articles on sale at Gurkerl.at."""

    name = "gurkerl-aktionen"
    chain = "gurkerl"
    status = "experimental"
    endpoint = "www.gurkerl.at/api/v1/categories/sales"
    description = "Every Gurkerl.at article on sale, with its sale end date."

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Collects the ids of all articles on sale, then reads their cards in groups."""
        ids: list[int] = []
        page = 0
        while True:
            data = await ctx.http.get_json(
                f"{ORIGIN}/api/v1/categories/sales/products",
                params={"page": page, "size": 100, "sort": "recommended", "filter": "", "excludeProductIds": ""},
                headers=HEADERS,
            )
            batch = (data or {}).get("productIds") or []
            new = [i for i in batch if i not in ids]
            ids += new
            page += 1
            if len(batch) < 100 or not new or (ctx.limit and len(ids) >= ctx.limit):
                break
        n = 0
        for start in range(0, len(ids), CARD_BATCH):
            chunk = ids[start : start + CARD_BATCH]
            params = [("products", str(i)) for i in chunk] + [("categoryType", "sales")]
            cards = await ctx.http.get_json(f"{ORIGIN}/api/v1/products/card", params=params, headers=HEADERS)
            for card in cards if isinstance(cards, list) else []:
                prod = parse_card(card)
                if not prod:
                    continue
                yield Offer(
                    source=self.name,
                    chain="gurkerl",
                    id=prod.id,
                    title=prod.name,
                    brand=prod.brand,
                    price=prod.price,
                    regular_price=prod.regular_price,
                    unit_price=prod.unit_price,
                    unit=prod.unit,
                    size_text=prod.size_text,
                    valid_to=prod.promotion_to,
                    product_id=prod.id,
                    url=prod.url,
                    image=prod.image,
                    raw=card,
                )
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return


class GurkerlSearch(CatalogSource):
    """Search only: Gurkerl has no listing that can be walked without knowing category ids."""

    name = "gurkerl"
    chain = "gurkerl"
    status = "experimental"
    endpoint = "www.gurkerl.at/services/frontend-service/search-metadata"
    description = "Gurkerl.at articles found by a sweep of everyday search terms."

    SWEEP = [
        "milch",
        "käse",
        "brot",
        "fleisch",
        "obst",
        "gemüse",
        "nudeln",
        "kaffee",
        "bier",
        "wein",
        "schokolade",
        "joghurt",
        "wurst",
        "tiefkühl",
        "getränke",
        "drogerie",
    ]

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Searches for the configured terms and everyday words; gives up after three failures in a row."""
        n, seen, failures = 0, set(), 0
        for term in dict.fromkeys([*ctx.terms, *self.SWEEP]):
            try:
                found = await self.search(ctx, term, 200)
                failures = 0
            except SourceError:
                failures += 1
                if failures >= 3:
                    raise
                continue
            for prod in found:
                if prod.id not in seen:
                    seen.add(prod.id)
                    yield prod
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the shop for a text."""
        data = await ctx.http.get_json(
            f"{ORIGIN}/services/frontend-service/search-metadata",
            headers=HEADERS,
            params={
                "search": query,
                "offset": 0,
                "limit": limit + 5,
                "companyId": 1,
                "filterData": json.dumps({"filters": []}),
                "canCorrect": "true",
            },
        )
        products = ((data or {}).get("data") or {}).get("productList") or []
        products = [p for p in products if not any(b.get("slug") == "promoted" for b in p.get("badge") or [])]
        return [p for raw in products if (p := parse_search_product(raw))][:limit]
