"""BIPA (REWE group drugstore).

bipa.at is a Salesforce Commerce Cloud shop built on the PWA Kit. Its
product listings come from the Salesforce Shopper Search API, which wants a
short-lived guest token, created the way the shop does it in the browser:

1. The shop page embeds its API settings (mobify-data / window.__CONFIG__):
   clientId, organizationId, shortCode, siteId, and the proxy path.
2. Guest login with PKCE (SLAS, public client):
     GET  {api}/shopper/auth/v1/organizations/{org}/oauth2/authorize
          ?client_id=..&redirect_uri={origin}/callback&response_type=code&hint=guest
          &code_challenge=..&code_challenge_method=S256           -> 303 with ?code=..&usid=..
     POST {api}/shopper/auth/v1/organizations/{org}/oauth2/token
          grant_type=authorization_code_pkce, code, usid, code_verifier, client_id, channel_id
3. GET {api}/search/shopper-search/v1/organizations/{org}/product-search
       ?siteId=..&refine=cgid=root&limit=200&offset=0&expand=prices,promotions,images
   Top categories come from the "cgid" refinement of the root.

{api} is https://{shortCode}.api.commercecloud.salesforce.com, or the shop's
own /mobify/proxy/api when that is what the page configures.
Promotions (productPromotions, or a list price above the price) come out as
offers next to the products. Status: experimental, from the documented
Salesforce APIs; the shop's settings are read at run time.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
import secrets
from typing import Any, AsyncIterator, Optional
from urllib.parse import parse_qs, urlsplit

from feschtgsport import units
from feschtgsport.http import SourceError
from feschtgsport.models import Offer, Product
from feschtgsport.sources.base import CatalogSource, Context

log = logging.getLogger(__name__)

ORIGIN = "https://www.bipa.at"
PAGE = 200
OFFSET_CAP = 10_000  # Shopper Search answers at most this deep into one result list
EXPAND = "prices,promotions,images"


def find_config(html: str) -> Optional[dict]:
    """The commerceAPI settings a PWA Kit page embeds."""
    candidates = []
    m = re.search(r'<script[^>]+id="mobify-data"[^>]*>(.*?)</script>', html or "", re.S)
    if m:
        candidates.append(m[1])
    m = re.search(r"window\.__CONFIG__\s*=\s*(\{.*?\})\s*;?\s*</script>", html or "", re.S)
    if m:
        candidates.append(m[1])
    for text in candidates:
        try:
            data = json.loads(text)
        except ValueError:
            continue
        config = data.get("__CONFIG__", data)
        api = ((config.get("app") or {}).get("commerceAPI")) or {}
        params = api.get("parameters") or {}
        if params.get("clientId") and params.get("organizationId"):
            return {
                "clientId": params["clientId"],
                "organizationId": params["organizationId"],
                "shortCode": params.get("shortCode"),
                "siteId": params.get("siteId"),
                "proxyPath": api.get("proxyPath"),
            }
    return None


def pkce_pair() -> tuple[str, str]:
    """A random PKCE verifier and its challenge, which the guest login asks for."""
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _hit_price(hit: dict) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """(price, regular price, promotion text) of a search hit. BIPA's own fields
    (`c_insteadPrice`) come first, Salesforce's generic promotion fields are the fallback."""
    price = units.money(hit.get("price"))
    if price is None:
        return None, None, None
    promotions = [promotion for promotion in hit.get("productPromotions") or [] if isinstance(promotion, dict)]
    callouts = [promotion["calloutMsg"] for promotion in promotions if promotion.get("calloutMsg")]
    badges = [badge for badge in hit.get("c_effectivePriceBadges") or [] if isinstance(badge, str)]
    promo_text = units.clean_text(", ".join(callouts or badges))

    ranges = [entry for entry in hit.get("priceRanges") or [] if isinstance(entry, dict)]
    candidates = [units.money(hit.get("c_insteadPrice"))]
    candidates += [units.money(entry.get("maxPrice") or entry.get("minPrice")) for entry in ranges]
    regular = max((candidate for candidate in candidates if candidate), default=None)
    reduced = [units.money(p["promotionalPrice"]) for p in promotions if p.get("promotionalPrice") is not None]
    lowest = min((value for value in reduced if value is not None), default=None)
    if lowest is not None and lowest < price:
        regular, price = price, lowest
    return price, regular if regular and regular > price else None, promo_text


