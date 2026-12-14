import json
import sqlite3
from datetime import date

import httpx
import pytest

from feschtgsport import heisse_preise
from feschtgsport.collector import collect
from feschtgsport.http import Http, SourceError
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources.base import CatalogSource, OfferSource
from feschtgsport.storage import Store


def test_store_context_manager_closes_connection():
    with Store(":memory:") as s:
        s.save_leaflets([])
        connection = s.db
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def prod(price, promo=False, regular=None):
    return Product(
        chain="billa",
        id="00-1",
        name="Milch",
        price=price,
        regular_price=regular,
        on_promotion=promo,
        unit_price=price,
        unit="l",
        quantity=1.0,
    )


def test_history_only_grows_on_change():
    s = Store(":memory:")
    s.save_products([prod(1.39)], date(2026, 12, 1))
    s.save_products([prod(1.39)], date(2026, 12, 2))
    s.save_products([prod(1.19, True, 1.39)], date(2026, 12, 3))
    s.save_products([prod(1.39)], date(2026, 12, 10))
    hist = [(r["date"], r["price"], r["on_promotion"]) for r in s.history("billa", "00-1")]
    assert hist == [("2026-12-01", 1.39, 0), ("2026-12-03", 1.19, 1), ("2026-12-10", 1.39, 0)]
    row = s.search_products("milch")[0]
    assert (row["first_seen"], row["last_seen"], row["price"]) == ("2026-12-01", "2026-12-10", 1.39)


def test_offers_and_leaflets_upsert():
    s = Store(":memory:")
    o = Offer(
        source="marktguru",
        chain="adeg",
        id="1",
        title="Bergkäse",
        price=2.49,
        valid_from=date(2026, 12, 14),
        valid_to=date(2026, 12, 19),
    )
    s.save_offers([o], date(2026, 12, 14))
    s.save_offers([o], date(2026, 12, 15))
    rows = s.current_offers("käse", day=date(2026, 12, 15))
    assert len(rows) == 1 and rows[0]["first_seen"] == "2026-12-14" and rows[0]["last_seen"] == "2026-12-15"
    assert s.current_offers("käse", day=date(2026, 12, 20)) == []
    s.save_leaflets(
        [Leaflet(source="billa-flugblatt", chain="billa", id="kw51", title="BILLA KW 51", valid_to=date(2026, 12, 23))],
        date(2026, 12, 17),
    )
    assert s.current_leaflets(day=date(2026, 12, 17))[0]["title"] == "BILLA KW 51"


class Good(CatalogSource):
    name, chain = "good", "billa"

    async def fetch(self, ctx):
        yield prod(1.0)


class Broken(OfferSource):
    name, chain = "broken", "spar"

    async def fetch(self, ctx):
        yield Offer(source="broken", chain="spar", id="1", title="x", price=1.0)
        raise SourceError("api.example answered HTTP 403", 403)


async def test_one_broken_source_does_not_stop_the_rest():
    s = Store(":memory:")
    http = Http(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    results = {r.source: r for r in await collect([Broken(), Good()], s, http=http)}
    await http.close()
    assert results["good"].status == "ok" and results["good"].products == 1
    assert results["broken"].status == "error" and results["broken"].offers == 1  # kept what it got
    assert {r["source"]: r["status"] for r in s.last_runs()} == {"broken": "error", "good": "ok"}


async def test_collect_rejects_invalid_parallelism():
    s = Store(":memory:")
    http = Http(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(ValueError, match="parallel must be at least 1"):
        await collect([Good()], s, parallel=0, http=http)
    await http.close()


def test_heisse_preise_import(tmp_path):
    path = tmp_path / "hp.json"
    path.write_text(
        json.dumps(
            [
                {
                    "store": "billa",
                    "id": "00-1",
                    "name": "Milch",
                    "price": 1.39,
                    "unit": "ml",
                    "quantity": 1000,
                    "priceHistory": [{"date": "2026-02-01", "price": 1.39}, {"date": "2023-01-02", "price": 1.19}],
                },
                {
                    "store": "reweDe",
                    "id": "x",
                    "name": "skip",
                    "price": 1,
                    "priceHistory": [{"date": "2026-01-01", "price": 1}],
                },
            ]
        )
    )
    s = Store(":memory:")
    assert heisse_preise.import_file(s, str(path)) == {"billa": 1}
    s.save_products([prod(1.49)], date(2026, 12, 14))
    hist = [(r["date"], r["price"]) for r in s.history("billa", "00-1")]
    assert hist == [("2023-01-02", 1.19), ("2026-02-01", 1.39), ("2026-12-14", 1.49)]
    row = s.search_products("milch")[0]
    assert row["first_seen"] == "2023-01-02" and row["quantity"] == 1.0 and row["unit"] == "l"


def test_open_ended_offers_expire_when_no_longer_listed():
    s = Store(":memory:")
    o = Offer(
        source="hofer-aktionen",
        chain="hofer",
        id="2026-12-14:1",
        title="Christstollen",
        price=4.99,
        valid_from=date(2026, 12, 14),
    )
    s.save_offers([o], date(2026, 12, 14))
    assert len(s.current_offers(day=date(2026, 12, 15))) == 1
    assert s.current_offers(day=date(2026, 12, 20)) == []  # no run has seen it since the 14th
