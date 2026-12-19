import json

from feschtgsport.sources import marktguru
from tests.conftest import collect_all

HOME = (
    '<html><script type="application/json">'
    + json.dumps({"config": {"apiKey": "API-KEY-1234567890abcdef", "clientKey": "CLIENT-KEY-1234567890"}})
    + "</script></html>"
)


def offer(oid, retailer="ADEG", product="Bergkäse", price=2.49, old=3.29, industry="Supermarkt"):
    return {
        "id": oid,
        "product": {"name": product},
        "brand": {"name": "Schärdinger"},
        "description": "200 g, mit jö Bonus Club",
        "advertisers": [{"name": retailer}],
        "industries": [{"name": industry}],
        "categories": [{"id": 7, "name": "Käse"}],
        "price": price,
        "oldPrice": old,
        "referencePrice": 12.45,
        "unit": {"shortName": "kg"},
        "volume": 200,
        "quantity": 1,
        "validityDates": [{"from": "2026-12-13T23:00:00Z", "to": "2026-12-19T22:59:00Z"}],
    }


def test_keys_and_parse():
    assert marktguru.extract_keys(HOME) == ("API-KEY-1234567890abcdef", "CLIENT-KEY-1234567890")
    o = marktguru.parse_offer(offer(1))
    assert (o.chain, o.title, o.price, o.regular_price, o.unit_price, o.unit) == (
        "adeg",
        "Bergkäse",
        2.49,
        3.29,
        12.45,
        "kg",
    )
    assert (str(o.valid_from), str(o.valid_to), o.requires_loyalty) == ("2026-12-14", "2026-12-19", True)
    assert marktguru.parse_offer(offer(2, retailer="XXXLutz", industry="Möbelhaus")) is None
    # marktguru renamed "Drogerie" to "Drogerie & Gesundheit" in December 2026
    drugstore = marktguru.parse_offer(offer(3, retailer="Müller", product="Shampoo", industry="Drogerie & Gesundheit"))
    assert drugstore is not None and drugstore.chain == "mueller"
    assert marktguru.chain_slug("BILLA PLUS") == "billa-plus"
    assert marktguru.chain_slug("T&G") == "tundg"
    assert marktguru.chain_slug("INTERSPAR") == "spar"
    assert marktguru.chain_slug("Nah&Frisch") == "nahundfrisch"
    assert marktguru.chain_slug("dm drogerie markt") == "dm"


async def test_sweep_dedupes_and_sends_keys(router, ctx, monkeypatch):
    monkeypatch.setattr(marktguru, "SWEEP", ["käse", "milch"])
    router.on("www.marktguru.at/", HOME)
    router.on(
        "api.marktguru.at/api/v1/offers/search",
        lambda r: {
            "totalResults": 2,
            "results": [offer(1), offer(2 if r.url.params["q"] == "käse" else 3, retailer="Hofer")],
        },
    )
    got = await collect_all(marktguru.MarktguruOffers().fetch(ctx))
    assert sorted(o.id for o in got) == ["1", "2", "3"]
    req = router.sent("api.marktguru.at")[0]
    assert req.headers["x-apikey"].startswith("API-KEY") and req.headers["x-clientkey"].startswith("CLIENT")
    assert req.url.params["zipCode"] == "9020"


async def test_rotated_keys_are_read_again(router, ctx, monkeypatch):
    monkeypatch.setattr(marktguru, "SWEEP", ["käse"])
    router.on("www.marktguru.at/", HOME)
    calls = {"n": 0}

    def search(r):
        calls["n"] += 1
        return 401 if calls["n"] == 1 else {"totalResults": 1, "results": [offer(5)]}

    router.on("api.marktguru.at/api/v1/offers/search", search)
    got = await collect_all(marktguru.MarktguruOffers().fetch(ctx))
    assert [o.id for o in got] == ["5"] and len(router.sent("www.marktguru.at/")) == 2
