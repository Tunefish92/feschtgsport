"""SPAR, EUROSPAR, INTERSPAR and Maximarkt.

Two APIs, both without a login:

* The FactFinder search behind interspar.at, which can list the whole
  assortment in a few pages (catalogue):
    GET search-spar.spar-ics.com/fact-finder/rest/v4/search/products_lmos_at?query=*&q=*&page=1&hitsPerPage=2000
* The SPAR app API (promotions, live search and leaflets):
    GET api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public/productworld/productsearch/{page}
        ?query=&smartSearch=false&filter=inAngebot:true      (32 hits a page, pages from 1)
    GET .../public/catalog                                     (leaflets per province)

References: badlogic/heissepreise (stores/spar.js, FactFinder),
Samxel/rabatt-mcp (rabatt/chains/spar.py, app API).
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any, AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.regions import province_name
from feschtgsport.sources import pages
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource, OfferSource

log = logging.getLogger(__name__)

FACTFINDER = "https://search-spar.spar-ics.com/fact-finder/rest/v4/search/products_lmos_at"
APP = "https://api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public"
APP_HEADERS = {
    "sp-app-version": "2.14.0",
    "sp-app-language": "de",
    "sp-device-os-type": "android",
    "sp-device-type": "phone",
    "sp-build": "GooglePlay",
}
FF_PAGE = 2000
APP_PAGE = 32
MAX_LEAFLET_DAYS = 31  # longer "leaflets" are magazines and the party-service folder


# ----------------------------------------------------------------------
# FactFinder (catalogue)
# ----------------------------------------------------------------------
def _mv(values: dict, *keys: str) -> Any:
    for k in keys:
        v = values.get(k)
        if v not in (None, "", []):
            return v
    return None


def _ff_unit_price(text: Optional[str]) -> tuple[Optional[float], Optional[str]]:
    """ "2.84€/kg", "€ 1,42/L", "1,42 € / 1 l" -> (2.84, "kg")."""
    if not text:
        return None, None
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*€?\s*/\s*(\d+(?:[.,]\d+)?)?\s*([a-zA-Zä]+)", text.replace("€ ", "€"))
    if not m:
        return units.parse_unit_price(text)
    return units.per_base(units.money(m[1]), m[2] or 1, m[3])


def parse_factfinder(hit: dict) -> Optional[Product]:
    v = hit.get("masterValues") or hit
    pid = _mv(v, "product-number", "code", "id")
    price = units.money(_mv(v, "price", "best-price"))
    if not pid or price is None:
        return None
    title = _mv(v, "title", "brand") or ""
    desc = _mv(v, "short-description", "name") or ""
    name = " ".join(x for x in (title, desc) if x).strip() or str(pid)
    size_text = _mv(v, "short-description-3", "short-description-2", "sales-unit")
    unit_price, unit = _ff_unit_price(_mv(v, "price-per-unit", "comparison-price"))
    if v.get("quantity-selector") and unit_price:
        # weighed goods: "price" is per piece of the selector, the unit price is the real one
        price = unit_price if unit == "kg" else price
    quantity, q_unit = units.parse_size(size_text or desc)
    if (quantity is None or q_unit != unit) and unit_price:
        quantity, q_unit = round(price / unit_price, 3), unit
    regular = units.money(_mv(v, "regular-price", "price-regular", "strike-price", "old-price"))
    promo_text = _mv(v, "promotion-text", "aktions-text", "badge-text")
    on_promo = bool(_mv(v, "is-on-promotion", "promotion", "in-angebot")) or bool(regular and regular > price)
    url = _mv(v, "url")
    if isinstance(url, str) and url.startswith("/"):
        url = "https://www.interspar.at" + url
    image = _mv(v, "image-url", "image")
    category = _mv(v, "category-name", "category-path")
    return Product(
        chain="spar",
        id=str(pid),
        name=name,
        brand=title or None,
        price=price,
        regular_price=regular if regular and regular > price else None,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=on_promo,
        promotion_text=promo_text if isinstance(promo_text, str) else None,
        gtin=str(_mv(v, "ean", "gtin", "ean-number")) if _mv(v, "ean", "gtin", "ean-number") else None,
        category=" / ".join(category) if isinstance(category, list) else category,
        bio=(v.get("biolevel") == "Bio") if v.get("biolevel") is not None else None,
        url=url if isinstance(url, str) else None,
        image=image if isinstance(image, str) else None,
        raw=hit,
    )


# ----------------------------------------------------------------------
# App API (promotions, search, leaflets)
# ----------------------------------------------------------------------
def _app_money(m) -> Optional[float]:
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


def parse_app_item(p: dict) -> Optional[Product]:
    price = p.get("price") or p.get("storePrice") or {}
    current = _app_money(price.get("calculatedPrice"))
    if current is None or not p.get("id"):
        return None  # pre-order items and ads come without a price
    unit_price, unit = units.per_base(
        _app_money(price.get("comparisonPrice_price")),
        price.get("comparisonPrice_quantity"),
        price.get("comparisonPrice_unit"),
    )
    savings = _app_money(price.get("savings")) or 0
    regular = round(current + savings, 2) if savings > 0 else None
    size_text = p.get("name3") or p.get("quantity")
    quantity, q_unit = units.parse_size(size_text)
    starts, ends = _find_dates(price)
    promo_text = units.clean_text(price.get("aktionsText") or price.get("promotionText") or p.get("badgeText"))
    on_promo = (
        bool(price.get("inAngebot") or price.get("hasAktionsPrice") or price.get("isPreisGesenkt"))
        or regular is not None
    )
    images = p.get("images") or []
    image = images[0].get("url") if images and isinstance(images[0], dict) else None
    return Product(
        chain="spar",
        id=str(p["id"]),
        name=(p.get("name2") or p.get("description") or "").strip() or str(p["id"]),
        brand=p.get("name1") or p.get("title"),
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
        image=image,
        raw=p,
    )


async def app_search(
    ctx: Context, query: str, *, on_sale: bool = False, limit: Optional[int] = None
) -> AsyncIterator[dict]:
    params: dict = {"query": query, "smartSearch": "false"}
    if on_sale:
        params["filter"] = "inAngebot:true"
    page, seen = 1, 0
    while True:
        data = (
            await ctx.http.get_json(
                f"{APP}/productworld/productsearch/{page}", params=params, headers=APP_HEADERS, ok=(404,)
            )
            or {}
        )
        items = data.get("items") or []
        total = data.get("totalHits") or 0
        for item in items:
            yield item
        seen += len(items)
        page += 1
        if not items or seen >= total or (limit and seen >= limit):
            return


class SparCatalog(CatalogSource):
    name = "spar"
    chain = "spar"
    endpoint = "search-spar.spar-ics.com/fact-finder"
    description = "Full SPAR/INTERSPAR online assortment with today's prices (about 30,000 articles)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        n, page, seen_ids = 0, 1, set()
        while True:
            data = await ctx.http.get_json(
                FACTFINDER, params={"query": "*", "q": "*", "page": page, "hitsPerPage": FF_PAGE}
            )
            hits = (data or {}).get("hits") or []
            if isinstance(hits, dict):
                hits = hits.get("hits") or []
            before = len(seen_ids)
            for hit in hits:
                prod = parse_factfinder(hit)
                if prod and prod.id not in seen_ids:
                    seen_ids.add(prod.id)
                    yield prod
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return
            paging = (data or {}).get("paging") or {}
            last = paging.get("pageCount") or paging.get("lastPage")
            if not hits or len(hits) < FF_PAGE or (last and page >= last) or len(seen_ids) == before:
                return  # the last page, or the API ignored `page` and sent the same hits again
            page += 1

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        out = []
        async for item in app_search(ctx, query, limit=limit):
            if p := parse_app_item(item):
                out.append(p)
            if len(out) >= limit:
                break
        return out


class SparOffers(OfferSource):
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
    name = "spar-flugblatt"
    chain = "spar"
    endpoint = "api-scp.spar-ics.com …/public/catalog"
    description = "Current and upcoming SPAR, EUROSPAR and INTERSPAR leaflets for your province."

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet]:
        data = await ctx.http.get_json(f"{APP}/catalog", headers=APP_HEADERS)
        today = date.today()
        for leaflet in parse_catalog(data, province_name(ctx.plz)):
            if leaflet.valid_to and leaflet.valid_to < today:
                continue
            if leaflet.url and not leaflet.page_images:
                images, pdf = await pages.resolve(ctx, leaflet.url)
                leaflet.page_images = images or None
                leaflet.pdf_url = leaflet.pdf_url or pdf
                leaflet.pages = leaflet.pages or (len(images) if images else None)
            yield leaflet
