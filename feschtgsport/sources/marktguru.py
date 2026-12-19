"""marktguru.at: the leaflet offers of practically every Austrian chain,
including those without an online shop (ADEG, Nah&Frisch, Unimarkt's
successors, Metro, Kastner, Norma, Sutterlüty, ...).

marktguru's API is not public. Its website embeds an apiKey/clientKey pair:
  GET www.marktguru.at/   -> <script type="application/json">{"config": {"apiKey": ..., "clientKey": ...}}
  GET api.marktguru.at/api/v1/offers/search?as=web&q=milch&limit=100&offset=0&zipCode=9020
      x-apikey / x-clientkey
Search needs a query, so all offers are collected by a sweep over everyday
words (plus your own terms) and de-duplicated. Set FESCHTGSPORT_MARKTGURU_APIKEY
and FESCHTGSPORT_MARKTGURU_CLIENTKEY to skip the key lookup.

References: udondan/marktguru, nils-frank/deal-scraper (key extraction).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from typing import AsyncIterator, Optional

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Offer
from feschtgsport.sources.base import Context, OfferSource

log = logging.getLogger(__name__)

HOME = "https://www.marktguru.at/"
API = "https://api.marktguru.at/api/v1/offers/search"
PAGE = 100
MAX_PER_TERM = 600

SWEEP = [
    "milch",
    "joghurt",
    "käse",
    "butter",
    "topfen",
    "eier",
    "brot",
    "semmel",
    "fleisch",
    "faschiertes",
    "schnitzel",
    "huhn",
    "wurst",
    "schinken",
    "speck",
    "fisch",
    "lachs",
    "obst",
    "äpfel",
    "bananen",
    "gemüse",
    "tomaten",
    "kartoffel",
    "salat",
    "nudeln",
    "reis",
    "mehl",
    "zucker",
    "öl",
    "kaffee",
    "tee",
    "schokolade",
    "kekse",
    "chips",
    "nüsse",
    "müsli",
    "marmelade",
    "honig",
    "saft",
    "mineralwasser",
    "limonade",
    "cola",
    "bier",
    "wein",
    "sekt",
    "spirituosen",
    "pizza",
    "tiefkühl",
    "eis",
    "fertiggericht",
    "suppe",
    "sauce",
    "konserven",
    "gewürze",
    "bio",
    "vegan",
    "baby",
    "windeln",
    "katzenfutter",
    "hundefutter",
    "waschmittel",
    "weichspüler",
    "spülmittel",
    "geschirrspültabs",
    "reiniger",
    "toilettenpapier",
    "küchenrolle",
    "taschentücher",
    "duschgel",
    "shampoo",
    "zahnpasta",
    "deo",
    "creme",
    "rasierer",
]

# advertiser name as marktguru writes it -> chain slug
CHAINS = [
    (r"billa\s*plus|merkur", "billa-plus"),
    (r"billa", "billa"),
    (r"\bt\s*&\s*g\b|tundg", "tundg"),
    (r"interspar|eurospar|spar", "spar"),
    (r"maximarkt", "spar"),
    (r"hofer", "hofer"),
    (r"lidl", "lidl"),
    (r"penny", "penny"),
    (r"m\s*preis|mpreis", "mpreis"),
    (r"adeg", "adeg"),
    (r"nah\s*&?\s*frisch", "nahundfrisch"),
    (r"unimarkt", "unimarkt"),
    (r"\bdm\b", "dm"),
    (r"bipa", "bipa"),
    (r"m[üu]ller", "mueller"),
    (r"metro", "metro"),
    (r"kastner", "kastner"),
    (r"norma", "norma"),
    (r"sutterl[üu]ty", "sutterluety"),
    (r"gurkerl", "gurkerl"),
    (r"etsan", "etsan"),
    (r"denn'?s", "denns"),
    (r"transgourmet", "transgourmet"),
]
# Industries of the grocers and drugstores, matched by word: marktguru renames them now and then
# ("Drogerie" became "Drogerie & Gesundheit" in December 2026, which hid every Müller, dm and BIPA offer).
GROCERY_INDUSTRY_WORDS = re.compile(
    r"supermarkt|lebensmittel|discounter|drogerie|getränke|bio-supermarkt|großhandel|grosshandel", re.I
)


def chain_slug(advertiser: Optional[str]) -> str:
    """Our name for an advertiser: the known chain, else its name in lower case with hyphens."""
    name = (advertiser or "").lower()
    for pattern, slug in CHAINS:
        if re.search(pattern, name):
            return slug
    return (
        re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()).strip("-")
        or "unbekannt"
    )


def extract_keys(html: str) -> Optional[tuple[str, str]]:
    """The API key and client key the marktguru page carries, or None when it has none."""
    for block in re.findall(
        r'<script[^>]*type=["\']application/json["\'][^>]*>(.*?)</script>', html or "", re.S | re.I
    ):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        config = data.get("config") if isinstance(data, dict) else None
        if isinstance(config, dict) and config.get("apiKey") and config.get("clientKey"):
            return config["apiKey"], config["clientKey"]
    api = re.search(r"""x-apikey["']?\s*[:=]\s*["']([^"']{20,})["']""", html or "", re.I)
    client = re.search(r"""x-clientkey["']?\s*[:=]\s*["']([^"']{20,})["']""", html or "", re.I)
    if api and client:
        return api[1], client[1]
    return None


