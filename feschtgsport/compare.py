"""Comparing prices across chains.

Few chains publish barcodes, so the same article is found by its name: the
words of brand and name, without package sizes and filler words, and the
package size itself. Two articles are

* "same" when the barcode matches, or brand and name have (nearly) the same
  words and the package is the same size;
* "similar" when the name shares most of its words and the package is the
  same size, e.g. the house brands' "Vollmilch 3,5 % 1 l" of two chains.

The basket ("Warenkorb") compares everyday goods: for every line, the
article with the lowest price per kg, l or piece of each chain, priced for
the line's quantity.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Optional

from feschtgsport import units
from feschtgsport.storage import CURRENT_DAYS, Store

# words that say nothing about what an article is
STOP = {
    "aus",
    "auf",
    "bei",
    "das",
    "dem",
    "den",
    "der",
    "die",
    "ein",
    "eine",
    "fuer",
    "für",
    "im",
    "in",
    "ja",
    "mit",
    "nach",
    "oder",
    "ohne",
    "pkg",
    "packung",
    "per",
    "pro",
    "stk",
    "stueck",
    "st",
    "und",
    "vom",
    "von",
    "zum",
    "zur",
    "ca",
    "je",
    "x",
}
# the chains' own brands and words of praise: they make two names differ that mean the same article
STOP |= {
    "billa",
    "clever",
    "budget",
    "spar",
    "hofer",
    "milsani",
    "penny",
    "lidl",
    "milbona",
    "pilos",
    "mpreis",
    "dmbio",
    "balea",
    "bipa",
    "merkur",
    "frisch",
    "frische",
    "fett",
    "original",
    "classic",
    "klassisch",
    "premium",
    "fein",
    "feine",
    "echte",
    "oesterreich",
    "oesterreichische",
    "oesterreichischer",
    "oesterreichisches",
    "kaerntner",
    "tiroler",
    "steirische",
    "steirischer",
    "vorarlberger",
    "salzburger",
}
_FOLD = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "é": "e", "è": "e", "á": "a", "à": "a"})
# "500 g", "6x0,5l", "1,5 Liter": sizes are compared as numbers, not as words
_SIZE_WORDS = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:x\s*\d+(?:[.,]\d+)?\s*)?(?:"
    + "|".join(sorted(units.UNITS, key=len, reverse=True))
    + r")\b\.?",
    re.I,
)
_WORD = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)?%?")
SIZE_TOLERANCE = 0.03  # 1 l and 1,02 l are the same package; 0.5 l and 1 l are not
SIMILAR = 0.6  # least likeness of two names to count as comparable
SAME = 0.8  # least likeness of brand and name to count as the same article


@lru_cache(maxsize=8192)
def words(*texts: Optional[str]) -> frozenset[str]:
    """The words that describe an article: lower case, umlauts written out, without sizes and filler words.
    "3,5 %" and "3.5%" become the same word, since milk and yoghurt differ by it."""
    text = " ".join(t for t in texts if t).casefold().translate(_FOLD)
    text = _SIZE_WORDS.sub(" ", text)
    text = re.sub(r"(\d)\s+%", r"\1%", text)
    found = set()
    for word in _WORD.findall(text):
        word = word.replace(",", ".")
        if word in STOP or (len(word) < 2 and not word[0].isdigit()):
            continue
        found.add(word)
    return frozenset(found)


def likeness(a: frozenset[str], b: frozenset[str]) -> float:
    """How alike two sets of words are, from 0 to 1: the mean of shared-of-all and shared-of-the-shorter.
    One name being a longer version of the other ("Vollmilch" and "Frische Vollmilch") still scores well."""
    if not a or not b:
        return 0.0
    shared = len(a & b)
    return (shared / len(a | b) + shared / min(len(a), len(b))) / 2


def same_size(a_quantity: Optional[float], a_unit: Optional[str], b_quantity, b_unit) -> bool:
    """Whether two packages hold the same amount; True when neither says."""
    if not a_quantity or not b_quantity:
        return not a_quantity and not b_quantity
    if a_unit != b_unit:
        return False
    return abs(a_quantity - b_quantity) <= SIZE_TOLERANCE * max(a_quantity, b_quantity)


def like(word: str) -> str:
    """A LIKE pattern for a word of `words()`: the search column keeps the umlauts that the word writes out."""
    for written in ("ae", "oe", "ue", "ss"):
        word = word.replace(written, "%")
    return f"%{word}%"


def _barcode(value: Optional[str]) -> str:
    """A barcode without leading zeros, so EAN-13 and GTIN-14 of one article are equal."""
    return (value or "").strip().lstrip("0")


@dataclass
class Match:
    """An article of another chain and how well it fits."""

    row: sqlite3.Row
    kind: str  # "same" | "similar"
    score: float


def judge(product: sqlite3.Row, other: sqlite3.Row) -> Optional[Match]:
    """Whether `other` is the same article as `product`, a comparable one, or neither."""
    if _barcode(product["gtin"]) and _barcode(product["gtin"]) == _barcode(other["gtin"]):
        return Match(other, "same", 1.0)
    if not same_size(product["quantity"], product["unit"], other["quantity"], other["unit"]):
        return None
    full = likeness(words(product["brand"], product["name"]), words(other["brand"], other["name"]))
    names = likeness(words(product["name"]), words(other["name"]))
    brand = words(product["brand"])
    branded = bool(brand) and brand <= words(other["brand"], other["name"])
    if branded and full >= SAME:
        return Match(other, "same", full)
    if ("bio" in words(product["brand"], product["name"])) != ("bio" in words(other["brand"], other["name"])):
        return None  # organic and conventional goods are not compared
    score = max(full, names)
    shared = words(product["name"]) & words(other["brand"], other["name"])
    if score >= SIMILAR and any(len(word) >= 4 and not word[0].isdigit() for word in shared):
        return Match(other, "similar", score)
    return None


def _candidates(store: Store, product: sqlite3.Row, day: date, limit: int = 1500) -> list[sqlite3.Row]:
    """Articles of other chains that share one of the article's telling words (and its size)."""
    telling = sorted((w for w in words(product["name"]) if len(w) >= 3 and not w[0].isdigit()), key=len, reverse=True)
    if not telling and not product["gtin"]:
        return []
    clauses, args = [], []
    for word in telling[:3]:
        clauses.append("search LIKE ?")
        args.append(like(word))
    if product["gtin"]:
        clauses.append("gtin LIKE ?")
        args.append(f"%{_barcode(product['gtin'])}")
    sql = (
        "SELECT * FROM products WHERE chain != ? AND last_seen >= date(?, ?) AND price > 0 "
        f"AND ({' OR '.join(clauses)})"
    )
    params: list = [product["chain"], day.isoformat(), f"-{CURRENT_DAYS} day", *args]
    if product["quantity"] and product["unit"]:
        low, high = product["quantity"] * (1 - SIZE_TOLERANCE), product["quantity"] * (1 + SIZE_TOLERANCE)
        sql += " AND ((unit = ? AND quantity BETWEEN ? AND ?) OR gtin IS NOT NULL)"
        params += [product["unit"], low, high]
    return store.db.execute(sql + " LIMIT ?", [*params, limit]).fetchall()


