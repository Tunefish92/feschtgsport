import re
from datetime import date

from feschtgsport.models import Leaflet, Offer
from feschtgsport.sources import billa, hofer, pages, publitas
from tests.conftest import collect_all


def hofer_item(sku="000000000000778937", name="Bergbauern Haltbar-Milch", cents=142, comparison="€ 1,42/1 l", was=None):
    return {
        "sku": sku,
        "name": name,
        "brandName": "SALZBURG MILCH",
        "sellingSize": "1 l per Packung",
        "urlSlugText": "bergbauern-haltbar-milch",
        "onSaleDate": "2026-11-13",
        "assets": [{"url": "https://img/{width}/{slug}.jpg"}],
        "price": {"amount": cents, "comparisonDisplay": comparison, "wasPriceDisplay": was},
    }


def test_hofer_parse():
    p = hofer.parse_product(hofer_item(cents=119, was="€ 1,42", comparison="€ 1,19/1 l"))
    assert (p.id, p.price, p.regular_price, p.unit_price, p.unit, p.quantity) == ("778937", 1.19, 1.42, 1.19, "l", 1.0)
    assert p.url == "https://www.hofer.at/produkt/bergbauern-haltbar-milch-000000000000778937"
    assert p.image == "https://img/600/bergbauern-haltbar-milch.jpg"


async def test_hofer_catalog_pages_by_offset(router, ctx):
    router.on(
        "asl.api.hofer.at/commerce/v3/product-search",
        lambda r: {
            "meta": {"pagination": {"totalCount": 61}},
            "data": [
                hofer_item(str(i + int(r.url.params["offset"])))
                for i in range(60 if r.url.params["offset"] == "0" else 1)
            ],
        },
    )
    got = await collect_all(hofer.HoferCatalog().fetch(ctx))
    assert len(got) == 61
    assert [q["offset"] for q in router.params("asl.api.hofer.at")] == ["0", "60"]
    assert all(q["limit"] == "60" and q["serviceType"] == "walk-in" for q in router.params("asl.api.hofer.at"))


async def test_hofer_offers_per_promotion_week(router, ctx):
    router.on(
        "asl.api.hofer.at/commerce/v2/promotion-tree",
        {
            "data": {
                "promotions": [
                    {"key": "2026-12-14", "onSaleDateFrom": "2026-12-14", "themes": [{"title": "Weihnachtsbäckerei"}]},
                    {"key": "2026-12-17", "onSaleDateFrom": "2026-12-17", "themes": []},
                ]
            }
        },
    )
    router.on(
        "asl.api.hofer.at/commerce/v3/product-search",
        lambda r: {"meta": {"pagination": {"totalCount": 1}}, "data": [hofer_item(r.url.params["promotionKey"][-2:])]},
    )
    got = await collect_all(hofer.HoferOffers().fetch(ctx))
    assert [(o.id, str(o.valid_from)) for o in got] == [
        ("2026-12-14:14", "2026-12-14"),
        ("2026-12-17:17", "2026-12-17"),
    ]
    assert got[0].conditions == "Weihnachtsbäckerei"


def test_publitas_spreads():
    assert publitas.spreads(5) == ["1", "2-3", "4-5"]
    assert publitas.spreads(6) == ["1", "2-3", "4-5", "6"]
    assert publitas.spreads(1) == ["1"]


def hotspots(*items):
    return [
        {
            "type": "product",
            "products": [
                {
                    "title": t,
                    "brand": "Ja! Natürlich",
                    "price": "2.99",
                    "discountedPrice": d,
                    "webshopIdentifier": i,
                    "description": "500 g (1 kg = 3,98)",
                    "photoUrls": [{"full": "/img/a.jpg"}],
                }
                for t, d, i in items
            ],
        },
        {"type": "link", "url": "https://x"},
    ]


async def test_hofer_leaflet_reads_publitas_hotspots(router, ctx):
    year, week, _ = date.today().isocalendar()
    yy = year % 100
    router.on(
        "publish.prod.emea.cms.aldi.cx",
        {
            "blocks": [
                {"href": f"https:\\/\\/katalog.hofer.at\\/flipbook_kw{week}_{yy}_0"},
                {"href": "https://katalog.hofer.at/flipbook_kw1_20_0"},
            ]
        },
    )  # an old one
    router.on(f"katalog.hofer.at/flipbook_kw{week}_{yy}_0/data.json", {"numPages": 3, "title": "flipbook_kw51"})
    router.on(
        f"katalog.hofer.at/flipbook_kw{week}_{yy}_0/page/1/hotspots_data.json", hotspots(("Butter", "1.99", "A1"))
    )
    router.on(
        f"katalog.hofer.at/flipbook_kw{week}_{yy}_0/page/2-3/hotspots_data.json",
        hotspots(("Butter", "1.99", "A1"), ("Kekse", None, "")),
    )
    got = await collect_all(hofer.HoferLeaflets().fetch(ctx))
    leaflets = [r for r in got if isinstance(r, Leaflet)]
    offers = [r for r in got if isinstance(r, Offer)]
    assert len(leaflets) == 1 and leaflets[0].valid_from == date.fromisocalendar(year, week, 1)
    assert leaflets[0].title == f"HOFER Flugblatt KW {week}"
    assert [o.title for o in offers] == ["Butter", "Kekse"]
    assert (offers[0].price, offers[0].regular_price, offers[0].unit_price) == (1.99, 2.99, 3.98)
    assert offers[1].price == 2.99 and offers[1].regular_price is None
    assert offers[0].image == "https://katalog.hofer.at/img/a.jpg"
    assert not router.sent("katalog.hofer.at/flipbook_kw1_20_0")


