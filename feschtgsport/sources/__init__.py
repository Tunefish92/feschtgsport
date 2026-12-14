"""Every source, by name. Catalogue sources build the price history, offer
sources the promotions, leaflet sources the Flugblätter (each kept separate,
so one broken API never stops the others)."""

from __future__ import annotations

from feschtgsport.sources.base import CatalogSource, Context, LeafletSource, OfferSource, Source
from feschtgsport.sources.billa import BillaCatalog, BillaLeaflets, BillaOffers, BillaPlusLeaflets
from feschtgsport.sources.bipa import BipaCatalog
from feschtgsport.sources.brochures import MpreisLeaflets, TundgLeaflets
from feschtgsport.sources.dm import DmCatalog
from feschtgsport.sources.gurkerl import GurkerlOffers, GurkerlSearch
from feschtgsport.sources.hofer import HoferCatalog, HoferLeaflets, HoferOffers
from feschtgsport.sources.lidl import LidlCatalog, LidlLeaflets, LidlPlusOffers
from feschtgsport.sources.marktguru import MarktguruOffers
from feschtgsport.sources.mpreis import MpreisCatalog
from feschtgsport.sources.mueller import MuellerCatalog, MuellerLeaflets
from feschtgsport.sources.penny import PennyCatalog, PennyOffers
from feschtgsport.sources.spar import SparCatalog, SparLeaflets, SparOffers

ALL: list[type[Source]] = [
    # catalogue: the whole online assortment with today's price
    BillaCatalog,
    PennyCatalog,
    SparCatalog,
    HoferCatalog,
    LidlCatalog,
    DmCatalog,
    MpreisCatalog,
    GurkerlSearch,
    BipaCatalog,
    MuellerCatalog,
    # promotions straight from the chains' APIs
    BillaOffers,
    PennyOffers,
    SparOffers,
    HoferOffers,
    LidlPlusOffers,
    GurkerlOffers,
    # leaflets (Aktionsblätter) with their pages, and the leaflet offer aggregator
    BillaLeaflets,
    BillaPlusLeaflets,
    SparLeaflets,
    HoferLeaflets,
    LidlLeaflets,
    TundgLeaflets,
    MpreisLeaflets,
    MuellerLeaflets,
    MarktguruOffers,
]

BY_NAME: dict[str, type[Source]] = {cls.name: cls for cls in ALL}


def get(name: str) -> Source:
    """The source with this name; KeyError with the list of known names otherwise."""
    try:
        return BY_NAME[name]()
    except KeyError:
        raise KeyError(f"unknown source {name!r}; known: {', '.join(BY_NAME)}") from None


def select(
    names: list[str] | None = None, kinds: list[str] | None = None, include_experimental: bool = True
) -> list[Source]:
    """The sources to run, in their fixed order: by name, by kind, or all of them.
    An unknown name is an error, not an empty result."""
    for name in names or []:
        get(name)
    out = []
    for cls in ALL:
        if names and cls.name not in names:
            continue
        if kinds and cls.kind not in kinds:
            continue
        if not include_experimental and cls.status != "stable" and not names:
            continue
        out.append(cls())
    return out


__all__ = ["ALL", "BY_NAME", "CatalogSource", "Context", "LeafletSource", "OfferSource", "Source", "get", "select"]