def other_chains(store: Store, product: sqlite3.Row, day: Optional[date] = None) -> list[Match]:
    """The best fitting article of every other chain, cheapest first.

    Per chain, the same article wins over a comparable one; among comparable ones,
    the cheapest of those that fit about as well as the best."""
    day = day or date.today()
    by_chain: dict[str, list[Match]] = {}
    for other in _candidates(store, product, day):
        match = judge(product, other)
        if match:
            by_chain.setdefault(other["chain"], []).append(match)
    chosen = []
    for matches in by_chain.values():
        same = [m for m in matches if m.kind == "same"]
        if same:
            chosen.append(min(same, key=lambda m: m.row["price"]))
            continue
        best = max(m.score for m in matches)
        close = [m for m in matches if m.score >= best - 0.1]
        chosen.append(min(close, key=lambda m: (m.row["price"], -m.score)))
    return sorted(chosen, key=lambda m: (m.row["price"], m.row["chain"]))


# ----------------------------------------------------------------------
# the basket
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class BasketItem:
    """One line of the basket: what to look for and how much of it."""

    label: str
    words: tuple[str, ...]  # every one must end a word of the article ("teebutter" ends with "butter")
    quantity: float  # in the base unit
    unit: str  # kg, l or stk
    avoid: tuple[str, ...] = ()  # words that make it another article