def _base_price(text: Any) -> tuple[Optional[float], Optional[str]]:
    """BIPA's base price, "100 ml 2,19" -> (21.9, "l")."""
    match = (
        re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(\S+)\s+(\d+(?:[.,]\d+)?)", text.strip()) if isinstance(text, str) else None
    )
    return units.per_base(units.money(match[3]), match[1], match[2]) if match else (None, None)


def _slug(text: str) -> str:
    """Text as it stands in bipa.at addresses: lower case, umlauts spelled out, hyphens."""
    text = text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def parse_hit(hit: dict) -> Optional[Product]:
    """One search result as a product, or None when id, name or price is missing."""
    pid = hit.get("productId") or (hit.get("representedProduct") or {}).get("id")
    name = units.clean_text(hit.get("productName"))
    price, regular, promo_text = _hit_price(hit)
    if not pid or not name or price is None:
        return None
    brand = hit.get("brand") or hit.get("c_brand")
    size_text = units.clean_text(hit.get("c_inhalt"))
    quantity, size_unit = units.parse_size(size_text or name)
    unit_price, unit = _base_price(hit.get("c_basePrice"))
    if unit_price is None:
        unit_price, unit = units.unit_price_of(price, quantity, size_unit), size_unit
    category = hit.get("c_category")
    image = (hit.get("image") or {}).get("link") or (hit.get("image") or {}).get("disBaseLink")
    return Product(
        chain="bipa",
        id=str(pid),
        name=name,
        brand=brand if isinstance(brand, str) else None,
        price=price,
        regular_price=regular,
        unit_price=unit_price,
        unit=unit,
        quantity=quantity if size_unit == unit else None,
        size_text=size_text,
        on_promotion=regular is not None or bool(promo_text),
        promotion_text=promo_text,
        category=category.replace("-", " / ") if isinstance(category, str) and category else None,
        url=f"{ORIGIN}/p/{_slug(name)}/{pid}",
        image=image,
        raw=hit,
    )


