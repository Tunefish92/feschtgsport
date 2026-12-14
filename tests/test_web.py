from datetime import date, timedelta

from fastapi.testclient import TestClient

from feschtgsport.models import Leaflet, Offer
from feschtgsport.storage import Store
from feschtgsport.web.app import create_app, display_title

TODAY = date.today()


def make_db(tmp_path):
    path = str(tmp_path / "web.db")
    s = Store(path)
    s.save_leaflets(
        [
            Leaflet(
                source="billa-plus-flugblatt",
                chain="billa-plus",
                id="kw51",
                title="BILLA PLUS Flugblatt KW 51",
                valid_from=TODAY - timedelta(days=1),
                valid_to=TODAY + timedelta(days=5),
                region="kaernten",
                page_images=["https://p/1.jpg", "https://p/2.jpg"],
            ),
            Leaflet(
                source="lidl-flugblatt",
                chain="lidl",
                id="next",
                title="LIDL Flugblatt Ab Donnerstag",
                valid_from=TODAY + timedelta(days=3),
                valid_to=TODAY + timedelta(days=9),
                page_images=["https://l/1.jpg"],
            ),
            Leaflet(
                source="mueller-flugblatt",
                chain="mueller",
                id="d.pdf",
                title="Müller Drogerie KW51",
                valid_to=TODAY + timedelta(days=5),
                pdf_url="https://dam.example/d.pdf",
            ),
            Leaflet(
                source="spar-flugblatt", chain="spar", id="old", title="SPAR: alt", valid_to=TODAY - timedelta(days=1)
            ),
        ]
    )
    s.save_offers(
        [
            Offer(
                source="billa-plus-flugblatt",
                chain="billa-plus",
                id="kw51:1",
                title="Teebutter",
                price=2.49,
                leaflet_id="kw51",
                valid_to=TODAY + timedelta(days=5),
            )
        ]
    )
    s.close()
    return path


def test_leaflets_api(tmp_path):
    with TestClient(create_app(make_db(tmp_path))) as client:
        data = client.get("/api/leaflets").json()
        by_chain = {l["chain"]: l for l in data["leaflets"]}
        assert set(by_chain) == {"billa-plus", "lidl", "mueller"}  # yesterday's SPAR leaflet is gone
        plus = by_chain["billa-plus"]
        assert (plus["chainName"], plus["title"], plus["region"], plus["offers"]) == (
            "BILLA PLUS",
            "Flugblatt KW 51",
            "Kärnten",
            1,
        )
        assert plus["pageImages"] == ["https://p/1.jpg", "https://p/2.jpg"] and plus["cover"] == "https://p/1.jpg"
        assert by_chain["lidl"]["upcoming"] is True and data["leaflets"][-1]["chain"] == "lidl"
        assert by_chain["mueller"]["cover"] == "/api/cover/mueller-flugblatt/d.pdf" and by_chain["mueller"]["pdf"]
        offers = client.get("/api/leaflets/billa-plus-flugblatt/kw51/offers").json()["offers"]
        assert [o["title"] for o in offers] == ["Teebutter"]


def test_only_stored_urls_are_relayed(tmp_path):
    with TestClient(create_app(make_db(tmp_path))) as client:
        assert client.get("/api/page/billa-plus-flugblatt/kw51/5").status_code == 404
        assert client.get("/api/pdf/billa-plus-flugblatt/kw51").status_code == 404
        assert client.get("/api/pdf/nope/nope").status_code == 404


def test_page_and_static_files(tmp_path):
    with TestClient(create_app(make_db(tmp_path))) as client:
        page = client.get("/")
        assert page.status_code == 200 and "Flugblätter" in page.text
        for asset in (
            "/static/app.js",
            "/static/app.css",
            "/static/vendor/page-flip.browser.js",
            "/static/vendor/pdf.min.mjs",
            "/static/fonts/figtree-latin-400-normal.woff2",
            "/favicon.ico",
        ):
            assert client.get(asset).status_code == 200, asset
        assert "javascript" in client.get("/static/vendor/pdf.min.mjs").headers["content-type"]
        offers = client.get("/api/offers", params={"q": "butter"}).json()["offers"]
        assert offers[0]["chainName"] == "BILLA PLUS"


def test_display_titles():
    assert display_title("SPAR: Flugblatt KW 51", "spar") == "Flugblatt KW 51"
    assert display_title("T&G Flugblatt KW 49–50", "tundg") == "Flugblatt KW 49–50"
    assert display_title("Deluxe Magazin", "lidl") == "Deluxe Magazin"
