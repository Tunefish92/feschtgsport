"""Postcodes to Austrian provinces, which decide the regional leaflets."""

from __future__ import annotations

from typing import Optional

# slug as BILLA's leaflet URLs use it -> province name as SPAR's API uses it
PROVINCES = {
    "wien": "Wien",
    "niederoesterreich": "Niederösterreich",
    "burgenland": "Burgenland",
    "oberoesterreich": "Oberösterreich",
    "salzburg": "Salzburg",
    "steiermark": "Steiermark",
    "kaernten": "Kärnten",
    "tirol": "Tirol",
    "vorarlberg": "Vorarlberg",
}


def province_slug(plz: Optional[str]) -> str:
    """The province of an Austrian postcode as a URL slug ("9020" -> "kaernten").
    East Tyrol (99xx) belongs to Tyrol and 67xx-69xx to Vorarlberg; 2xxx and
    3xxx are both Lower Austria."""
    plz = (plz or "1010").strip()
    if plz[:2] in ("67", "68", "69"):
        return "vorarlberg"
    if plz[:2] == "99":
        return "tirol"
    return {
        "1": "wien",
        "2": "niederoesterreich",
        "3": "niederoesterreich",
        "4": "oberoesterreich",
        "5": "salzburg",
        "6": "tirol",
        "7": "burgenland",
        "8": "steiermark",
        "9": "kaernten",
    }.get(plz[:1], "wien")


def province_name(plz: Optional[str]) -> str:
    """The German name of the province a postcode lies in."""
    return PROVINCES[province_slug(plz)]
