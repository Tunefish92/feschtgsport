"""MPREIS (Tyrol, Salzburg, Carinthia, Upper Austria).

The shop at mpreis.at searches through Typesense behind its own proxy, which
answers without a key:
  GET data-hub.mpreis.at/typesense-proxy/collections/products/documents/search
      ?q=*&query_by=name&per_page=250&page=1
      &filter_by=$product_store_data(storeId:=`8450`)
      &include_fields=...,$product_store_data(sitePrice,strategy:nest_array)
Prices belong to a market; 8450 is the one the shop uses for visitors who have
not picked theirs. `sitePrice` holds `effective`, `original`, `promotionType`
and, for multi-buys, `wholesale.minQuantity`.

Until 2024 the shop used Algolia (badlogic/heissepreise, stores/mpreis.js);
the article numbers are the same.
"""

from __future__ import annotations

from typing import Any, AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.models import Offer, Product
from feschtgsport.sources.base import CatalogSource, Context

SEARCH = "https://data-hub.mpreis.at/typesense-proxy/collections/products/documents/search"
MARKET = "8450"
PAGE = 250  # Typesense's own upper limit
MAX_PAGES = 200
FIELDS = "code,name,description,categories,image,mixins,prices,$product_store_data(sitePrice,strategy:nest_array)"


def _dig(record: Any, *path: str) -> Any:
    """Follows keys into nested objects; None as soon as one is missing."""
    for key in path:
        if not isinstance(record, dict):
            return None
        record = record.get(key)
    return record


def _promotion_text(site_price: dict) -> Optional[str]:
    """The promotion in words, "In der Menge billiger, ab 2 Stück"."""
    minimum = units.number(_dig(site_price, "wholesale", "minQuantity"))
    parts = [units.clean_text(site_price.get("promotionType")), f"ab {minimum:g} Stück" if minimum else None]
    return ", ".join(part for part in parts if part) or None


def parse_document(document: dict) -> Optional[Product]:
    """One search document as a product; None when the market has no price for it."""
    code = document.get("code") or document.get("id")
    stores = document.get("product_store_data") or []
    site_price = _dig(stores[0], "sitePrice") if stores else None
    price = units.money(_dig(site_price, "effective"))
    if not code or price is None:
        return None

    original = units.money(site_price.get("original"))
    regular = original if original and original > price else None
    promotion_text = _promotion_text(site_price)
    size_text = _dig(document, "mixins", "productCustomAttributes", "packagingUnit")
    quantity, size_unit = units.parse_size(size_text)
    unit_price, unit = units.per_base(
        units.number(site_price.get("base")),
        _dig(document, "prices", "base", "unit", "quantity") or 1,
        _dig(document, "prices", "base", "unit", "code"),
    )
    if unit_price is None:
        unit_price, unit = units.unit_price_of(price, quantity, size_unit), size_unit

    properties = _dig(document, "mixins", "mpreisAttributes", "properties") or []
    categories = [name for name in document.get("categories") or [] if name != "ProductRoot"]
    return Product(
        chain="mpreis",
        id=str(code),
        name=str(document.get("name") or code).strip(),
        brand=units.clean_text(_dig(document, "mixins", "markantAttributes", "data", "description", "brandName")),
        price=price,
        regular_price=regular,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if size_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=regular is not None or promotion_text is not None,
        promotion_text=promotion_text,
        gtin=_dig(document, "mixins", "markantAttributes", "data", "gtin"),
        category=" / ".join(reversed(categories)) or None,
        bio="BIO" in properties or None,
        url=f"https://www.mpreis.at/shop/p/{code}",
        image=document.get("image"),
        raw=document,
    )


async def _search(ctx: Context, query: str, page: int, per_page: int) -> tuple[list[dict], int]:
    """One result page: its documents and how many articles match in total."""
    data = await ctx.http.get_json(
        SEARCH,
        params={
            "q": query,
            "query_by": "name",
            "filter_by": f"$product_store_data(storeId:=`{MARKET}`)",
            "include_fields": FIELDS,
            "per_page": per_page,
            "page": page,
            "enable_curations": "false",
        },
    )
    hits = (data or {}).get("hits") or []
    return [hit["document"] for hit in hits if hit.get("document")], (data or {}).get("found") or 0


class MpreisCatalog(CatalogSource):
    """The MPREIS online assortment; reduced articles come out as offers as well."""

    name = "mpreis"
    chain = "mpreis"
    endpoint = "data-hub.mpreis.at/typesense-proxy"
    description = "MPREIS online assortment with today's prices (about 13,000 articles); promotions as offers too."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product | Offer]:
        """Reads the whole assortment, 250 articles per request."""
        count, read = 0, 0
        for page in range(1, MAX_PAGES + 1):
            documents, found = await _search(ctx, "*", page, PAGE)
            for document in documents:
                product = parse_document(document)
                if not product:
                    continue
                yield product
                if product.on_promotion:
                    yield Offer.from_product(product, self.name)
                count += 1
                if ctx.limit and count >= ctx.limit:
                    return
            read += len(documents)
            if not documents or read >= found:
                return

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Articles whose name matches the query."""
        documents, _ = await _search(ctx, query, 1, min(limit, PAGE))
        return [product for document in documents if (product := parse_document(document))]
