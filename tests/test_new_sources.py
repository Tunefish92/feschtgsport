import json
from datetime import date, timedelta

import httpx
import pytest

from feschtgsport.http import SourceError
from feschtgsport.models import Leaflet
from feschtgsport.sources import bipa, brochures, lidl, mueller, pages
from feschtgsport.storage import Store
from tests.conftest import collect_all

TODAY = date.today()


# ---------------------------------------------------------------- LIDL leaflets
def overview(end=None):
    end = end or (TODAY + timedelta(days=3)).isoformat()
    flyer = {
        "id": "01a2171c",
        "name": "Ab Donnerstag 10.12.",
        "title": "Flugblatt",
        "startDate": "2026-12-06",
        "endDate": end,
        "offerStartDate": "2026-12-10",
        "offerEndDate": end,
        "pdfUrl": "https://assets.leaflets.schwarz/leaflets/pdfs/01a2171c/a.pdf",
        "flyerUrlAbsolute": "https://www.lidl.at/l/de/flugblatt/ab-donnerstag/ar/0",
        "flyerJson": "https://endpoints.leaflets.schwarz/v4/flyer?version=4&flyer_identifier=ab-do&client=lidl",
        "thumbnailUrl": "https://imgproxy.leaflets.schwarz/t/rs:fit:400:400:1/g:no/x.jpg",
    }
    travel = {**flyer, "id": "reise", "title": "Reisen"}
    return {
        "categories": [
            {
                "name": "Wochenaktionen Flugblatt",
                "subcategories": [{"name": "Aktuelle Flugblätter", "flyers": [flyer]}],
            },
            {"name": "Lidl Reisen", "subcategories": [{"name": "Aktuelle Reiseprospekte", "flyers": [travel]}]},
        ]
    }


async def test_lidl_leaflets_with_pages(router, ctx):
    router.on("endpoints.leaflets.schwarz/v4/overview", overview())
    router.on(
        "endpoints.leaflets.schwarz/v4/flyer",
        {
            "flyer": {
                "pages": [
                    {"number": 2, "image": "https://imgproxy.leaflets.schwarz/2.jpg"},
                    {"number": 1, "image": "https://imgproxy.leaflets.schwarz/1.jpg", "zoom": "https://z/1.jpg"},
                ]
            }
        },
    )
    got = await collect_all(lidl.LidlLeaflets().fetch(ctx))
    assert [l.id for l in got] == ["01a2171c"]  # travel brochures left out
    l = got[0]
    assert l.title == "LIDL Flugblatt Ab Donnerstag 10.12." and str(l.valid_from) == "2026-12-10"
    assert l.page_images == ["https://imgproxy.leaflets.schwarz/1.jpg", "https://imgproxy.leaflets.schwarz/2.jpg"]
    assert l.cover.startswith("https://imgproxy") and l.pages == 2


async def test_old_lidl_leaflets_are_skipped(router, ctx):
    router.on("endpoints.leaflets.schwarz/v4/overview", overview(end="2026-01-01"))
    assert await collect_all(lidl.LidlLeaflets().fetch(ctx)) == []


# ---------------------------------------------------------------- T&G / MPREIS
def test_brochure_dates_and_region():
    assert brochures.weeks_from_file("T-G_KW49_50_2026_K-rnten_HR.pdf_1.jpg") == (49, 50)
    assert brochures.weeks_from_file("FB_KW50_2026_Tirol.pdf_1.jpg") == (50, 50)  # 2026 is the year, not week 20
    assert brochures.validity(2026, 50, 50) == (date(2026, 12, 10), date(2026, 12, 16))
    assert brochures.validity(2026, 49, 50) == (date(2026, 12, 3), date(2026, 12, 16))
    assert brochures.validity(2026, 53, 1)[1] == date(2027, 1, 13)
    assert brochures.brochure_region("9020") == "kaernten"
    assert brochures.brochure_region("9900") == "osttirol"
    assert brochures.brochure_region("6020") == "tirol"


