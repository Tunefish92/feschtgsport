from datetime import date, timedelta

from feschtgsport.sources import spar
from tests.conftest import collect_all


def ff_hit(pid, price=1.42, ppu="1.42€/L", desc="1 Liter", title="SPAR", name="Vollmilch", **extra):
    return {
        "masterValues": {
            "product-number": pid,
            "title": title,
            "short-description": name,
            "short-description-3": desc,
            "price": price,
            "price-per-unit": ppu,
            "biolevel": "Bio" if "Bio" in name else "",
            "url": f"/shop/lebensmittel/x/p/{pid}",
            **extra,
        }
    }


def app_item(pid="2020000711179", cents=142, savings=0, angebot=False):
    def money(c):
        return {"isNegative": False, "integer": c // 100, "fraction": c % 100}

    return {
        "id": pid,
        "name1": "SPAR",
        "name2": "Kärntner Vollmilch",
        "name3": "1 L",
        "price": {
            "calculatedPrice": money(cents),
            "comparisonPrice_price": money(cents),
            "comparisonPrice_unit": "L",
            "comparisonPrice_quantity": 1,
            "savings": money(savings),
            "inAngebot": angebot,
            "validTo": "2026-12-16T22:59:00Z",
        },
    }


def test_factfinder_parse():
    p = spar.parse_factfinder(ff_hit("2020000711179", name="Bio Vollmilch"))
    assert (p.id, p.price, p.unit_price, p.unit, p.quantity, p.bio) == ("2020000711179", 1.42, 1.42, "l", 1.0, True)
    assert p.url == "https://www.interspar.at/shop/lebensmittel/x/p/2020000711179"
    weighed = spar.parse_factfinder(
        ff_hit("1", price=3.5, ppu="13.98€/kg", desc="", name="Emmentaler per kg", **{"quantity-selector": True})
    )
    assert (weighed.price, weighed.unit) == (13.98, "kg")


async def test_factfinder_pages_until_short_page(router, ctx, monkeypatch):
    monkeypatch.setattr(spar, "FF_PAGE", 2)
    router.on(
        "search-spar.spar-ics.com",
        lambda r: {"hits": [ff_hit("a"), ff_hit("b")]} if r.url.params["page"] == "1" else {"hits": [ff_hit("c")]},
    )
    got = await collect_all(spar.SparCatalog().fetch(ctx))
    assert [p.id for p in got] == ["a", "b", "c"]
    assert [q["page"] for q in router.params("search-spar.spar-ics.com")] == ["1", "2"]


def test_app_item_promotion():
    p = spar.parse_app_item(app_item(cents=119, savings=30, angebot=True))
    assert (p.price, p.regular_price, p.on_promotion, p.quantity) == (1.19, 1.49, True, 1.0)
    assert p.promotion_to == date(2026, 12, 16)


async def test_offers_page_through_the_app_api(router, ctx):
    router.on(
        "api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public/productworld/productsearch/1",
        {"totalHits": 33, "items": [app_item(str(i), angebot=True) for i in range(32)]},
    )
    router.on(
        "api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public/productworld/productsearch/2",
        {"totalHits": 33, "items": [app_item("32", angebot=True)]},
    )
    got = await collect_all(spar.SparOffers().fetch(ctx))
    assert len(got) == 33 and got[0].source == "spar-aktionen"
    assert router.params("api-scp.spar-ics.com")[0]["filter"] == "inAngebot:true"
    assert router.sent("api-scp.spar-ics.com")[0].headers["sp-app-language"] == "de"


async def test_leaflets_follow_the_province(router, ctx):
    today = date.today()
    start, end = today - timedelta(days=2), today + timedelta(days=4)
    router.on(
        "api-scp.spar-ics.com/mobile/b2c/apps/spar/v1/spar-app-at/v9/public/catalog",
        {
            "regions": [
                {
                    "name": "Kärnten",
                    "types": [
                        {
                            "name": "SPAR",
                            "leaflets": [
                                {
                                    "name": "Flugblatt KW 51",
                                    "url": "https://x/1",
                                    "validFrom": f"{start}T23:00:00Z",
                                    "validTo": f"{end}T22:55:00Z",
                                },
                                {
                                    "name": "Partyservice",
                                    "url": "https://x/2",
                                    "validFrom": "2024-10-13T00:00:00Z",
                                    "validTo": "2028-12-31T00:00:00Z",
                                },
                            ],
                        }
                    ],
                },
                {"name": "Wien", "types": [{"name": "SPAR", "leaflets": [{"name": "W", "url": "https://x/3"}]}]},
            ]
        },
    )
    got = await collect_all(spar.SparLeaflets().fetch(ctx))
    assert [l.url for l in got] == ["https://x/1"]
    assert got[0].valid_from == start + timedelta(days=1) and got[0].region == "Kärnten"


async def test_factfinder_that_ignores_paging_does_not_loop(router, ctx, monkeypatch):
    monkeypatch.setattr(spar, "FF_PAGE", 2)
    router.on("search-spar.spar-ics.com", {"hits": [ff_hit("a"), ff_hit("b")]})
    got = await collect_all(spar.SparCatalog().fetch(ctx))
    assert [p.id for p in got] == ["a", "b"] and len(router.calls) == 2