def parse_offer(raw: dict) -> Optional[Offer]:
    """One search result as an offer, or None when it is incomplete or not from a grocer."""
    oid = raw.get("id")
    product = (raw.get("product") or {}).get("name")
    brand = (raw.get("brand") or {}).get("name")
    description = units.clean_text(raw.get("description"))
    title = units.clean_text(product) or description
    if oid is None or not title:
        return None
    industries = {i.get("name") for i in raw.get("industries") or [] if isinstance(i, dict)}
    if industries and not any(GROCERY_INDUSTRY_WORDS.search(name or "") for name in industries):
        return None  # furniture stores, electronics, fashion
    advertiser = ((raw.get("advertisers") or [{}])[0] or {}).get("name")
    validity = (raw.get("validityDates") or [{}])[0] or {}
    price = raw.get("price")
    old = raw.get("oldPrice")
    ref = raw.get("referencePrice")
    unit = (raw.get("unit") or {}).get("shortName")
    base = units.base_unit(unit)
    volume, quantity = raw.get("volume"), raw.get("quantity")
    size_text = (
        " ".join(
            str(x)
            for x in (
                quantity if quantity and quantity != 1 else None,
                "x" if quantity and quantity != 1 and volume else None,
                volume,
                unit if volume else None,
            )
            if x
        )
        or None
    )
    categories = raw.get("categories") or []
    loyalty = bool(raw.get("requiresLoyalityMembership")) or bool(
        description and re.search(r"\bjö\b|lidl plus|app[- ]?(preis|coupon)|mit der .*app", description, re.I)
    )
    return Offer(
        source="marktguru",
        chain=chain_slug(advertiser),
        id=str(oid),
        title=title,
        brand=brand,
        description=description,
        price=round(float(price), 2) if isinstance(price, (int, float)) else None,
        regular_price=round(float(old), 2) if isinstance(old, (int, float)) and old else None,
        unit_price=round(float(ref), 2) if isinstance(ref, (int, float)) and ref else None,
        unit=base[0] if base else unit,
        size_text=size_text,
        valid_from=units.to_day(validity.get("from")),
        valid_to=units.to_day(validity.get("to")),
        requires_loyalty=loyalty,
        category=categories[0].get("name") if categories else None,
        conditions=advertiser,
        url=f"https://www.marktguru.at/offers/{oid}",
        image=f"https://cdn.marktguru.at/api/v1/offers/{oid}/images/default/0/small.webp",
        raw=raw,
    )


class MarktguruOffers(OfferSource):
    """Offers of all chains' leaflets near the postcode, read by marktguru."""

    name = "marktguru"
    chain = "*"
    kind = "leaflets"  # offers printed in the leaflets, not from a chain's own API
    endpoint = "api.marktguru.at/api/v1/offers/search"
    description = "Leaflet offers of all Austrian chains near your postcode, incl. ADEG, Nah&Frisch, Metro."

    def __init__(self) -> None:
        """Starts without keys; the first search reads them from the page."""
        self._keys: Optional[tuple[str, str]] = None

    async def keys(self, ctx: Context, refresh: bool = False) -> tuple[str, str]:
        """The API and client key: the ones from the settings, else read from the
        homepage. `refresh` reads them again after marktguru has refused them."""
        if ctx.marktguru_keys and not refresh:
            return ctx.marktguru_keys
        if self._keys and not refresh:
            return self._keys
        html = await ctx.http.get_text(HOME, headers={"accept": "text/html"}) or ""
        keys = extract_keys(html)
        if not keys:
            raise SourceError("marktguru: no API keys on the homepage; set FESCHTGSPORT_MARKTGURU_APIKEY/_CLIENTKEY")
        self._keys = keys
        return keys

    async def search(self, ctx: Context, term: str, limit: int = MAX_PER_TERM) -> list[dict]:
        """The raw results for a term; when the keys have changed they are read again once."""
        api_key, client_key = await self.keys(ctx)
        out, offset = [], 0
        while offset < limit:
            params = {"as": "web", "q": term, "limit": PAGE, "offset": offset, "zipCode": ctx.plz}
            headers = {"x-apikey": api_key, "x-clientkey": client_key}
            try:
                data = await ctx.http.get_json(API, params=params, headers=headers)
            except SourceError as exc:
                if exc.status in (401, 403):  # keys rotated: read them again once
                    api_key, client_key = await self.keys(ctx, refresh=True)
                    data = await ctx.http.get_json(
                        API, params=params, headers={"x-apikey": api_key, "x-clientkey": client_key}
                    )
                else:
                    raise
            results = (data or {}).get("results") or []
            out += results
            total = (data or {}).get("totalResults") or 0
            offset += len(results)
            if len(results) < PAGE or offset >= total:
                break
        return out

    async def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Searches for the configured terms and everyday words and yields each offer once."""
        seen: set[str] = set()
        n = failures = 0
        for term in list(dict.fromkeys([*ctx.terms, *SWEEP])):
            try:
                results = await self.search(ctx, term)
                failures = 0
            except SourceError as exc:
                failures += 1
                log.warning("marktguru: %r failed: %s", term, exc)
                if exc.status in (401, 403) or failures >= 3:
                    raise
                continue
            for raw in results:
                offer = parse_offer(raw)
                if offer and offer.id not in seen:
                    seen.add(offer.id)
                    yield offer
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return
