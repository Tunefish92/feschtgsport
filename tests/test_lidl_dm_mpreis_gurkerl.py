from feschtgsport.sources import dm, gurkerl, lidl, mpreis
from tests.conftest import collect_all


def lidl_item(pid="11030371", price=2.99, plus=None, old=None):
    region = {
        "currentPrice": {
            "price": price,
            "basePrice": {"text": "1 kg = 11.96"},
            "packaging": {"text": "Je 250 g"},
            "startDate": "2026-12-10T00:00:00Z",
            "endDate": "2026-12-16T22:59:59Z",
            **({"oldPrice": old} if old else {}),
        }
    }
    if plus:
        region["currentLidlPlusPrice"] = {"price": {"price": plus}}
    return {
        "gridbox": {
            "data": {
                "fullTitle": "Deluxe Butter",
                "canonicalUrl": f"/p/deluxe-butter/p{pid}",
                "brand": {"name": "Deluxe"},
                "regionsPrices": {"1": region},
                "regionsV2": {"1": {"isDefault": True}},
            }
        }
    }


def test_lidl_search_item():
    p = lidl.parse_search_item(lidl_item(price=2.49, old=2.99, plus=2.29))
    assert (p.id, p.price, p.regular_price, p.loyalty_price, p.unit_price, p.quantity) == (
        "11030371",
        2.49,
        2.99,
        2.29,
        11.96,
        0.25,
    )
    assert p.url == "https://www.lidl.at/p/deluxe-butter/p11030371"


async def test_lidl_search_sends_the_mindshift_header(router, ctx):
    router.on("www.lidl.at/q/api/search", {"items": [lidl_item()], "numFound": 1})
    got = await lidl.LidlCatalog().search(ctx, "butter", 10)
    assert got[0].name == "Deluxe Butter"
    req = router.sent("www.lidl.at/q/api/search")[0]
    assert "mindshift" in req.headers["accept"] and req.url.params["locale"] == "de_AT"


def test_pick_store():
    stores = [
        {"storeKey": "AT1", "postalCode": "1010"},
        {"storeKey": "AT2", "postalCode": "9020"},
        {"storeKey": "AT3", "postalCode": "9500"},
    ]
    assert lidl.pick_store(stores, "9020")["storeKey"] == "AT2"
    assert lidl.pick_store(stores, "9100")["storeKey"] == "AT2"  # same area
    assert lidl.pick_store(stores, "9020", wanted="AT3")["storeKey"] == "AT3"


async def test_lidl_plus_offers(router, ctx):
    router.on("stores.lidlplus.com/api/v4/AT", [{"storeKey": "AT123", "postalCode": "9020", "locality": "Klagenfurt"}])
    router.on(
        "offers.lidlplus.com/app/api/v4/AT/AT123/offers",
        {
            "offers": [
                {
                    "id": "o1",
                    "title": "Bergkäse",
                    "brand": "Milbona",
                    "offerType": "LidlPlus",
                    "startValidityDate": "2026-12-14",
                    "endValidityDate": "2026-12-20",
                    "packaging": "200 g",
                    "pricePerUnit": "1 kg = 14.95",
                    "priceBox": {
                        "largePartNumeric": 2.99,
                        "smallPartNumeric": 3.99,
                        "discountMessage": "Mit Lidl Plus",
                    },
                }
            ]
        },
    )
    got = await collect_all(lidl.LidlPlusOffers().fetch(ctx))
    assert (got[0].price, got[0].regular_price, got[0].requires_loyalty, got[0].unit_price) == (2.99, 3.99, True, 14.95)
    assert router.sent("offers.lidlplus.com")[0].headers["x-client-platform"] == "android"


def test_lidl_leaflet_overview_is_walked():
    data = {
        "categories": [
            {
                "name": "Filial",
                "subcategories": [
                    {
                        "flyers": [
                            {
                                "flyerIdentifier": "aktionsprospekt-51",
                                "title": "Aktionsprospekt",
                                "startDate": "2026-12-15",
                                "endDate": "2026-12-20",
                                "pdfUrl": "https://x/a.pdf",
                                "flyerUrlAbsolute": "https://www.lidl.at/l/x",
                            }
                        ]
                    }
                ],
            }
        ]
    }
    got = lidl.parse_overview(data)
    assert [(l.id, str(l.valid_to), l.pdf_url) for l in got] == [
        ("aktionsprospekt-51", "2026-12-20", "https://x/a.pdf")
    ]


