"""The three record types every source produces.

* Product: one article of a chain's online assortment with today's price.
  Catalogue sources emit these; storing them every day builds the price history.
* Offer: one promotion (Aktion) with a validity window, from a promotion API
  or a leaflet. Offer sources emit these.
* Leaflet: one leaflet (Flugblatt) with its pages; leaflet sources emit these
  and usually the offers printed in them as well.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Optional


@dataclass
class Product:
    """Describe one article and its current price for SQLite and API output."""

    chain: str  # "billa", "spar", ...
    id: str  # the chain's own article id
    name: str
    price: Optional[float]  # what you pay today (promotion price if one runs)
    brand: Optional[str] = None
    regular_price: Optional[float] = None  # price without the promotion, when one runs
    loyalty_price: Optional[float] = None  # jö / Lidl Plus / app price, when lower
    unit_price: Optional[float] = None  # per kg, l or stk
    unit: Optional[str] = None  # "kg", "l" or "stk"
    quantity: Optional[float] = None  # package size in `unit`
    size_text: Optional[str] = None  # package size as the chain writes it
    on_promotion: bool = False
    promotion_text: Optional[str] = None  # "ab 2 Stück", "-25 %", ...
    promotion_from: Optional[date] = None
    promotion_to: Optional[date] = None
    gtin: Optional[str] = None
    category: Optional[str] = None
    bio: Optional[bool] = None
    url: Optional[str] = None
    image: Optional[str] = None
    raw: Optional[dict[str, Any]] = field(default=None, repr=False, compare=False)

    def as_dict(self, raw: bool = False) -> dict:
        """The product as a plain dict; the shop's own data (``raw``) only when asked for."""
        d = asdict(self)
        if not raw:
            d.pop("raw")
        return d


@dataclass
class Offer:
    """Describe a promotion with its validity, chain and optional leaflet."""

    source: str  # module that produced it, e.g. "hofer-aktionen"
    chain: str  # retailer, e.g. "hofer", "adeg"
    id: str  # stable within the source
    title: str
    price: Optional[float]
    brand: Optional[str] = None
    description: Optional[str] = None
    regular_price: Optional[float] = None
    unit_price: Optional[float] = None
    unit: Optional[str] = None
    size_text: Optional[str] = None
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    conditions: Optional[str] = None  # "ab 2 Stück", "nur mit jö", ...
    requires_loyalty: bool = False  # jö, Lidl Plus, Spar app ...
    product_id: Optional[str] = None  # the chain's article id, when known
    leaflet_id: Optional[str] = None
    region: Optional[str] = None
    category: Optional[str] = None
    url: Optional[str] = None
    image: Optional[str] = None
    raw: Optional[dict[str, Any]] = field(default=None, repr=False, compare=False)

    @classmethod
    def from_product(cls, product: Product, source: str) -> "Offer":
        """The promotion running on a catalogue article, for shops that have no separate promotion list."""
        return cls(
            source=source,
            chain=product.chain,
            id=product.id,
            title=product.name,
            brand=product.brand,
            price=product.price,
            regular_price=product.regular_price,
            unit_price=product.unit_price,
            unit=product.unit,
            size_text=product.size_text,
            valid_from=product.promotion_from,
            valid_to=product.promotion_to,
            conditions=product.promotion_text,
            product_id=product.id,
            category=product.category,
            url=product.url,
            image=product.image,
            raw=product.raw,
        )

    def as_dict(self, raw: bool = False) -> dict:
        """The offer as a plain dict; the shop's own data (``raw``) only when asked for."""
        d = asdict(self)
        if not raw:
            d.pop("raw")
        return d


@dataclass
class Leaflet:
    """Describe a leaflet and the image or PDF assets used to display it."""

    source: str
    chain: str
    id: str
    title: str
    valid_from: Optional[date] = None
    valid_to: Optional[date] = None
    url: Optional[str] = None
    pdf_url: Optional[str] = None
    pages: Optional[int] = None
    region: Optional[str] = None
    # the page images in reading order, for the flip view; a PDF is the fallback
    page_images: Optional[list[str]] = None
    cover: Optional[str] = None
    raw: Optional[dict[str, Any]] = field(default=None, repr=False, compare=False)

    def as_dict(self, raw: bool = False) -> dict:
        """The leaflet as a plain dict; the publisher's own data (``raw``) only when asked for."""
        d = asdict(self)
        if not raw:
            d.pop("raw")
        return d


Record = Product | Offer | Leaflet
