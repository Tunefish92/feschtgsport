"""MPREIS (Tyrol, Salzburg, Carinthia, Upper Austria).

The mpreis.at shop searches through Algolia with a search-only key that is
part of its web page:
  GET https://{APP}-dsn.algolia.net/1/indexes/{index}/browse[?cursor=...]
      X-Algolia-Application-Id / X-Algolia-API-Key
The key last seen in public code (2024) is kept as a fallback; on every run
the shop page and its scripts are scanned for the current one first.
Override with FESCHTGSPORT_MPREIS_APP, FESCHTGSPORT_MPREIS_KEY, FESCHTGSPORT_MPREIS_INDEX.

Reference: badlogic/heissepreise (stores/mpreis.js; stopped updating 06/2024).
"""

from __future__ import annotations

import logging
import os
import re
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Product
from feschtgsport.sources.base import CatalogSource, Context

log = logging.getLogger(__name__)

KNOWN = ("UZXORS8TL2", "6d27574257fd3a92542ff880585333f1", "prod_mpreis_8450")
SHOP = "https://www.mpreis.at/shop"

_APP = re.compile(r"""(?:appId|applicationId|ALGOLIA_APP(?:_ID)?)["']?\s*[:=]\s*["']([A-Z0-9]{10})["']""")
_KEY = re.compile(r"""(?:apiKey|searchKey|ALGOLIA_(?:SEARCH_)?KEY)["']?\s*[:=]\s*["']([a-f0-9]{32})["']""")
_INDEX = re.compile(r"prod_mpreis_\d+")
_SCRIPT = re.compile(r"""<script[^>]+src=["']([^"']+\.js[^"']*)["']""")


async def discover_keys(ctx: Context) -> tuple[str, str, str]:
    env = (
        os.environ.get("FESCHTGSPORT_MPREIS_APP"),
        os.environ.get("FESCHTGSPORT_MPREIS_KEY"),
        os.environ.get("FESCHTGSPORT_MPREIS_INDEX"),
    )
    if all(env):
        return env  # type: ignore[return-value]
    try:
        html = await ctx.http.get_text(SHOP, headers={"accept": "text/html"}) or ""
        texts = [html]
        for src in _SCRIPT.findall(html)[:25]:
            url = (
                src if src.startswith("http") else "https://www.mpreis.at" + ("" if src.startswith("/") else "/") + src
            )
            try:
                texts.append(await ctx.http.get_text(url) or "")
            except SourceError:
                continue
        blob = "\n".join(texts)
        app, key, index = _APP.search(blob), _KEY.search(blob), _INDEX.search(blob)
        if app and key:
            return app[1], key[1], index[0] if index else KNOWN[2]
    except SourceError as exc:
        log.info("mpreis: shop page unreadable (%s)", exc)
    return KNOWN


def parse_hit(item: dict) -> Optional[Product]:
    prices = item.get("prices") or []
    if not prices or not item.get("code"):
        return None
    first = prices[0] or {}
    presentation = first.get("presentationPrice") or {}
    attrs = ((item.get("mixins") or {}).get("productCustomAttributes")) or {}
    weighed = str(attrs.get("packagingDescription") or "").startswith("Gewichtsware")
    price = units.money(first.get("effectiveAmount") if weighed else presentation.get("effectiveAmount"))
    if price is None:
        price = units.money(first.get("effectiveAmount"))
    if price is None:
        return None
    regular = units.money(
        presentation.get("regularAmount") or first.get("regularAmount") or presentation.get("originalAmount")
    )
    measure = presentation.get("measurementUnit") or {}
    code = str(measure.get("unitCode") or "").lower()
    unit_map = {"grm": "g", "kgm": "kg", "ltr": "l", "mlt": "ml", "h87": "stk", "xro": "stk", "pkg": "stk"}
    quantity, q_unit = units.normalize(measure.get("quantity"), unit_map.get(code, code))
    if not quantity:
        quantity, q_unit = units.parse_size(attrs.get("packagingUnit"))
    name = item.get("name")
    name = name[0] if isinstance(name, list) and name else name
    props = ((item.get("mixins") or {}).get("mpreisAttributes") or {}).get("properties") or []
    image = (item.get("image") or {}).get("url") if isinstance(item.get("image"), dict) else item.get("image")
    return Product(
        chain="mpreis",
        id=str(item["code"]),
        name=str(name or item["code"]).strip(),
        price=price,
        brand=item.get("brand") if isinstance(item.get("brand"), str) else None,
        regular_price=regular if regular and regular > price else None,
        unit_price=units.unit_price_of(price, quantity, q_unit),
        unit=q_unit,
        quantity=quantity,
        size_text=attrs.get("packagingUnit"),
        on_promotion=bool(regular and regular > price),
        gtin=str(item["ean"]) if item.get("ean") else None,
        bio="BIO" in props or None,
        url=f"https://www.mpreis.at/shop/p/{item['code']}",
        image=image if isinstance(image, str) else None,
        raw=item,
    )


class MpreisCatalog(CatalogSource):
    name = "mpreis"
    chain = "mpreis"
    status = "experimental"
    endpoint = "{app}-dsn.algolia.net/1/indexes/prod_mpreis_*/browse"
    description = "MPREIS online assortment, read from the shop's Algolia index."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        app, key, index = await discover_keys(ctx)
        url = f"https://{app.lower()}-dsn.algolia.net/1/indexes/{index}/browse"
        headers = {"x-algolia-application-id": app, "x-algolia-api-key": key}
        cursor, n, used = None, 0, set()
        while True:
            data = await ctx.http.get_json(url, params={"cursor": cursor} if cursor else None, headers=headers)
            for hit in (data or {}).get("hits") or []:
                prod = parse_hit(hit)
                if prod:
                    yield prod
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return
            cursor = (data or {}).get("cursor")
            if not cursor or cursor in used:
                return
            used.add(cursor)

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        app, key, index = await discover_keys(ctx)
        data = await ctx.http.get_json(
            f"https://{app.lower()}-dsn.algolia.net/1/indexes/{index}",
            params={"query": query, "hitsPerPage": limit},
            headers={"x-algolia-application-id": app, "x-algolia-api-key": key},
        )
        return [p for h in (data or {}).get("hits") or [] if (p := parse_hit(h))]
