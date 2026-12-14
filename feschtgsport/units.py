"""Money, package sizes, unit prices and dates, brought to one shape across
the chains: euros as floats, every quantity and unit price in kg, l or stk,
and every day as the Austrian calendar day."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

VIENNA = ZoneInfo("Europe/Vienna")

# unit as the chains write it -> (base unit, how many base units one of it is)
UNITS: dict[str, tuple[str, float]] = {
    "kg": ("kg", 1),
    "kilo": ("kg", 1),
    "kilogramm": ("kg", 1),
    "kgm": ("kg", 1),
    "g": ("kg", 0.001),
    "gr": ("kg", 0.001),
    "gramm": ("kg", 0.001),
    "grm": ("kg", 0.001),
    "dag": ("kg", 0.01),
    "dkg": ("kg", 0.01),
    "l": ("l", 1),
    "lt": ("l", 1),
    "ltr": ("l", 1),
    "liter": ("l", 1),
    "ml": ("l", 0.001),
    "mlt": ("l", 0.001),
    "milliliter": ("l", 0.001),
    "cl": ("l", 0.01),
    "dl": ("l", 0.1),
    "stk": ("stk", 1),
    "stück": ("stk", 1),
    "stueck": ("stk", 1),
    "st": ("stk", 1),
    "piece": ("stk", 1),
    "pcs": ("stk", 1),
    "pkg": ("stk", 1),
    "packung": ("stk", 1),
    "pa": ("stk", 1),
    "bl": ("stk", 1),
    "blatt": ("stk", 1),
    "wg": ("stk", 1),
    "wl": ("stk", 1),
    "waschgang": ("stk", 1),
    "waschgänge": ("stk", 1),
    "rolle": ("stk", 1),
    "rollen": ("stk", 1),
    "beutel": ("stk", 1),
    "tabs": ("stk", 1),
    "tab": ("stk", 1),
    "portion": ("stk", 1),
    "portionen": ("stk", 1),
    "bund": ("stk", 1),
    "fl": ("stk", 1),
    "flasche": ("stk", 1),
    "dose": ("stk", 1),
    "anw": ("stk", 1),
    "anwendung": ("stk", 1),
    "anwendungen": ("stk", 1),
    "paar": ("stk", 1),
    "tasse": ("stk", 1),
    "kapseln": ("stk", 1),
    "kapsel": ("stk", 1),
    "m": ("m", 1),
    "meter": ("m", 1),
    "cm": ("m", 0.01),
}

_NUMBER = r"\d+(?:[.,]\d+)?"


def number(text: Any) -> Optional[float]:
    """ "1,5" or "1.5" or 1.5 -> 1.5; thousands separators are not used in
    grocery prices, so the last separator is the decimal one."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    if not isinstance(text, str):
        return None
    match = re.search(_NUMBER, text.replace("\xa0", " "))
    return float(match[0].replace(",", ".")) if match else None


def money(value: Any) -> Optional[float]:
    """ "€ 1,42", "3,45 €", "1.42", 1.42 -> 1.42. Bare "-.99" style prices
    ("-,99") become 0.99."""
    if isinstance(value, str):
        value = re.sub(r"(?<!\d)[-–]([.,]\d)", r"0\1", value)
    out = number(value)
    return round(out, 2) if out is not None else None


