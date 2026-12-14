"""How chains, regions and leaflet titles read on the page."""

from __future__ import annotations

import re

from feschtgsport.regions import PROVINCES

CHAIN_NAMES = {
    "billa": "BILLA",
    "billa-plus": "BILLA PLUS",
    "spar": "SPAR",
    "hofer": "HOFER",
    "lidl": "LIDL",
    "penny": "PENNY",
    "mpreis": "MPREIS",
    "tundg": "T&G",
    "mueller": "Müller",
    "bipa": "BIPA",
    "dm": "dm",
    "gurkerl": "Gurkerl",
    "adeg": "ADEG",
    "nahundfrisch": "Nah&Frisch",
    "unimarkt": "Unimarkt",
    "metro": "METRO",
    "norma": "NORMA",
    "sutterluety": "Sutterlüty",
    "kastner": "Kastner",
    "transgourmet": "Transgourmet",
    "etsan": "ETSAN",
    "denns": "denn's",
}

REGION_NAMES = {**PROVINCES, "osttirol": "Osttirol"}


def chain_name(slug: str) -> str:
    """The chain as it writes itself; an unknown one is made readable."""
    return CHAIN_NAMES.get(slug, slug.replace("-", " ").title())


def display_title(title: str, chain: str) -> str:
    """The title without the chain in front: under a BILLA PLUS heading,
    "BILLA PLUS Flugblatt KW 51" reads "Flugblatt KW 51"."""
    name = chain_name(chain)
    for prefix in (name, name.replace("&", " & "), chain):
        if not title.lower().startswith(prefix.lower()):
            continue
        rest = re.sub(r"^[\s:–-]+", "", title[len(prefix) :])
        if rest:
            return rest[0].upper() + rest[1:]
    return title