class Shop:
    """A guest session with the bipa.at commerce API."""

    def __init__(self) -> None:
        """Starts without settings and token; ``connect`` gets both."""
        self.config: Optional[dict] = None
        self.token: Optional[str] = None

    @property
    def api(self) -> str:
        """Base address of the API: the shop's own proxy if it names one, else Salesforce directly."""
        c = self.config or {}
        if c.get("proxyPath"):
            return ORIGIN + c["proxyPath"]
        return f"https://{c['shortCode']}.api.commercecloud.salesforce.com"

    async def connect(self, ctx: Context) -> None:
        """Reads the API settings from the start page and logs in as a guest."""
        html = await ctx.http.get_text(ORIGIN + "/", headers={"accept": "text/html"})
        self.config = find_config(html or "")
        if not self.config:
            raise SourceError("bipa.at: no commerce API settings found in the page")
        await self.login(ctx)

    async def login(self, ctx: Context) -> None:
        """Gets a guest token the way the shop's own page does (OAuth with PKCE, no account)."""
        c = self.config or {}
        org, client = c["organizationId"], c["clientId"]
        verifier, challenge = pkce_pair()
        redirect = f"{ORIGIN}/callback"
        auth = f"{self.api}/shopper/auth/v1/organizations/{org}/oauth2"
        r = await ctx.http.client.get(
            f"{auth}/authorize",
            follow_redirects=False,
            params={
                "client_id": client,
                "redirect_uri": redirect,
                "response_type": "code",
                "hint": "guest",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "channel_id": c.get("siteId") or "",
            },
        )
        query = parse_qs(urlsplit(r.headers.get("location", "")).query)
        if r.status_code not in (302, 303) or "code" not in query:
            raise SourceError(f"bipa.at guest login refused (HTTP {r.status_code})", r.status_code)
        r = await ctx.http.client.post(
            f"{auth}/token",
            data={
                "grant_type": "authorization_code_pkce",
                "code": query["code"][0],
                "usid": query.get("usid", [""])[0],
                "code_verifier": verifier,
                "client_id": client,
                "channel_id": c.get("siteId") or "",
                "redirect_uri": redirect,
            },
        )
        if r.status_code != 200:
            raise SourceError(f"bipa.at token refused (HTTP {r.status_code})", r.status_code)
        self.token = r.json()["access_token"]

    async def search(
        self,
        ctx: Context,
        *,
        refine: Optional[str] = None,
        q: Optional[str] = None,
        offset: int = 0,
        limit: int = PAGE,
        expand: str = EXPAND,
    ) -> dict:
        """Asks for one page of search results, by text (``q``) or category (``refine``)."""
        c = self.config or {}
        params: dict[str, Any] = {
            "siteId": c.get("siteId"),
            "limit": limit,
            "offset": offset,
            "locale": "de-AT",
            "currency": "EUR",
        }
        if refine:
            params["refine"] = refine
        if q:
            params["q"] = q
        if expand:
            params["expand"] = expand
        url = f"{self.api}/search/shopper-search/v1/organizations/{c['organizationId']}/product-search"
        for attempt in range(2):
            try:
                return (
                    await ctx.http.get_json(url, params=params, headers={"authorization": f"Bearer {self.token}"}) or {}
                )
            except SourceError as exc:
                if exc.status == 401 and attempt == 0:  # the guest token lasts 30 minutes
                    await self.login(ctx)
                    continue
                if exc.status == 400 and params.get("expand"):
                    params.pop("expand")  # an unsupported expand value: ask without it
                    continue
                raise
        return {}


def top_categories(result: dict) -> list[tuple[str, int]]:
    """The main categories of a search answer with their number of articles."""
    for r in result.get("refinements") or []:
        if r.get("attributeId") == "cgid":
            values = r.get("values") or []
            if len(values) == 1 and values[0].get("value") == "root":
                values = values[0].get("values") or []
            return [(v["value"], v.get("hitCount") or 0) for v in values if v.get("value")]
    return []


class BipaCatalog(CatalogSource):
    """Articles of bipa.at; those on promotion come out as offers as well."""

    name = "bipa"
    chain = "bipa"
    status = "experimental"
    endpoint = "Salesforce Shopper Search API (bipa.at, guest token)"
    description = "BIPA assortment with today's prices; promotions come out as offers too."

    async def fetch(self, ctx: Context) -> AsyncIterator[Product | Offer]:
        """Walks the main categories page by page; an article listed in several comes out once."""
        shop = Shop()
        await shop.connect(ctx)
        root = await shop.search(ctx, refine="cgid=root", limit=1)
        categories = top_categories(root) or [("root", root.get("total") or 0)]
        n, seen = 0, set()
        for cgid, _count in categories:
            offset = 0
            while offset < OFFSET_CAP:
                data = await shop.search(ctx, refine=f"cgid={cgid}", offset=offset)
                hits = data.get("hits") or []
                for hit in hits:
                    prod = parse_hit(hit)
                    if not prod or prod.id in seen:
                        continue
                    seen.add(prod.id)
                    yield prod
                    if prod.on_promotion:
                        yield Offer.from_product(prod, self.name)
                    n += 1
                    if ctx.limit and n >= ctx.limit:
                        return
                offset += len(hits)
                if not hits or offset >= (data.get("total") or 0):
                    break

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """Searches the shop for a text."""
        shop = Shop()
        await shop.connect(ctx)
        data = await shop.search(ctx, q=query, limit=min(limit, PAGE))
        return [p for h in data.get("hits") or [] if (p := parse_hit(h))]
