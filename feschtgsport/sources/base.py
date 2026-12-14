"""What every source module provides.

A source wraps one unofficial API (or one leaflet system) and turns its
answers into Product, Offer or Leaflet records. Each source declares:

* kind: "catalog" (the online assortment with today's prices),
  "offers" (promotions with a validity window) or "leaflets" (Flugblätter,
  usually with the offers printed in them);
* status: "stable" when the endpoint is in active use by maintained projects
  as of Dec 2026, "experimental" when it could not be verified from here;
* endpoint: the host it talks to, so a broken source is easy to find.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import AsyncIterator, ClassVar, Optional

from feschtgsport.http import Http
from feschtgsport.models import Leaflet, Offer, Product, Record


def _marktguru_keys() -> Optional[tuple[str, str]]:
    """marktguru's API and client key from the environment, when both are set."""
    keys = os.environ.get("FESCHTGSPORT_MARKTGURU_APIKEY"), os.environ.get("FESCHTGSPORT_MARKTGURU_CLIENTKEY")
    return keys if all(keys) else None  # type: ignore[return-value]


@dataclass
class Context:
    """What a source needs to know for one run."""

    http: Http
    plz: str = field(default_factory=lambda: os.environ.get("FESCHTGSPORT_PLZ", "1010"))
    # stop after this many records per source (for trying a source out)
    limit: Optional[int] = None
    # extra search terms for sources that need a query (marktguru, lidl, gurkerl)
    terms: list[str] = field(default_factory=list)
    lidl_store: Optional[str] = field(default_factory=lambda: os.environ.get("FESCHTGSPORT_LIDL_STORE"))
    # used instead of the keys on marktguru's homepage
    marktguru_keys: Optional[tuple[str, str]] = field(default_factory=_marktguru_keys)


class Source:
    """One place prices, offers or leaflets come from.

    The class attributes describe it in ``sources`` and in the admin area.
    """

    name: ClassVar[str]
    chain: ClassVar[str]
    kind: ClassVar[str]  # "catalog" | "offers" | "leaflets"
    status: ClassVar[str] = "stable"
    endpoint: ClassVar[str] = ""
    description: ClassVar[str] = ""

    def fetch(self, ctx: Context) -> AsyncIterator[Record]:
        """Yields everything the source has, up to ``ctx.limit`` records."""
        raise NotImplementedError


class CatalogSource(Source):
    """A source that delivers a chain's articles with today's prices."""

    kind = "catalog"

    def fetch(self, ctx: Context) -> AsyncIterator[Product]:
        """Yields the chain's articles."""
        raise NotImplementedError

    async def search(self, ctx: Context, query: str, limit: int = 20) -> list[Product]:
        """A live search against the chain's API (no database involved)."""
        raise NotImplementedError


class OfferSource(Source):
    """A source that delivers a chain's promotions."""

    kind = "offers"

    def fetch(self, ctx: Context) -> AsyncIterator[Offer]:
        """Yields the chain's current and coming offers."""
        raise NotImplementedError


class LeafletSource(Source):
    """A source that delivers leaflets, and the offers printed in them where they are readable."""

    kind = "leaflets"

    def fetch(self, ctx: Context) -> AsyncIterator[Leaflet | Offer]:
        """Yields the chain's current and coming leaflets."""
        raise NotImplementedError
