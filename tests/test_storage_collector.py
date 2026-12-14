import asyncio
import json
import sqlite3
from datetime import date

import httpx
import pytest

from feschtgsport import heisse_preise, sources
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


async def collect_with(store, *chosen, **options):
    http = Http(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="{}")))
    try:
        return {result.source: result for result in await collect(list(chosen), store, http=http, **options)}
    finally:
        await http.close()


async def test_database_error_of_one_source_does_not_stop_the_rest(monkeypatch):
    s = Store(":memory:")

    def locked(offers):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(s, "save_offers", locked)
    results = await collect_with(s, Broken(), Good())
    assert results["good"].status == "ok" and results["good"].products == 1
    assert results["broken"].status == "error" and "locked" in results["broken"].error


class Asking(CatalogSource):
    """Sends `calls` requests and lets the other sources run in between."""

    chain = "billa"

    def __init__(self, name, calls):
        self.name, self.calls = name, calls

    async def fetch(self, ctx):
        for _ in range(self.calls):
            await ctx.http.get_json("https://api.example/x")
            await asyncio.sleep(0)
        yield prod(1.0)


async def test_requests_are_counted_per_source():
    results = await collect_with(Store(":memory:"), Asking("one", 1), Asking("five", 5))
    assert (results["one"].requests, results["five"].requests) == (1, 5)


async def test_progress_is_reported():
    seen = []
    await collect_with(Store(":memory:"), Good(), on_progress=lambda r: seen.append((r.status, r.records)))
    assert seen == [("running", 0), ("ok", 1)]


def test_unknown_source_names_are_an_error():
    with pytest.raises(KeyError, match="bila"):
        sources.select(["billa", "bila"])


def article(chain, pid, name, price, unit_price=None, **extra):
    return Product(chain=chain, id=pid, name=name, price=price, unit_price=unit_price, unit="kg", **extra)


def test_product_search_pages_sorts_and_counts():
    s = Store(":memory:")
    today = date(2026, 12, 14)
    s.save_products(
        [
            article("billa", "1", "Buttermilch", 0.99, 1.98),
            article("billa", "2", "Teebutter", 2.49, 9.96),
            article("hofer", "3", "Butter", 1.99, 7.96),
            article("spar", "4", "ÖSTERREICHISCHE Butter 100%", 2.29, 9.16),
        ],
        today,
    )
    s.save_products([article("lidl", "5", "Butter alt", 1.0, 4.0)], date(2026, 10, 1))
    names = [row["name"] for row in s.search_products("butter", day=today)]
    assert names == ["Butter", "ÖSTERREICHISCHE Butter 100%", "Buttermilch", "Teebutter"]
    assert [row["id"] for row in s.search_products("butter", sort="unit_price", day=today, limit=2, offset=1)] == [
        "3",
        "4",
    ]
    assert s.count_products("butter", today) == {"billa": 2, "hofer": 1, "spar": 1}
    assert [row["id"] for row in s.search_products("österreichische")] == ["4"]
    assert [row["id"] for row in s.search_products("100%")] == ["4"] and s.search_products("%") != []


def test_offers_sort_by_discount_and_count_per_chain():
    s = Store(":memory:")
    offers = [("a", 1.0, 2.0), ("b", 1.0, 4.0), ("c", 1.0, None)]
    s.save_offers([Offer("t", "billa", i, "Käse", price=p, regular_price=r) for i, p, r in offers], date(2026, 12, 14))
    rows = s.current_offers("käse", day=date(2026, 12, 14), sort="discount")
    assert [row["id"] for row in rows] == ["b", "a", "c"]
    assert s.count_offers("käse", date(2026, 12, 14)) == {"billa": 3}


def test_same_barcode_at_another_chain():
    s = Store(":memory:")
    s.save_products(
        [
            article("dm", "1", "Elmex", 3.95, gtin="4260344221493"),
            article("mpreis", "2", "Elmex", 4.5, gtin="04260344221493"),
        ]
    )
    assert [row["chain"] for row in s.same_article(s.product("dm", "1"))] == ["mpreis"]


def test_database_from_before_the_search_column_is_upgraded(tmp_path):
    path = str(tmp_path / "old.db")
    with Store(path) as s:
        s.save_products([prod(1.0)])
        s.save_offers([Offer("t", "billa", "1", "Käse", price=1.0)])
        for table in ("products", "offers"):
            s.db.execute(f"ALTER TABLE {table} DROP COLUMN search")
        s.db.commit()
    with Store(path) as s:
        assert s.search_products("milch") and s.current_offers("käse")