async def test_tundg_leaflet_counts_its_page_images(router, ctx):
    year, week, _ = TODAY.isocalendar()
    folder = f"brochures.mpreis.at/flugblatt/tundg/kaernten/{year}/kw{week}/"
    name = f"T-G_KW{week}_{week + 1}_{year}_K-rnten_HR.pdf"
    router.on(folder + "index.html", f'<meta property="og:image" content="docs/{name}_1.jpg">')
    router.on(folder + f"docs/{name}_2.jpg", "img")
    router.on(folder + f"docs/{name}_3.jpg", "img")
    router.on("brochures.mpreis.at", 404)
    router.routes.sort(key=lambda r: -len(r[0]))  # most specific first
    got = await collect_all(brochures.TundgLeaflets().fetch(ctx))
    assert len(got) == 1 and got[0].chain == "tundg" and got[0].pages == 3
    assert got[0].page_images[0] == f"https://{folder}docs/{name}_1.jpg"
    assert got[0].page_images[-1].endswith("_3.jpg") and got[0].pdf_url.endswith(".pdf")
    assert got[0].valid_from == date.fromisocalendar(year, week, 4)


# ---------------------------------------------------------------- Müller
PROSPEKTE = """<div><h3>Drogerie</h3><p>Gültig 14.12.–19.12.2026</p>
<a href="https://dam.prod.ecom.mueller.de/82ffdaf8/0b5c424e93284630c18198ebbf4ab98d-d12_drogerie_kw51_2026_at.pdf">ansehen</a>
</div><div><p>30.11.–31.12.2026</p>
<a href="https://dam.prod.ecom.mueller.de/850e0d1f/8e837d8415ba1bba1fa3f1a86f2b51ce-industrieflyer_loreal_kw49_2026_at_k.pdf">x</a></div>"""


def test_mueller_prospekte():
    got = mueller.parse_prospekte(PROSPEKTE)
    assert [(l.title, str(l.valid_from), str(l.valid_to)) for l in got] == [
        ("Müller Drogerie KW51 2026", "2026-12-14", "2026-12-19"),
        ("Müller Industrieflyer Loreal KW49 2026", "2026-11-30", "2026-12-31"),
    ]
    assert got[0].pdf_url == got[0].url and got[0].chain == "mueller"


def test_mueller_products_from_every_embedding():
    product = {
        "productId": "2123456",
        "name": "Balea Duschgel",
        "brand": {"name": "Balea"},
        "price": {"value": "0,95 €"},
        "oldPrice": "1,15",
        "quantityOfContent": "300 ml",
        "ean": "4066447000000",
        "productUrl": "/p/balea-duschgel/",
    }
    flight = json.dumps(json.dumps({"products": [product]})[1:-1])[1:-1]  # escaped as in the RSC payload
    html = (
        f'<script>self.__next_f.push([1,"{flight}"])</script>'
        '<script type="application/ld+json">{"@type":"Product","name":"Nivea Creme","sku":"999",'
        '"brand":{"name":"Nivea"},"offers":{"price":"2.49"}}</script>'
    )
    got = {p.id: p for p in mueller.products_in(html)}
    p = got["2123456"]
    assert (p.price, p.regular_price, p.on_promotion, p.quantity, p.brand) == (0.95, 1.15, True, 0.3, "Balea")
    assert p.url == "https://www.mueller.at/p/balea-duschgel/"
    assert got["999"].price == 2.49


