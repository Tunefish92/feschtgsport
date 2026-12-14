"""Import the price history of heisse-preise.io (Mario Zechner, MIT).

  https://heisse-preise.io/data/latest-canonical.json

is one JSON array of items {store, id, name, price, priceHistory: [{date, price}],
unit, quantity, bio, url}. Its BILLA and SPAR ids are the same ones the
billa and spar sources use and its dm ids are GTINs like ours, so those
histories continue seamlessly; for HOFER and LIDL the old shop ids differ
from today's, and those items stay as separate, historical products.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterator, Optional

from feschtgsport import units
from feschtgsport.storage import Store, search_text

log = logging.getLogger(__name__)

URL = "https://heisse-preise.io/data/latest-canonical.json"

# Heisse Preise store -> our chain (German and Slovenian stores are skipped)
STORES = {
    "billa": "billa",
    "spar": "spar",
    "hofer": "hofer",
    "lidl": "lidl",
    "dm": "dm",
    "penny": "penny",
    "mpreis": "mpreis",
    "unimarkt": "unimarkt",
    "bipa": "bipa",
    "mueller": "mueller",
}

URL_PREFIX = {
    "billa": "https://shop.billa.at/produkte/",
    "penny": "https://www.penny.at/produkte/",
    "mpreis": "https://www.mpreis.at/shop/p/",
    "dm": "https://www.dm.at/product-p",
}


def items(path: str) -> Iterator[dict]:
    """Yields the articles of an export; both a bare JSON array and one under "items" are accepted."""
    with open(path, "rb") as fh:
        data = json.load(fh)
    yield from data if isinstance(data, list) else data.get("items", [])


def import_file(store: Store, path: str, chains: Optional[set[str]] = None) -> dict[str, int]:
    """Writes the price histories of an export into the database, in one transaction.

    Only the given chains are read (all known ones when none are given). Prices that
    are already stored for a day stay. Returns the number of articles per chain.
    """
    counts: dict[str, int] = {}
    with store.db:
        for item in items(path):
            chain = STORES.get(str(item.get("store")))
            if not chain or (chains and chain not in chains) or not item.get("id"):
                continue
            pid = str(item["id"])
            history = sorted((h for h in item.get("priceHistory") or [] if h.get("date")), key=lambda h: h["date"])
            if not history:
                continue
            quantity, unit = units.normalize(item.get("quantity"), item.get("unit"))
            last_day = history[-1]["date"][:10]
            first_day = history[0]["date"][:10]
            for h in history:
                store.db.execute(
                    "INSERT OR IGNORE INTO prices (chain, id, date, price, on_promotion) VALUES (?,?,?,?,0)",
                    (chain, pid, h["date"][:10], units.money(h.get("price"))),
                )
            url = item.get("url")
            if url and not str(url).startswith("http"):
                url = URL_PREFIX.get(chain, "") + str(url) if chain in URL_PREFIX else None
            price = units.money(item.get("price"))
            store.db.execute(
                """INSERT INTO products (chain, id, name, quantity, unit, bio, url, price, unit_price, on_promotion,
                       first_seen, last_seen, search) VALUES (?,?,?,?,?,?,?,?,?,0,?,?,?)
                   ON CONFLICT (chain, id) DO UPDATE SET first_seen=MIN(first_seen, excluded.first_seen),
                       quantity=COALESCE(quantity, excluded.quantity), unit=COALESCE(unit, excluded.unit),
                       url=COALESCE(url, excluded.url)""",
                (
                    chain,
                    pid,
                    str(item.get("name") or pid).strip(),
                    quantity,
                    unit,
                    int(bool(item.get("bio"))),
                    url,
                    price,
                    units.unit_price_of(price, quantity, unit),
                    first_day,
                    last_day,
                    search_text(str(item.get("name") or pid).strip()),
                ),
            )
            counts[chain] = counts.get(chain, 0) + 1
    return counts


async def download(http, target: Path) -> Path:
    """Fetch the archive (a few hundred MB) to `target`."""
    target.parent.mkdir(parents=True, exist_ok=True)
    async with http.client.stream("GET", URL, timeout=600) as response:
        response.raise_for_status()
        with open(target, "wb") as fh:
            async for chunk in response.aiter_bytes(1 << 20):
                fh.write(chunk)
    return target