def test_dm_both_answer_shapes():
    new = dm.parse_product(
        {
            "dan": 1011240,
            "gtin": 8718951271234,
            "brandName": "elmex",
            "title": "Zahnpasta Kinder",
            "tileData": {
                "price": {"price": {"current": {"value": "3,45 €"}}, "tileInfos": ["50 ml (6,90 € je 100 ml)"]}
            },
        }
    )
    assert (new.id, new.price, new.unit_price, new.unit, new.quantity, new.url) == (
        "8718951271234",
        3.45,
        69.0,
        "l",
        0.05,
        "https://www.dm.at/p/d/1011240",
    )
    old = dm.parse_product(
        {
            "gtin": 4058172000000,
            "brandName": "dmBio",
            "title": "Hafer Drink",
            "price": {"value": 1.15},
            "netQuantityContent": 1,
            "contentUnit": "l",
        }
    )
    assert (old.price, old.unit_price, old.bio) == (1.15, 1.15, True)


async def test_dm_walks_categories(router, ctx, monkeypatch):
    monkeypatch.setattr(dm, "TOP_CATEGORIES", ["010000", "020000"])
    monkeypatch.setattr(dm, "PAGE", 1)
    answers = {("010000", "0"): [1], ("010000", "1"): [2], ("020000", "0"): [3]}
    router.on(
        "product-search.services.dmtech.com/at/search/crawl",
        lambda r: {
            "count": 2 if r.url.params["allCategories.id"] == "010000" else 1,
            "products": [
                {"gtin": g, "title": "x", "price": {"value": 1}}
                for g in answers.get((r.url.params["allCategories.id"], r.url.params["currentPage"]), [])
            ],
        },
    )
    got = await collect_all(dm.DmCatalog().fetch(ctx))
    assert [p.id for p in got] == ["1", "2", "3"]


async def test_mpreis_discovers_keys_and_browses(router, ctx):
    router.on("www.mpreis.at/shop", '<script src="/assets/app.js"></script>')
    router.on(
        "www.mpreis.at/assets/app.js",
        'x={appId:"ABCDEFGH12",apiKey:"0123456789abcdef0123456789abcdef"};i="prod_mpreis_9999"',
    )
    hit = {
        "code": "123",
        "name": ["Tiroler Milch"],
        "prices": [
            {"presentationPrice": {"effectiveAmount": 1.39, "measurementUnit": {"quantity": 1, "unitCode": "LTR"}}}
        ],
        "mixins": {"productCustomAttributes": {"packagingUnit": "1 l"}, "mpreisAttributes": {"properties": ["BIO"]}},
    }
    router.on(
        "abcdefgh12-dsn.algolia.net/1/indexes/prod_mpreis_9999/browse",
        lambda r: {"hits": [hit], "cursor": "c2"} if "cursor" not in r.url.params else {"hits": [hit]},
    )
    got = await collect_all(mpreis.MpreisCatalog().fetch(ctx))
    assert len(got) == 2 and (got[0].price, got[0].unit_price, got[0].unit, got[0].bio) == (1.39, 1.39, "l", True)
    assert router.sent("abcdefgh12-dsn.algolia.net")[0].headers["x-algolia-api-key"].startswith("0123")


async def test_gurkerl_sale_cards(router, ctx):
    router.on("www.gurkerl.at/api/v1/categories/sales/products", {"productIds": [11, 12]})
    router.on(
        "www.gurkerl.at/api/v1/products/card",
        [
            {
                "productId": 11,
                "name": "Bio Eier",
                "brand": "Gurkerl",
                "textualAmount": "10 Stk",
                "unit": "Stk",
                "prices": {
                    "salePrice": 3.49,
                    "originalPrice": 4.29,
                    "unitPrice": 0.35,
                    "saleValidTill": "2026-12-20T22:59:00Z",
                },
                "image": {"path": "/images/a.jpg"},
            },
            {"productId": 12, "name": "ohne Preis", "prices": {}},
        ],
    )
    got = await collect_all(gurkerl.GurkerlOffers().fetch(ctx))
    assert [(o.id, o.price, o.regular_price, str(o.valid_to)) for o in got] == [("11", 3.49, 4.29, "2026-12-20")]
    assert got[0].image == "https://cdn.gurkerl.at/images/a.jpg"
    assert router.params("www.gurkerl.at/api/v1/products/card")[0]["categoryType"] == "sales"


async def test_sweep_stops_when_the_api_is_down(router, ctx):
    import pytest

    from feschtgsport.http import SourceError

    router.on("www.lidl.at/q/api/search", 403)
    with pytest.raises(SourceError):
        await collect_all(lidl.LidlCatalog().fetch(ctx))
    assert len(router.sent("www.lidl.at")) == lidl.MAX_FAILURES