async def test_mueller_catalog_sweeps_the_search(router, ctx, monkeypatch):
    monkeypatch.setattr(mueller, "SWEEP", ["duschgel"])
    page = (
        '<script id="__NEXT_DATA__" type="application/json">'
        + json.dumps({"props": {"products": [{"productId": "1", "name": "A", "price": 1.99, "oldPrice": 2.49}]}})
        + "</script>"
    )
    router.on("www.mueller.at/search/", lambda r: page if "page" not in r.url.params else "<html></html>")
    got = await collect_all(mueller.MuellerCatalog().fetch(ctx))
    assert [type(r).__name__ for r in got] == ["Product", "Offer"]
    sent = router.sent("www.mueller.at")
    assert len(sent) == 2 and sent[0].url.params["q"] == "duschgel" and sent[1].url.params["page"] == "2"
    assert "Feschtgsport/" in sent[0].headers["user-agent"]  # says what it is instead of posing as a browser


TILES = """<ul>
<li><a href="/p/syoss-shampoo-intense-keratin-IPN3077500/"><img src="https://cdn.mueller.de/a.jpg"
 alt="SYOSS Shampoo Intense Keratin"></a><a href="/p/syoss-shampoo-intense-keratin-IPN3077500/">SYOSS Shampoo
 Intense Keratin</a><span>2,99 €</span><s>5,99 €</s><small>2,99 € / 440 MILLILITER</small></li>
<li><a href="https://www.mueller.at/p/pantene-pro-v-haarshampoo-repair-care-IPN2616883/">Pantene</a>
 <span>ab 3,75 €</span></li>
<li><a href="/p/no-price-IPN1/">x</a></li>
</ul>"""


def test_mueller_tiles():
    got = {p.id: p for p in mueller.products_in(TILES)}
    syoss = got["IPN3077500"]
    assert (syoss.name, syoss.price, syoss.regular_price, syoss.on_promotion) == (
        "SYOSS Shampoo Intense Keratin",
        2.99,
        5.99,
        True,
    )
    assert (syoss.unit_price, syoss.unit, syoss.quantity) == (6.8, "l", 0.44)
    assert syoss.url == "https://www.mueller.at/p/syoss-shampoo-intense-keratin-IPN3077500/"
    assert syoss.image == "https://cdn.mueller.de/a.jpg"
    assert got["IPN2616883"].price == 3.75 and got["IPN2616883"].regular_price is None
    assert "IPN1" not in got


async def test_mueller_reports_a_challenge(router, ctx):
    router.on("www.mueller.at/prospekte/", "<html><title>Client Challenge</title></html>")
    with pytest.raises(SourceError, match="challenge"):
        await collect_all(mueller.MuellerLeaflets().fetch(ctx))
    assert len(router.sent("www.mueller.at")) == 1  # asked once, nothing tried around it


# ---------------------------------------------------------------- BIPA
SHOP_PAGE = (
    '<script id="mobify-data" type="application/json">'
    + json.dumps(
        {
            "__CONFIG__": {
                "app": {
                    "commerceAPI": {
                        "proxyPath": "/mobify/proxy/api",
                        "parameters": {
                            "clientId": "c1",
                            "organizationId": "f_ecom_bipa_prd",
                            "shortCode": "abc",
                            "siteId": "AT",
                        },
                    }
                }
            }
        }
    )
    + "</script>"
)


def test_bipa_config_and_hits():
    assert bipa.find_config(SHOP_PAGE)["organizationId"] == "f_ecom_bipa_prd"
    hit = {
        "productId": "1001",
        "productName": "BI GOOD Shampoo 250 ml",
        "price": 2.99,
        "productPromotions": [{"promotionalPrice": 1.99, "calloutMsg": "-33 %"}],
        "image": {"link": "https://img/1.jpg"},
    }
    p = bipa.parse_hit(hit)
    assert (p.price, p.regular_price, p.promotion_text, p.quantity, p.unit_price) == (1.99, 2.99, "-33 %", 0.25, 7.96)
    assert p.url == "https://www.bipa.at/p/bi-good-shampoo-250-ml/1001"


