"""LIDL Austria.

* Products: the search API behind lidl.at (no login).
    GET www.lidl.at/q/api/search?q=butter&assortment=AT&locale=de_AT&version=v2.0.0&fetchsize=48&offset=0
    Accept: application/mindshift.search+json;version=2
  Prices sit per price region; the default region's price is used. LIDL has
  no full online grocery listing, so the catalogue is a sweep over search
  terms (status experimental).
* Weekly store offers: the LIDL Plus app API, per store, without an account.
    GET stores.lidlplus.com/api/v4/AT                    every store (storeKey, postalCode, ...)
    GET offers.lidlplus.com/app/api/v4/AT/{storeKey}/offers
  It checks the TLS fingerprint, so it goes through curl_cffi when installed.
* Leaflets: the Schwarz group leaflet service.
    GET endpoints.leaflets.schwarz/v4/overview/?region_id=0&client_locale=lidl/de-AT
        categories[].subcategories[].flyers[]: id, title, name, offerStartDate, pdfUrl, flyerJson, ...
    GET endpoints.leaflets.schwarz/v4/flyer?version=4&flyer_identifier=...&client=lidl
        flyer.pages[]: number, image (1200 px), zoom (2400 px), thumbnail
  The PDFs run past 100 MB, so the view uses the page images.

References: roehrbacher/grocery-deals-android (LidlSource), FaserF/ha-lidl
(LIDL Plus offers), cata-log-hub docs (leaflets.schwarz).
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources.base import CatalogSource, Context, LeafletSource, OfferSource

log = logging.getLogger(__name__)

SEARCH = "https://www.lidl.at/q/api/search"
SEARCH_HEADERS = {"accept": "application/mindshift.search+json;version=2"}
SEARCH_PAGE = 48
MAX_FAILURES = 3
STORES = "https://stores.lidlplus.com/api/v4/AT"
OFFERS = "https://offers.lidlplus.com/app/api/v4/AT/{store}/offers"
APP_VERSION = "17.0.5"
APP_HEADERS = {
    "accept-language": "de-AT",
    "user-agent": f"LidlPlus/{APP_VERSION} Android okhttp/4.12.0",
    "x-client-version": APP_VERSION,
    "x-client-platform": "android",
}
LEAFLETS = "https://endpoints.leaflets.schwarz/v4/overview/"

# Food and drugstore words for the catalogue sweep; the search caps each at a few hundred hits.
SWEEP = [
    "milch",
    "joghurt",
    "käse",
    "butter",
    "brot",
    "gebäck",
    "fleisch",
    "wurst",
    "schinken",
    "fisch",
    "obst",
    "gemüse",
    "salat",
    "nudeln",
    "reis",
    "mehl",
    "zucker",
    "kaffee",
    "tee",
    "schokolade",
    "kekse",
    "chips",
    "saft",
    "wasser",
    "bier",
    "wein",
    "limonade",
    "tiefkühl",
    "pizza",
    "eis",
    "müsli",
    "aufstrich",
    "öl",
    "essig",
    "gewürz",
    "sauce",
    "konserve",
    "suppe",
    "ei",
    "topfen",
    "sahne",
    "bio",
    "vegan",
    "baby",
    "tiernahrung",
    "waschmittel",
    "spülmittel",
    "duschgel",
    "shampoo",
    "zahnpasta",
    "toilettenpapier",
    "küchenrolle",
]


# ----------------------------------------------------------------------
# Search API
# ----------------------------------------------------------------------
def _price_block(block: Any) -> dict:
    """The dict that holds the price, whether it is nested once more or not; empty for anything else."""
    if isinstance(block, dict) and isinstance(block.get("price"), dict):
        return block["price"]
    return block if isinstance(block, dict) else {}


def _default_region(data: dict) -> Optional[str]:
    """The price region marked as default, else the first one."""
    regions = data.get("regionsV2") or {}
    for key, region in regions.items():
        if isinstance(region, dict) and region.get("isDefault"):
            return key
    prices = data.get("regionsPrices") or {}
    return next(iter(prices), None)


def parse_search_item(item: dict) -> Optional[Product]:
    """One search result as a product, or None without title, number or price."""
    data = ((item.get("gridbox") or {}).get("data")) or item.get("data") or item
    title = units.clean_text(data.get("fullTitle") or data.get("title"))
    path = data.get("canonicalUrl") or data.get("canonicalPath") or ""
    m = re.search(r"/p(\d+)", path)
    pid = str(data.get("erpNumber") or data.get("productId") or (m[1] if m else "")) or None
    if not title or not pid:
        return None
    region = (data.get("regionsPrices") or {}).get(_default_region(data) or "", {})
    current = _price_block(region.get("currentPrice")) or _price_block(data.get("price"))
    plus = _price_block(region.get("currentLidlPlusPrice"))
    price = units.money(current.get("price"))
    plus_price = units.money(plus.get("price")) if plus else None
    if price is None and plus_price is None:
        return None
    discount = current.get("discount") or {}
    old = units.money(current.get("oldPrice")) or units.money(discount.get("deletedPrice"))
    unit_price, unit = units.parse_unit_price((current.get("basePrice") or {}).get("text"))
    size_text = units.clean_text((current.get("packaging") or {}).get("text"))
    quantity, q_unit = units.parse_size(size_text)
    badges = [
        b.get("text")
        for b in ((data.get("stockAvailability") or {}).get("badgeInfo") or {}).get("badges") or []
        if isinstance(b, dict) and b.get("text")
    ]
    # the in-store window of a promotional article, else the price's own validity
    window = ((data.get("stockAvailability") or {}).get("badgeInfoV2") or [{}])[0] or {}
    starts = units.to_day(window.get("validFrom")) or units.to_day(current.get("startDate"))
    ends = units.to_day(window.get("validUntil")) or units.to_day(current.get("endDate"))
    promo_text = units.clean_text(discount.get("discountText")) or (badges[0] if badges else None)
    image = data.get("image") or (data.get("imageList") or [None])[0]
    return Product(
        chain="lidl",
        id=pid,
        name=title,
        brand=((data.get("brand") or {}).get("name") or None),
        price=price if price is not None else plus_price,
        regular_price=old if old and price and old > price else None,
        loyalty_price=plus_price if plus_price is not None and price is not None and plus_price < price else None,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if q_unit == unit or not unit else None,
        size_text=size_text,
        on_promotion=bool(old and price and old > price) or bool(discount) or bool(badges),
        promotion_text=promo_text,
        promotion_from=starts,
        promotion_to=ends,
        url=f"https://www.lidl.at{path}" if path.startswith("/") else (path or None),
        image=image if isinstance(image, str) else None,
        raw=data,
    )


async def search_pages(ctx: Context, query: str, limit: int) -> AsyncIterator[dict]:
    """Yields the raw results of a search, page by page, up to ``limit``."""
    offset = 0
    while offset < limit:
        data = await ctx.http.get_json(
            SEARCH,
            params={
                "q": query,
                "assortment": "AT",
                "locale": "de_AT",
                "version": "v2.0.0",
                "fetchsize": SEARCH_PAGE,
                "offset": offset,
            },
            headers=SEARCH_HEADERS,
            ok=(400, 404),
        )
        items = (data or {}).get("items") or []
        for item in items:
            yield item
        total = (data or {}).get("numFound") or 0
        offset += len(items)
        if len(items) < SEARCH_PAGE or (total and offset >= total):
            return


class LidlCatalog(CatalogSource):
    """Articles found by searching lidl.at."""

    name = "lidl"
    chain = "lidl"
    status = "experimental"
    endpoint = "www.lidl.at/q/api/search"
    description = "LIDL articles found by a sweep of everyday search terms (LIDL has no full online listing)."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Searches for the configured terms and everyday words and yields each article once."""
        n, seen, failures = 0, set(), 0
        for term in dict.fromkeys([*ctx.terms, *SWEEP]):
            try:
                async for item in search_pages(ctx, term, 480):
                    prod = parse_search_item(item)
                    if prod and prod.id not in seen:
                        seen.add(prod.id)
                        yield prod
                        n += 1
                        if ctx.limit and n >= ctx.limit:
                            return
                failures = 0
            except SourceError as exc:
                failures += 1
                log.warning("lidl: search %r failed: %s", term, exc)
                if failures >= MAX_FAILURES:
                    raise  # the API is down or has changed: stop instead of trying every term

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches lidl.at for a text."""
        out = []
        async for item in search_pages(ctx, query, limit):
            if p := parse_search_item(item):
                out.append(p)
        return out[:limit]


# ----------------------------------------------------------------------
# LIDL Plus offers
# ----------------------------------------------------------------------
def pick_store(stores: list[dict], plz: str, wanted: Optional[str] = None) -> Optional[dict]:
    """The configured store, else one in the postcode, else one in its area."""
    stores = [s for s in stores or [] if isinstance(s, dict) and s.get("storeKey")]
    if wanted:
        for s in stores:
            if s["storeKey"] == wanted:
                return s
    for prefix in (plz, plz[:3], plz[:2], plz[:1]):
        hits = [s for s in stores if str(s.get("postalCode") or "").startswith(prefix)]
        if hits:
            return sorted(hits, key=lambda s: str(s.get("postalCode")))[0]
    return stores[0] if stores else None


def parse_lidlplus_offer(o: dict, store: dict) -> Optional[Offer]:
    """One offer of the Lidl Plus app, or None without title or id."""
    title = units.clean_text(o.get("title"))
    if not title or not o.get("id"):
        return None
    box = o.get("priceBox") or {}
    price = box.get("largePartNumeric")
    price = float(price) if isinstance(price, (int, float)) else units.money(box.get("largePartString"))
    old = box.get("smallPartNumeric")
    old = float(old) if isinstance(old, (int, float)) else units.money(box.get("smallPartString"))
    unit_price, unit = units.parse_unit_price(o.get("pricePerUnit"))
    offer_type = o.get("offerType") or ""
    message = units.clean_text(box.get("discountMessage"))
    return Offer(
        source="lidl-plus",
        chain="lidl",
        id=str(o["id"]),
        title=title,
        brand=units.clean_text(o.get("brand")),
        price=price,
        regular_price=old if old and price and old > price else None,
        unit_price=unit_price,
        unit=unit,
        size_text=units.clean_text(o.get("packaging")),
        valid_from=units.to_day(o.get("startValidityDate")),
        valid_to=units.to_day(o.get("endValidityDate")),
        conditions=message,
        requires_loyalty="plus" in offer_type.lower() or "lidl plus" in (message or "").lower(),
        region=f"{store.get('storeKey')} {store.get('locality') or ''}".strip(),
        category=o.get("category"),
        image=o.get("imageUrl"),
        raw=o,
    )


class LidlPlusOffers(OfferSource):
    """This week's offers of one Lidl store."""

    name = "lidl-plus"
    chain = "lidl"
    endpoint = "offers.lidlplus.com/app/api/v4/AT/{store}/offers"
    description = (
        "This week's LIDL store offers, including LIDL Plus prices, for one store "
        "(FESCHTGSPORT_LIDL_STORE or the first store in your postcode)."
    )

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Picks the store for the postcode (or the configured one) and yields its offers."""
        stores = await ctx.http.get_json(STORES, headers=APP_HEADERS, impersonate=True)
        store = pick_store(stores if isinstance(stores, list) else [], ctx.plz, ctx.lidl_store)
        if not store:
            log.warning("lidl-plus: no store found")
            return
        data = await ctx.http.get_json(OFFERS.format(store=store["storeKey"]), headers=APP_HEADERS, impersonate=True)
        n = 0
        for o in (data or {}).get("offers") or []:
            offer = parse_lidlplus_offer(o, store)
            if offer:
                yield offer
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return


# ----------------------------------------------------------------------
# Leaflets
# ----------------------------------------------------------------------
def _walk(obj: Any):
    """Yields every dict inside nested JSON, the outermost first."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def parse_overview(data: Any) -> list[Leaflet]:
    """Every flyer in the overview: categories[] -> subcategories[] -> flyers[].
    Travel brochures (LIDL Reisen) are left out."""
    out, seen = [], set()
    for category in (data or {}).get("categories") or []:
        if "reise" in str(category.get("name", "")).lower():
            continue
        for d in _walk(category):
            if not ("flyerJson" in d or "pdfUrl" in d or "flyerUrlAbsolute" in d):
                continue
            ident = d.get("id") or d.get("flyerIdentifier")
            if not ident or ident in seen:
                continue
            seen.add(ident)
            title = " ".join(x for x in (d.get("title"), d.get("name")) if isinstance(x, str) and x).strip()
            url = d.get("flyerUrlAbsolute")
            out.append(
                Leaflet(
                    source="lidl-flugblatt",
                    chain="lidl",
                    id=str(ident),
                    title=f"LIDL {title}".strip(),
                    valid_from=units.to_day(d.get("offerStartDate") or d.get("startDate")),
                    valid_to=units.to_day(d.get("offerEndDate") or d.get("endDate")),
                    url=url if isinstance(url, str) else None,
                    pdf_url=d.get("pdfUrl") if isinstance(d.get("pdfUrl"), str) else None,
                    cover=d.get("thumbnailUrl") if isinstance(d.get("thumbnailUrl"), str) else None,
                    raw={"flyerJson": d.get("flyerJson")},
                )
            )
    return out


