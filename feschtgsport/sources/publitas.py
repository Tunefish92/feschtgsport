"""Publitas flipbooks, the leaflet viewer behind view.publitas.com (BILLA,
BILLA PLUS) and katalog.hofer.at (HOFER).

A publication answers, without a login:
  GET {base}/data.json                                 numPages, title, often the spreads
  GET {base}/page/{spread}/hotspots_data.json          the clickable products on a spread
  GET {base}/page/{n}                                   HTML naming the page image (see pages.py)
Spreads are "1", "2-3", "4-5", ... and a last single page when the count is even.
A product hotspot carries title, brand, price and discountedPrice.

References: Samxel/rabatt-mcp (BILLA data.json), FaserF/ha-aldi (hotspots).
"""

from __future__ import annotations

import hashlib
import logging
from datetime import date
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet, Offer
from feschtgsport.sources import pages
from feschtgsport.sources.base import Context

log = logging.getLogger(__name__)

EMPTY_SPREADS = 4  # double pages without a product after which the rest is not asked for


def spreads(num_pages: int) -> list[str]:
    """The names Publitas gives the double pages of a publication: 5 -> ["1", "2-3", "4-5"]."""
    if num_pages <= 0:
        return []
    out = ["1"]
    for i in range(2, num_pages + 1, 2):
        out.append(f"{i}-{i + 1}" if i + 1 <= num_pages else str(i))
    return out


def _photo(product: dict, base: str) -> Optional[str]:
    """The largest picture of a product printed in a leaflet, as a full address."""
    photos = product.get("photoUrls") or product.get("photos") or []
    url = None
    if photos and isinstance(photos[0], dict):
        url = photos[0].get("full") or photos[0].get("large") or photos[0].get("thumb")
    elif photos and isinstance(photos[0], str):
        url = photos[0]
    if url and url.startswith("/"):
        origin = "/".join(base.split("/")[:3])
        url = origin + url
    return url


def hotspot_products(hotspots: list) -> list[dict]:
    """The products behind the clickable areas of a double page; links and pictures are left out."""
    products: list[dict] = []
    for hotspot in hotspots or []:
        if not isinstance(hotspot, dict):
            continue
        single = hotspot.get("product")
        products += hotspot.get("products") or ([single] if isinstance(single, dict) else [])
    return [product for product in products if isinstance(product, dict)]


def hotspot_offers(hotspots: list, *, source: str, chain: str, leaflet: Leaflet, base: str) -> list[Offer]:
    """The products on a double page as offers that are valid as long as the leaflet."""
    out = []
    for p in hotspot_products(hotspots):
        title = units.clean_text(p.get("title") or p.get("name"))
        if not title:
            continue
        brand = units.clean_text(p.get("brand") or p.get("brandName"))
        full = units.money(p.get("price"))
        discounted = units.money(p.get("discountedPrice") or p.get("salePrice"))
        price = discounted if discounted is not None else full
        regular = full if discounted is not None and full and full > discounted else None
        ident = str(p.get("webshopIdentifier") or p.get("id") or p.get("sku") or "")
        key = ident or hashlib.sha1(f"{title}|{price}".encode()).hexdigest()[:12]
        description = units.clean_text(p.get("description"))
        unit_price, unit = units.parse_unit_price(description)
        out.append(
            Offer(
                source=source,
                chain=chain,
                id=f"{leaflet.id}:{key}",
                title=title,
                brand=brand,
                description=description,
                price=price,
                regular_price=regular,
                unit_price=unit_price,
                unit=unit,
                valid_from=leaflet.valid_from,
                valid_to=leaflet.valid_to,
                product_id=ident or None,
                leaflet_id=leaflet.id,
                region=leaflet.region,
                url=p.get("webshopUrl") or p.get("url") or leaflet.url,
                image=_photo(p, base),
                raw=p,
            )
        )
    return out


async def read_publication(
    ctx: Context,
    base: str,
    *,
    source: str,
    chain: str,
    leaflet_id: str,
    title: str,
    valid_from: Optional[date],
    valid_to: Optional[date],
    region: Optional[str] = None,
) -> AsyncIterator[Leaflet | Offer]:
    """The leaflet record, then every product hotspot in it. Nothing when the
    publication does not exist (yet)."""
    base = base.rstrip("/")
    data = await ctx.http.get_json(f"{base}/data.json", ok=(403, 404))
    if data is None:
        return
    num_pages = data.get("numPages") or len(data.get("pages") or []) or 0
    config = data.get("config") or {}
    images = await pages.publitas_pages(ctx, base, num_pages, data)
    leaflet = Leaflet(
        source=source,
        chain=chain,
        id=leaflet_id,
        title=title,  # the publication's own title is an internal one ("flipbook_kw51_26_0")
        valid_from=valid_from,
        valid_to=valid_to,
        url=base,
        pdf_url=data.get("downloadPdfUrl") or config.get("downloadPdfUrl"),
        pages=num_pages or None,
        region=region,
        page_images=images or None,
        raw={k: data.get(k) for k in ("numPages", "title")},
    )
    yield leaflet

    seen: set[str] = set()
    inline = [s for s in data.get("spreads") or [] if isinstance(s, dict) and s.get("hotspots")]
    batches = [s["hotspots"] for s in inline]
    if not batches:
        for position, spread in enumerate(spreads(num_pages)):
            if position >= EMPTY_SPREADS and not any(hotspot_products(batch) for batch in batches):
                break  # this leaflet is pictures only, as BILLA's and HOFER's were in December 2026
            try:
                hs = await ctx.http.get_json(f"{base}/page/{spread}/hotspots_data.json", ok=(403, 404))
            except SourceError as exc:
                log.info("%s: spread %s unreadable (%s)", base, spread, exc)
                continue
            if isinstance(hs, list):
                batches.append(hs)
    for hs in batches:
        for offer in hotspot_offers(hs, source=source, chain=chain, leaflet=leaflet, base=base):
            if offer.id not in seen:
                seen.add(offer.id)
                yield offer