BASKET: list[BasketItem] = [
    BasketItem("Vollmilch", ("vollmilch",), 1, "l", ("schokolade", "pulver", "kakao")),
    BasketItem("Butter", ("butter",), 0.25, "kg", ("kraeuter", "knoblauch", "erdnuss")),
    BasketItem("Eier", ("eier",), 10, "stk", ("likoer", "nudeln", "spaetzle", "schokolade")),
    BasketItem("Joghurt natur", ("joghurt", "natur"), 0.5, "kg"),
    BasketItem("Gouda", ("gouda",), 0.25, "kg"),
    BasketItem("Toastbrot", ("toastbrot",), 0.5, "kg"),
    BasketItem("Weizenmehl", ("mehl",), 1, "kg", ("dinkel", "roggen", "vollkorn", "mischung", "backmischung")),
    BasketItem("Kristallzucker", ("zucker",), 1, "kg", ("staub", "vanille", "brauner", "rohrzucker", "gelier")),
    BasketItem("Spaghetti", ("spaghetti",), 0.5, "kg", ("sauce", "sosse", "fertig")),
    BasketItem("Reis", ("reis",), 1, "kg", ("waffel", "milch", "pudding", "essig")),
    BasketItem("Sonnenblumenöl", ("sonnenblumenoel",), 1, "l"),
    BasketItem("Bananen", ("bananen",), 1, "kg", ("chips", "getrocknet", "saft", "smoothie")),
    BasketItem("Äpfel", ("aepfel",), 1, "kg", ("saft", "chips", "mus", "getrocknet", "essig")),
    BasketItem("Kartoffeln", ("kartoffeln",), 2, "kg", ("chips", "pueree", "knoedel", "salat", "pommes")),
    BasketItem("Kaffee, Bohnen", ("kaffee", "bohnen"), 1, "kg", ("kapseln", "pads", "entkoffeiniert")),
    BasketItem("Mineralwasser", ("mineralwasser",), 1.5, "l", ("geschmack",)),
    BasketItem("Toilettenpapier", ("toilettenpapier",), 8, "stk", ("feucht",)),
]


def _fits(item: BasketItem, found: frozenset[str]) -> bool:
    """Whether the words of an article name the basket line."""
    if any(any(word.startswith(bad) or bad in word for word in found) for bad in item.avoid):
        return False
    return all(any(word.endswith(wanted) for word in found) for wanted in item.words)


def costs(row: sqlite3.Row, quantity: float) -> tuple[float, float]:
    """Today's price and the normal price of `quantity` base units of an article, from its package price."""
    regular = row["regular_price"] if row["on_promotion"] and (row["regular_price"] or 0) > row["price"] else None
    share = quantity / row["quantity"]
    return round(row["price"] * share, 2), round((regular or row["price"]) * share, 2)


def basket_line(store: Store, item: BasketItem, day: Optional[date] = None) -> dict[str, sqlite3.Row]:
    """For one basket line, the article with the lowest price per unit of every chain.
    Packages between half and twice the line's size count, so a 2.5 kg sack competes with a 2 kg one."""
    day = day or date.today()
    rows = store.db.execute(
        "SELECT * FROM products WHERE last_seen >= date(?, ?) AND search LIKE ? AND unit = ? "
        "AND quantity BETWEEN ? AND ? AND price > 0",
        (day.isoformat(), f"-{CURRENT_DAYS} day", like(item.words[0]), item.unit, item.quantity / 2, item.quantity * 2),
    ).fetchall()
    best: dict[str, sqlite3.Row] = {}
    for row in rows:
        if not _fits(item, words(row["brand"], row["name"])):
            continue
        held = best.get(row["chain"])
        if held is None or (row["price"] / row["quantity"], row["price"]) < (
            held["price"] / held["quantity"],
            held["price"],
        ):
            best[row["chain"]] = row
    return best
