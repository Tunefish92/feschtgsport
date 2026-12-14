from feschtgsport.sources import billa, penny, rewe
from tests.conftest import collect_all


def product(
    sku="00-746506",
    name="Clever Haltbar-Vollmilch 3.5%",
    cents=94,
    unit_cents=94,
    promo=False,
    standard=None,
    crossed=None,
    loyalty=None,
    text=None,
    start=None,
    end=None,
    amount="1",
    label="liter",
):
    price = {
        "baseUnitShort": "Liter",
        "basePriceFactor": "1",
        "regular": {"value": cents, "perStandardizedQuantity": unit_cents},
    }
    if standard:
        price["standard"] = {"value": standard, "perStandardizedQuantity": standard}
    if crossed:
        price["crossed"] = crossed
    if loyalty:
        price["loyalty"] = {"value": loyalty}
    if text:
        price["regular"]["promotionText"] = text
    if start:
        price["validityStart"], price["validityEnd"] = start, end
    return {
        "sku": sku,
        "name": name,
        "brand": {"name": "CLEVER"},
        "amount": amount,
        "volumeLabelShort": label,
        "inPromotion": promo,
        "slug": f"x-{sku}",
        "badges": ["pp-bio"] if "Bio" in name else [],
        "parentCategories": [[{"name": "Kühlwaren", "slug": "k"}, {"name": "Milch", "slug": "m"}]],
        "price": price,
    }


def test_parse_regular_and_promotion():
    p = rewe.parse_product(product(), "billa", "https://shop.billa.at")
    assert (p.price, p.unit_price, p.unit, p.quantity, p.on_promotion) == (0.94, 0.94, "l", 1.0, False)
    assert p.category == "Kühlwaren / Milch" and p.url == "https://shop.billa.at/produkte/x-00-746506"

    p = rewe.parse_product(
        product(
            cents=199, standard=289, crossed=289, promo=True, text="ab 4 Flaschen", start="2026-12-10", end="2026-12-16"
        ),
        "billa",
        "https://shop.billa.at",
    )
    assert (p.price, p.regular_price, p.promotion_text) == (1.99, 2.89, "ab 4 Flaschen")
    assert str(p.promotion_from) == "2026-12-10" and p.on_promotion

    p = rewe.parse_product(product(cents=299, loyalty=249), "billa", "https://shop.billa.at")
    offer = rewe.product_to_offer(p, "billa-aktionen")
    assert (offer.price, offer.regular_price, offer.requires_loyalty) == (2.49, 2.99, True)
    assert "jö" in offer.conditions


def test_sold_out_items_are_skipped():
    raw = product()
    raw["price"]["regular"]["value"] = None
    assert rewe.parse_product(raw, "billa", "https://shop.billa.at") is None


async def test_catalog_walks_categories_and_dedupes(router, ctx):
    router.on(
        "shop.billa.at/kategorie",
        '<a href="/kategorie/kuehlwaren-15416">K</a><a href="/kategorie/getraenke-13784">G</a>',
    )
    router.on(
        "shop.billa.at/api/product-discovery/categories/kuehlwaren-15416/child-properties",
        [{"slug": "milch-15446", "name": "Milch"}, {"slug": "kaese-15447", "name": "Käse"}],
    )
    router.on("shop.billa.at/api/product-discovery/categories/getraenke-13784/child-properties", [])
    router.on(
        "shop.billa.at/api/product-discovery/categories/milch-15446/products",
        {"total": 2, "results": [product("00-1"), product("00-2")]},
    )
    router.on(
        "shop.billa.at/api/product-discovery/categories/kaese-15447/products",
        {"total": 1, "results": [product("00-2")]},
    )  # listed in two categories
    router.on(
        "shop.billa.at/api/product-discovery/categories/getraenke-13784/products",
        {"total": 1, "results": [product("00-3")]},
    )
    got = await collect_all(billa.BillaCatalog().fetch(ctx))
    assert [p.id for p in got] == ["00-1", "00-2", "00-3"]
    assert all(q["pageSize"] == "500" for q in router.params("shop.billa.at/api/product-discovery/categories/milch"))


async def test_full_category_goes_one_level_deeper(router, ctx):
    router.on("www.penny.at/kategorie", '<a href="/kategorie/getraenke-1">x</a>')
    router.on(
        "www.penny.at/api/product-discovery/categories/getraenke-1/child-properties",
        lambda r: (
            []
            if router.sent("www.penny.at/api/product-discovery/categories/getraenke-1/products") == []
            else [{"slug": "bier-2"}]
        ),
    )
    router.on(
        "www.penny.at/api/product-discovery/categories/getraenke-1/products",
        {"total": 1500, "results": [product("1")] * 3},
    )
    router.on(
        "www.penny.at/api/product-discovery/categories/bier-2/products", {"total": 1, "results": [product("78-1")]}
    )
    got = await collect_all(penny.PennyCatalog().fetch(ctx))
    assert [p.chain for p in got] == ["penny"] and got[0].id == "78-1"


async def test_offers_ask_for_promotions_only(router, ctx):
    router.on("shop.billa.at/kategorie", 500)
    router.on("shop.billa.at/api/product-discovery/categories/", {"total": 0, "results": []})
    router.on(
        "shop.billa.at/api/product-discovery/categories/obst-und-gemuese-13751/products",
        {"total": 2, "results": [product("00-9", cents=99, crossed=149, promo=True), product("00-8")]},
    )
    got = await collect_all(billa.BillaOffers().fetch(ctx))
    assert [o.id for o in got] == ["00-9"] and got[0].regular_price == 1.49
    assert (
        router.params("shop.billa.at/api/product-discovery/categories/obst-und-gemuese-13751/products")[0][
            "inPromotion"
        ]
        == "true"
    )


async def test_live_search(router, ctx):
    router.on("shop.billa.at/api/product-discovery/products", {"count": 1, "results": [product()]})
    got = await billa.BillaCatalog().search(ctx, "milch", 5)
    assert got[0].name.startswith("Clever") and router.params("shop.billa.at/api")[0]["term"] == "milch"