def test_billa_leaflet_weeks():
    # Wednesday 16.12.2026 still shows the leaflet that started Thursday 10.12.
    weeks = billa.leaflet_weeks(date(2026, 12, 16))
    assert weeks[0] == (2026, 50, date(2026, 12, 10)) and weeks[1][1] == 51
    assert billa.leaflet_weeks(date(2026, 12, 17))[0] == (2026, 51, date(2026, 12, 17))


def publitas_page(n):
    return (
        f'<html><head><meta name="image_src" content="https://view.publitas.com/90963/3595392/pages/'
        f'df347465-6c0c-45e1-a735-f9f2c92edb5{n}-at1600.jpg"></head></html>'
    )


async def test_billa_leaflets_use_the_province_and_collect_pages(router, ctx):
    def answer(r):
        if r.url.path.endswith("data.json"):
            return {
                "numPages": 2,
                "config": {"publicationTitle": "BILLA KTN", "downloadPdfUrl": "https://x/b.pdf"},
                "spreads": [{"hotspots": hotspots(("Milch", "0.99", "9"))}],
            }
        m = re.search(r"/page/(\d+)$", r.url.path)
        return publitas_page(m[1]) if m else 404

    router.on("view.publitas.com/billa-at/", answer)
    got = await collect_all(billa.BillaLeaflets().fetch(ctx))
    leaflets = [r for r in got if isinstance(r, Leaflet)]
    assert leaflets and all(l.url.endswith("_kaernten") for l in leaflets)
    assert leaflets[0].page_images == [
        "https://view.publitas.com/90963/3595392/pages/df347465-6c0c-45e1-a735-f9f2c92edb51-at1600.jpg",
        "https://view.publitas.com/90963/3595392/pages/df347465-6c0c-45e1-a735-f9f2c92edb52-at1600.jpg",
    ]
    assert leaflets[0].pdf_url == "https://x/b.pdf" and leaflets[0].chain == "billa"
    assert any(isinstance(r, Offer) and r.title == "Milch" for r in got)
    assert not router.sent("view.publitas.com/billa-plus")  # BILLA PLUS is its own source now


async def test_billa_plus_is_a_chain_of_its_own(router, ctx):
    router.on(
        "view.publitas.com/billa-plus/",
        lambda r: (
            {"numPages": 1}
            if r.url.path.endswith("data.json")
            else publitas_page(1)
            if r.url.path.endswith("/page/1")
            else 404
        ),
    )
    got = await collect_all(billa.BillaPlusLeaflets().fetch(ctx))
    assert got and all(l.chain == "billa-plus" and "billa_plus_fb_kw" in l.id for l in got)


async def test_leaflet_without_products_is_not_asked_for_every_page(router, ctx):
    router.on("view.publitas.com/x/1/data.json", {"numPages": 49})
    router.on("view.publitas.com/x/1/page", [{"type": "externalLink", "url": "https://x"}])
    records = publitas.read_publication(
        ctx,
        "https://view.publitas.com/x/1",
        source="s",
        chain="c",
        leaflet_id="1",
        title="T",
        valid_from=None,
        valid_to=None,
    )
    assert len(await collect_all(records)) == 1
    asked = [call for call in router.calls if call.url.path.endswith("hotspots_data.json")]
    assert len(asked) == publitas.EMPTY_SPREADS


def test_publitas_pages_from_data_json():
    data = {
        "numPages": 3,
        "spreads": [
            {
                "pages": [
                    {
                        "number": 1,
                        "images": {"at600": "/1/2/pages/aaa-at600.jpg", "at1600": "/1/2/pages/aaa-at1600.jpg"},
                    }
                ]
            },
            {
                "pages": [
                    {"number": 2, "images": {"at1600": "/1/2/pages/bbb-at1600.jpg"}},
                    {"number": 3, "images": {"at1600": "/1/2/pages/ccc-at1600.jpg"}},
                ]
            },
        ],
    }
    got = pages.publitas_data_images(data, "https://view.publitas.com/billa-at/x")
    assert got == [f"https://view.publitas.com/1/2/pages/{name}-at1600.jpg" for name in ("aaa", "bbb", "ccc")]
    twice = {"pages": [{"images": {"at1600": "/1/2/pages/aaa-at1600.jpg"}}] * 2}
    assert pages.publitas_data_images(twice, "https://view.publitas.com/x") == []


async def test_publitas_pages_never_repeat_the_cover(router, ctx):
    """Pages whose HTML names the cover first still get their own picture, and the title page never repeats."""
    cover = "https://view.publitas.com/90963/3595392/pages/00000000-0000-0000-0000-000000000001-at1600.jpg"

    def page(request):
        n = int(request.url.path.rsplit("/", 1)[1])
        own = f"https://view.publitas.com/90963/3595392/pages/00000000-0000-0000-0000-00000000000{n}-at1600.jpg"
        return f'<meta property="og:image" content="{cover}"><img src="{own}">' if n < 4 else f'<img src="{cover}">'

    router.on("view.publitas.com/x/1/page/", page)
    got = await pages.publitas_pages(ctx, "https://view.publitas.com/x/1", 5)
    assert [url[-20:-11] for url in got] == ["000000001", "000000002", "000000003"]
    assert len(set(got)) == len(got)