def flyer_pages(data: Any) -> list[str]:
    """Page images of a flyer JSON: flyer.pages[].image (1200 px), else zoom."""
    pages = ((data or {}).get("flyer") or {}).get("pages") or []
    ordered = sorted((p for p in pages if isinstance(p, dict)), key=lambda p: p.get("number") or 0)
    return [u for p in ordered if isinstance(u := p.get("image") or p.get("zoom") or p.get("thumbnail"), str)]


class LidlLeaflets(LeafletSource):
    """Leaflets of Lidl."""

    name = "lidl-flugblatt"
    chain = "lidl"
    endpoint = "endpoints.leaflets.schwarz/v4/overview + /v4/flyer"
    description = "LIDL Austria leaflets (current and upcoming) with page images and PDF links."

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet]:
        """Yields the leaflets that are not over yet; one with unreadable pages comes without pictures."""
        data = await ctx.http.get_json(LEAFLETS, params={"region_id": 0, "client_locale": "lidl/de-AT"}, ok=(400, 404))
        today = date.today()
        for leaflet in parse_overview(data):
            if leaflet.valid_to and leaflet.valid_to < today:
                continue
            flyer_json = (leaflet.raw or {}).get("flyerJson")
            if flyer_json:
                try:
                    leaflet.page_images = flyer_pages(await ctx.http.get_json(flyer_json, ok=(400, 404))) or None
                except SourceError as exc:
                    log.info("lidl: pages of %s unreadable: %s", leaflet.id, exc)
            leaflet.pages = len(leaflet.page_images) if leaflet.page_images else None
            yield leaflet