async def test_bipa_guest_login_and_category_walk(router, ctx):
    router.on("www.bipa.at/", SHOP_PAGE)
    router.on(
        "www.bipa.at/mobify/proxy/api/shopper/auth/v1/organizations/f_ecom_bipa_prd/oauth2/authorize",
        lambda r: httpx.Response(303, headers={"location": "https://www.bipa.at/callback?code=CODE&usid=U1"}),
    )
    router.on(
        "www.bipa.at/mobify/proxy/api/shopper/auth/v1/organizations/f_ecom_bipa_prd/oauth2/token",
        {"access_token": "TOKEN"},
    )

    def search(r):
        refine = r.url.params.get("refine")
        if refine == "cgid=root":
            return {
                "total": 2,
                "hits": [],
                "refinements": [
                    {
                        "attributeId": "cgid",
                        "values": [{"value": "pflege", "hitCount": 1}, {"value": "haar", "hitCount": 1}],
                    }
                ],
            }
        pid = "1" if refine == "cgid=pflege" else "2"
        promo = [{"promotionalPrice": 0.99}] if pid == "2" else []
        return {
            "total": 1,
            "hits": [{"productId": pid, "productName": f"Artikel {pid}", "price": 1.49, "productPromotions": promo}],
        }

    router.on("www.bipa.at/mobify/proxy/api/search/shopper-search", search)
    got = await collect_all(bipa.BipaCatalog().fetch(ctx))
    assert [(type(r).__name__, r.id) for r in got] == [("Product", "1"), ("Product", "2"), ("Offer", "2")]
    token_call = router.sent("www.bipa.at/mobify/proxy/api/shopper/auth")[-1]
    assert b"code_verifier=" in token_call.content and b"code=CODE" in token_call.content
    assert router.sent("www.bipa.at/mobify/proxy/api/search")[0].headers["authorization"] == "Bearer TOKEN"


# ---------------------------------------------------------------- generic pages + storage
async def test_generic_resolver_finds_a_pdf(router, ctx):
    router.on("www.spar.at/flugblatt/x", '<a href="https://www.spar.at/content/dam/flugblatt-kw51.pdf">PDF</a>')
    images, pdf = await pages.resolve(ctx, "https://www.spar.at/flugblatt/x")
    assert images == [] and pdf == "https://www.spar.at/content/dam/flugblatt-kw51.pdf"


def test_leaflet_pages_are_stored():
    s = Store(":memory:")
    s.save_leaflets(
        [
            Leaflet(
                source="lidl-flugblatt",
                chain="lidl",
                id="a",
                title="Flugblatt",
                valid_to=TODAY,
                page_images=["https://p/1.jpg", "https://p/2.jpg"],
            )
        ]
    )
    row = s.leaflet("lidl-flugblatt", "a")
    assert (
        json.loads(row["page_images"]) == ["https://p/1.jpg", "https://p/2.jpg"] and row["cover"] == "https://p/1.jpg"
    )
    s.save_leaflets([Leaflet(source="lidl-flugblatt", chain="lidl", id="a", title="Flugblatt", valid_to=TODAY)])
    assert json.loads(s.leaflet("lidl-flugblatt", "a")["page_images"])  # a later run without pages keeps them


def test_bipa_size_base_price_and_price_before():
    p = bipa.parse_hit(
        {
            "productId": "B3-1",
            "productName": "Body Lotion",
            "price": 5.48,
            "c_brand": "BI CARE",
            "c_inhalt": "250 ml",
            "c_basePrice": "100 ml 2,19",
            "c_insteadPrice": 6.99,
            "c_category": "koerper-pflege-lotion",
            "c_effectivePriceBadges": ["Abverkauf"],
        }
    )
    assert (p.size_text, p.quantity, p.unit_price, p.unit) == ("250 ml", 0.25, 21.9, "l")
    assert (p.regular_price, p.on_promotion, p.promotion_text) == (6.99, True, "Abverkauf")
    assert p.category == "koerper / pflege / lotion"