def cents(value: Any) -> Optional[float]:
    """Integer cents -> euros."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            value = float(value)  # "199"
        except (TypeError, ValueError):
            return None
    return round(value / 100, 2)


def base_unit(unit: Optional[str]) -> Optional[tuple[str, float]]:
    """The base unit for a unit and the factor to it, e.g. g gives ("kg", 0.001); None when unknown."""
    if not unit:
        return None
    return UNITS.get(unit.strip().lower().rstrip("."))


def normalize(quantity: Any, unit: Optional[str]) -> tuple[Optional[float], Optional[str]]:
    """(500, "g") -> (0.5, "kg")."""
    base = base_unit(unit)
    q = number(quantity) if quantity not in (None, "") else 1.0
    if not base or q is None or q <= 0:
        return None, None
    return round(q * base[1], 6), base[0]


_SIZE = re.compile(
    rf"(?:(?P<count>\d+)\s*[x×]\s*)?(?P<qty>{_NUMBER})?\s*(?P<unit>[a-zA-ZäöüÄÖÜ]+\.?)",
)


def parse_size(text: Optional[str]) -> tuple[Optional[float], Optional[str]]:
    """A package size as printed -> (quantity in base unit, base unit).
    "500 g" -> (0.5, "kg"); "6 x 0,5 l" -> (3.0, "l"); "10 Stück" -> (10, "stk");
    "per kg" / "1 kg lose" -> (1, "kg"); "per Stück" -> (1, "stk"). The last size in the text wins, so
    "Je 250 g" and "Packung 500 g" work too."""
    if not text:
        return None, None
    text = re.sub(r"\b(?:per|pro) (?=kg\b|stück\b|stk\b)", "1 ", text.replace("\xa0", " ").lower())
    found: tuple[Optional[float], Optional[str]] = (None, None)
    for m in _SIZE.finditer(text):
        base = base_unit(m["unit"])
        if not base or (m["qty"] is None and m["count"] is None):
            continue
        qty = number(m["qty"]) if m["qty"] else 1.0
        count = int(m["count"]) if m["count"] else 1
        found = (round(count * qty * base[1], 6), base[0])
    return found


def per_base(price: Optional[float], quantity: Any, unit: Optional[str]) -> tuple[Optional[float], Optional[str]]:
    """`price` for `quantity` `unit` -> price per 1 base unit.
    (6.90, 100, "ml") -> (69.0, "l")."""
    if price is None:
        return None, None
    q, base = normalize(quantity, unit)
    if not q or not base:
        return None, None
    value = price / q
    # a cotton pad costs 0.0166 a piece; two decimals would make that 0.02
    return round(value, 2 if value >= 0.1 else 4), base


# "6,90 € je 100 ml", "€ 1,88/1 kg", "2,76 €/L", "1 kg = 11.96", "(1 l = € 1,45)"
_UNIT_PRICE_A = re.compile(rf"({_NUMBER})\s*€?\s*(?:je|/|pro|per)\s*({_NUMBER})?\s*([a-zA-Zä]+)")
_UNIT_PRICE_B = re.compile(rf"({_NUMBER})?\s*([a-zA-Zä]+)\s*=\s*€?\s*({_NUMBER})")


def parse_unit_price(text: Optional[str]) -> tuple[Optional[float], Optional[str]]:
    """A unit price as a chain prints it -> (price per base unit, base unit)."""
    if not text:
        return None, None
    t = text.replace("\xa0", " ").replace("€ ", "€")
    m = _UNIT_PRICE_B.search(t)
    if m and base_unit(m[2]):
        return per_base(money(m[3]), m[1] or 1, m[2])
    m = _UNIT_PRICE_A.search(t)
    if m and base_unit(m[3]):
        return per_base(money(m[1]), m[2] or 1, m[3])
    return None, None


def unit_price_of(price: Optional[float], quantity: Optional[float], unit: Optional[str]) -> Optional[float]:
    """Unit price from a price and an already normalised quantity."""
    if price is None or not quantity or not unit:
        return None
    value = price / quantity
    return round(value, 2 if value >= 0.1 else 4)


def to_day(value: Any) -> Optional[date]:
    """An API date -> the Austrian calendar day.
    "2026-12-24" -> that day; "2026-12-24T22:59:59Z" -> 2026-12-24 (23:59 in
    Vienna); epoch seconds or milliseconds -> their Vienna day."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return (value.astimezone(VIENNA) if value.tzinfo else value).date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds, timezone.utc).astimezone(VIENNA).date()
    if isinstance(value, str):
        s = value.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return date.fromisoformat(s)
        m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
        if m:
            return date(int(m[3]), int(m[2]), int(m[1]))
        try:
            moment = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
        return (moment.astimezone(VIENNA) if moment.tzinfo else moment).date()
    return None


def clean_text(text: Any) -> Optional[str]:
    """Text without HTML tags and extra spaces; None when nothing is left."""
    if not isinstance(text, str):
        return None
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None
