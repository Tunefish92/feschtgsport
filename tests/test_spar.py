from datetime import date, timedelta

from feschtgsport.sources import ipaper, spar
from tests.conftest import collect_all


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


def test_price_before_a_promotion_comes_from_statt_preis():
    item = app_item(cents=3999, angebot=True)
    item["price"]["stattPrice"] = {"isNegative": False, "integer": 44, "fraction": 99}
    p = spar.parse_app_item(item)
    assert (p.price, p.regular_price, p.on_promotion) == (39.99, 44.99, True)


def test_article_whose_name_sits_in_the_brand_field():
    item = {**app_item(), "name1": "SPAR BIO- Grünkern 500g", "name2": None}
    p = spar.parse_app_item(item)
    assert (p.name, p.brand) == ("SPAR BIO- Grünkern 500g", None)


async def test_catalog_lists_the_whole_assortment_without_a_filter(router, ctx):
    router.on(
        "api-scp.spar-ics.com",
        lambda r: {
            "totalHits": 34,
            "items": [app_item(str(i)) for i in range(32)]
            if r.url.path.endswith("/1")
            else [app_item("31"), app_item("32")],
        },
    )
    got = await collect_all(spar.SparCatalog().fetch(ctx))
    assert len(got) == 33  # article 31 came twice
    assert all("filter" not in query for query in router.params("api-scp.spar-ics.com"))


FLIPBOOK = """<script>window.staticSettings ={"image":{"normalWidth":700},"pages":[1,2,3],"spreads":[[1],[2,3]],
"aws":{"url":"https://cdn.ipaper.io/iPaper/Papers/b8ba/","fileUrl":"https://files.cdn.ipaper.io/","policy":"token=HS256-x\\u0026token_path=%2fb8ba%2f\\u0026expires=1797355357"}}</script>"""


def test_ipaper_flipbook():
    book = ipaper.parse(FLIPBOOK)
    assert book.images()[1] == "https://cdn.ipaper.io/iPaper/Papers/b8ba/Pages/2/Zoom.jpg" and len(book.images()) == 3
    assert book.policy == "token=HS256-x&token_path=%2fb8ba%2f&expires=1797355357" and book.expires == 1797355357
    assert ipaper.parse("<html>something else</html>") is None
    assert ipaper.parse(FLIPBOOK.replace("cdn.ipaper.io/iPaper/Papers", "evil.example/x")) is None


async def test_spar_leaflets_get_their_pages_from_the_flipbook(router, ctx):
    until = (date.today() + timedelta(days=4)).isoformat()
    leaflet = {"name": "Flugblatt", "url": "https://flugblatt.spar.at/kaernten/1", "validTo": until}
    router.on(
        "api-scp.spar-ics.com", {"regions": [{"name": "Kärnten", "types": [{"name": "SPAR", "leaflets": [leaflet]}]}]}
    )
    router.on("flugblatt.spar.at", FLIPBOOK)
    (got,) = await collect_all(spar.SparLeaflets().fetch(ctx))
    assert got.pages == 3 and "token" not in got.page_images[0]  # the policy expires, so it is not stored
