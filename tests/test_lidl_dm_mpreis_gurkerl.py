import pytest

from feschtgsport.http import SourceError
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


def mpreis_hit(code="710877", market_price=None, **extra):
    site_price = market_price or {
        "base": 14.6,
        "effective": 2.19,
        "original": 2.99,
        "promotionType": "In der Menge billiger",
        "wholesale": {"minQuantity": 2},
    }
    return {
        "document": {
            "code": code,
            "name": "Studentenfutter Delicate",
            "categories": ["Nüsse", "Snacks", "ProductRoot"],
            "image": "https://img/710877.jpg",
            "mixins": {
                "markantAttributes": {"data": {"gtin": "04260344221493", "description": {"brandName": "Ültje"}}},
                "mpreisAttributes": {"properties": ["BIO"]},
                "productCustomAttributes": {"packagingUnit": "150g"},
            },
            "prices": {"base": {"unit": {"code": "kg", "quantity": 1}}},
            "product_store_data": [{"sitePrice": site_price}],
            **extra,
        }
    }


async def test_mpreis_reads_prices_of_the_shops_market(router, ctx):
    without_price = mpreis_hit("2", product_store_data=[])
    router.on(
        "data-hub.mpreis.at/typesense-proxy",
        lambda r: {
            "found": 3,
            "hits": [mpreis_hit(), without_price] if r.url.params["page"] == "1" else [mpreis_hit("3")],
        },
    )
    product, offer, *_ = got = await collect_all(mpreis.MpreisCatalog().fetch(ctx))
    assert len(got) == 4 and len(router.calls) == 2
    assert (product.price, product.regular_price, product.unit_price, product.unit) == (2.19, 2.99, 14.6, "kg")
    assert (product.quantity, product.brand, product.bio, product.category) == (0.15, "Ültje", True, "Snacks / Nüsse")
    assert (offer.source, offer.conditions) == ("mpreis", "In der Menge billiger, ab 2 Stück")
    assert "8450" in router.params("data-hub.mpreis.at")[0]["filter_by"]


async def test_mpreis_regular_price_is_no_offer(router, ctx):
    plain = {"base": 0.04, "effective": 1.69, "original": 1.69, "promotionType": ""}
    router.on("data-hub.mpreis.at", {"found": 1, "hits": [mpreis_hit(market_price=plain)]})
    (product,) = await collect_all(mpreis.MpreisCatalog().fetch(ctx))
    assert product.on_promotion is False and product.regular_price is None


def test_dm_image_and_size_without_a_base_price():
    p = dm.parse_product(
        {
            "dan": 1,
            "gtin": 2,
            "title": "Profifeile sortiert, 2 St",
            "tileData": {
                "price": {"price": {"current": {"value": "2,25 €"}}},
                "images": [{"tileSrc": "https://products.dm-static.com/a"}],
            },
        }
    )
    assert (p.size_text, p.quantity, p.unit_price, p.unit) == ("2 St", 2.0, 1.12, "stk")
    assert p.image == "https://products.dm-static.com/a"


async def test_dm_goes_on_with_the_next_category_after_an_error(router, ctx):
    article = {"dan": 1, "gtin": 2, "title": "Seife, 1 St", "price": {"value": 1.0}}

    def answer(request):
        return 429 if request.url.params["allCategories.id"] == "010000" else {"count": 1, "products": [article]}

    router.on("product-search.services.dmtech.com", answer)
    got = []
    with pytest.raises(SourceError, match="429"):  # the run still shows that something is missing
        async for product in dm.DmCatalog().fetch(ctx):
            got.append(product.id)
    assert got == ["2"]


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
    router.on("www.lidl.at/q/api/search", 403)
    with pytest.raises(SourceError):
        await collect_all(lidl.LidlCatalog().fetch(ctx))
    assert len(router.sent("www.lidl.at")) == lidl.MAX_FAILURES
