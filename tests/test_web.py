"""The API and the page, against a small database and without any chain."""

import io
import time
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from feschtgsport.http import Http
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.storage import Store
from feschtgsport.web.app import create_app
from feschtgsport.web.names import display_title

TODAY = date.today()
PASSWORD = "geheim-und-lang"
OWN_PAGE = {"x-feschtgsport": "1"}


def picture() -> bytes:
    """A JPEG as a chain would send it."""
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 1600), "red").save(buffer, "JPEG")
    return buffer.getvalue()


class Chains:
    """Answers instead of the chains' picture servers and counts the requests."""

    def __init__(self):
        self.requests: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(str(request.url))
        if "evil" in str(request.url):
            return httpx.Response(200, headers={"content-type": "text/html"}, text="<script>alert(1)</script>")
        if "gone" in str(request.url):
            return httpx.Response(404)
        if "part.pdf" in str(request.url):
            part = request.headers.get("range")
            headers = {"content-type": "application/pdf", "accept-ranges": "bytes"}
            if part:
                return httpx.Response(206, headers={**headers, "content-range": "bytes 0-3/9"}, content=b"%PDF")
            return httpx.Response(200, headers=headers, content=b"%PDF-1.7\n")
        return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=picture())


def make_db(tmp_path) -> str:
    """A database with four leaflets (one over), an offer and three articles."""
    path = str(tmp_path / "web.db")
    week = TODAY + timedelta(days=5)
    with Store(path) as s:
        s.save_leaflets(
            [
                Leaflet(
                    source="billa-plus-flugblatt",
                    chain="billa-plus",
                    id="kw51",
                    title="BILLA PLUS Flugblatt KW 51",
                    valid_from=TODAY - timedelta(days=1),
                    valid_to=week,
                    region="kaernten",
                    url="javascript:alert(1)",
                    page_images=["https://p/1.jpg", "https://p/evil.jpg", "https://p/gone.jpg"],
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
                    valid_to=week,
                    pdf_url="https://dam.example/d.pdf",
                ),
                Leaflet(
                    source="spar-flugblatt",
                    chain="spar",
                    id="old",
                    title="SPAR: alt",
                    valid_to=TODAY - timedelta(days=1),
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
                    valid_to=week,
                ),
                Offer(source="spar-aktionen", chain="spar", id="9", title="Butterkeks", price=0.99, valid_to=week),
            ]
        )
        milk = Product(chain="billa", id="1", name="Vollmilch", price=1.59)
        s.save_products([milk], TODAY - timedelta(days=3))
        milk.price = 1.39
        s.save_products([milk, Product(chain="spar", id="a/b", name="Milch", price=1.49)], TODAY)
        s.save_products([Product(chain="spar", id="old", name="Altmilch", price=1.0)], TODAY - timedelta(days=90))
    return path


@pytest.fixture
def chains() -> Chains:
    return Chains()


@pytest.fixture
def client(tmp_path, chains):
    """The whole app with an admin password and a tiny built client."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Feschtgsport</title>")
    (dist / "assets" / "index-abc.js").write_text("1")
    app = create_app(
        make_db(tmp_path),
        admin_password=PASSWORD,
        http_factory=lambda: Http(transport=httpx.MockTransport(lambda request: httpx.Response(404))),
        media_transport=httpx.MockTransport(chains),
        dist=dist,
    )
    # a computer in the home network, which may also read the API description
    with TestClient(app, client=("192.168.1.20", 50000)) as client:
        yield client


@pytest.fixture
def admin(client):
    """The same, signed in and sending the page's own header."""
    client.headers.update(OWN_PAGE)
    assert client.post("/api/admin/login", json={"password": PASSWORD}).json() == {"enabled": True, "signedIn": True}
    return client


# ----------------------------------------------------------------------
# open endpoints
# ----------------------------------------------------------------------
def test_leaflets(client):
    data = client.get("/api/leaflets").json()
    by_chain = {leaflet["chain"]: leaflet for leaflet in data["leaflets"]}
    assert set(by_chain) == {"billa-plus", "lidl", "mueller"}  # yesterday's SPAR leaflet is gone
    plus = by_chain["billa-plus"]
    assert (plus["chainName"], plus["title"], plus["region"], plus["offers"], plus["pages"]) == (
        "BILLA PLUS",
        "Flugblatt KW 51",
        "Kärnten",
        1,
        3,
    )
    assert plus["cover"] == "/api/cover/billa-plus-flugblatt/kw51" and plus["url"] is None  # no javascript: links
    assert by_chain["lidl"]["upcoming"] is True and data["leaflets"][-1]["chain"] == "lidl"


def test_leaflet_detail(client):
    detail = client.get("/api/leaflets/billa-plus-flugblatt/kw51").json()
    assert detail["pageImages"][0] == "https://p/1.jpg" and detail["pdf"] is None
    assert client.get("/api/leaflets/mueller-flugblatt/d.pdf").json()["pdf"] == "/api/pdf/mueller-flugblatt/d.pdf"
    offers = client.get("/api/leaflets/billa-plus-flugblatt/kw51/offers").json()
    assert [offer["title"] for offer in offers] == ["Teebutter"]
    assert client.get("/api/leaflets/nope/nope").status_code == 404


def test_signed_pages_go_through_the_server(tmp_path):
    path = str(tmp_path / "s.db")
    base = "https://cdn.ipaper.io/iPaper/Papers/x/Pages"
    with Store(path) as store:
        store.save_leaflets(
            [Leaflet(source="spar-flugblatt", chain="spar", id="1", title="F", page_images=[f"{base}/1/Zoom.jpg"])]
        )
    from feschtgsport.sources import ipaper

    with TestClient(create_app(path)) as client:
        pages = client.get("/api/leaflets/spar-flugblatt/1").json()["pageImages"]
    expected = "/api/page/spar-flugblatt/1/0" if ipaper.is_image(f"{base}/1/Zoom.jpg") else f"{base}/1/Zoom.jpg"
    assert pages == [expected]


def test_offers_count_every_chain_and_page_through(client):
    data = client.get("/api/offers", params={"q": "butter", "limit": 1}).json()
    assert data["total"] == 2 and len(data["items"]) == 1
    assert data["chains"] == [
        {"chain": "billa-plus", "name": "BILLA PLUS", "count": 1},
        {"chain": "spar", "name": "SPAR", "count": 1},
    ]
    only = client.get("/api/offers", params={"q": "butter", "chain": "spar"}).json()
    assert only["total"] == 1 and only["items"][0]["title"] == "Butterkeks" and len(only["chains"]) == 2
    assert client.get("/api/offers", params={"sort": "drop table"}).status_code == 422


def test_products_with_history(client):
    current = client.get("/api/products", params={"q": "milch", "sort": "price"}).json()
    assert [item["name"] for item in current["items"]] == ["Vollmilch", "Milch"]
    assert client.get("/api/products", params={"q": "milch", "old": True}).json()["total"] == 3
    detail = client.get("/api/products/billa/1").json()
    assert [point["price"] for point in detail["history"]] == [1.59, 1.39]
    assert client.get("/api/products/spar/a%2Fb").json()["product"]["id"] == "a/b"
    assert client.get("/api/products/billa/nope").status_code == 404


def test_status_and_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    status = client.get("/api/status").json()
    assert (status["products"], status["leaflets"], status["collecting"]) == (3, 4, False)


# ----------------------------------------------------------------------
# pictures
# ----------------------------------------------------------------------
def test_cover_is_made_once_and_small(client, chains):
    for _ in range(2):
        answer = client.get("/api/cover/billa-plus-flugblatt/kw51")
        assert answer.status_code == 200 and answer.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(answer.content)).size[0] == 480
    assert chains.requests == ["https://p/1.jpg"]


def test_only_stored_pictures_are_passed_on(client):
    page = "/api/page/billa-plus-flugblatt/kw51"
    assert client.get(f"{page}/0").headers["content-type"] == "image/jpeg"
    assert client.get(f"{page}/1").status_code == 502  # a web page instead of a picture
    assert client.get(f"{page}/2").status_code == 502
    assert client.get(f"{page}/5").status_code == 404 and client.get(f"{page}/-1").status_code == 404
    assert client.get("/api/pdf/billa-plus-flugblatt/kw51").status_code == 404
    assert client.get("/api/pdf/mueller-flugblatt/d.pdf").status_code == 502  # a picture instead of a PDF


def test_a_pdf_can_be_read_in_parts(tmp_path, chains):
    path = str(tmp_path / "p.db")
    with Store(path) as store:
        store.save_leaflets([Leaflet(source="m", chain="mueller", id="1", title="F", pdf_url="https://m/part.pdf")])
    with TestClient(create_app(path, media_transport=httpx.MockTransport(chains))) as client:
        whole = client.get("/api/pdf/m/1")
        part = client.get("/api/pdf/m/1", headers={"range": "bytes=0-3"})
    assert whole.status_code == 200 and whole.headers["accept-ranges"] == "bytes" and whole.headers["content-length"]
    assert (part.status_code, part.content, part.headers["content-range"]) == (206, b"%PDF", "bytes 0-3/9")


# ----------------------------------------------------------------------
# the page
# ----------------------------------------------------------------------
def test_client_files_and_routes(client):
    for path in ("/", "/preise", "/verwaltung/zeitplan", "/flugblatt/mueller-flugblatt/d.pdf"):
        answer = client.get(path)
        assert answer.status_code == 200 and "Feschtgsport" in answer.text, path
    assert "immutable" in client.get("/assets/index-abc.js").headers["cache-control"]
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]
    assert client.get("/api/nope").status_code == 404 and client.post("/api/nope").status_code == 404


def test_nothing_outside_the_client_folder_is_served(client):
    for path in ("/..%2fweb.db", "/%2e%2e/web.db", "/assets/..%2f..%2fweb.db"):
        assert b"SQLite" not in client.get(path).content


def test_message_when_the_client_is_not_built(tmp_path):
    with TestClient(create_app(str(tmp_path / "e.db"), dist=tmp_path / "missing")) as client:
        answer = client.get("/")
        assert answer.status_code == 503 and "npm run build" in answer.text
        assert client.get("/api/health").status_code == 200


def test_api_docs(client):
    assert "swagger-ui" in client.get("/api/docs").text
    paths = client.get("/api/openapi.json").json()["paths"]
    assert "/api/products" in paths and "/api/admin/settings" in paths and "/api/{path}" not in paths
    assert "/api/basket" in paths


@pytest.mark.parametrize(
    "address, headers",
    [
        ("84.115.10.20", {}),  # straight from the internet
        ("10.0.0.5", {"host": "feschtgsport.tunefishservers.net"}),  # the public name, also at home
        ("172.18.0.3", {"host": "10.0.0.10:8097", "cf-connecting-ip": "84.115.10.20"}),  # Cloudflare Tunnel
        ("127.0.0.1", {"host": "tower:8097", "x-forwarded-for": "84.115.10.20, 10.0.0.2"}),  # reverse proxy
        ("127.0.0.1", {"host": "tower", "forwarded": 'for="[2a02:8388::1]:4711";proto=https'}),
    ],
)
def test_api_docs_stay_in_the_home_network(tmp_path, address, headers):
    with TestClient(create_app(make_db(tmp_path)), client=(address, 50000)) as client:
        for path in ("/api/docs", "/api/openapi.json", "/swagger/swagger-ui-bundle.js"):
            answer = client.get(path, headers=headers)
            assert answer.status_code == 404, path
        assert client.get("/api/health", headers=headers).status_code == 200


@pytest.mark.parametrize(
    "address, host",
    [("10.0.0.5", "10.0.0.10:8097"), ("192.168.1.7", "tower:8097"), ("::1", "localhost:8080"), ("10.0.0.5", "nas.lan")],
)
def test_api_docs_open_at_home(tmp_path, address, host):
    with TestClient(create_app(make_db(tmp_path)), client=(address, 50000)) as client:
        assert client.get("/api/docs", headers={"host": host}).status_code == 200
        assert client.get("/api/openapi.json", headers={"host": host}).status_code == 200


# ----------------------------------------------------------------------
# admin
# ----------------------------------------------------------------------
ADMIN_READS = ["sources", "runs", "job", "settings", "database", "live?source=billa&q=x"]
ADMIN_WRITES = [
    ("post", "job/collect", {}),
    ("post", "job/import", None),
    ("post", "job/stop", None),
    ("post", "try", {"source": "billa"}),
    ("put", "settings", {}),
]


def test_every_admin_endpoint_needs_the_login(client):
    listed = [path for path in client.get("/api/openapi.json").json()["paths"] if path.startswith("/api/admin/")]
    tested = {f"/api/admin/{path.split('?')[0]}" for path in ADMIN_READS} | {
        f"/api/admin/{path}" for _, path, _ in ADMIN_WRITES
    }
    assert set(listed) - tested == {"/api/admin/session", "/api/admin/login", "/api/admin/logout"}
    for path in ADMIN_READS:
        assert client.get(f"/api/admin/{path}").status_code == 401, path
    for method, path, body in ADMIN_WRITES:
        answer = client.request(method, f"/api/admin/{path}", json=body, headers=OWN_PAGE)
        assert answer.status_code == 401, path


def test_changes_need_the_pages_own_header(admin):
    del admin.headers["x-feschtgsport"]
    for method, path, body in ADMIN_WRITES:
        assert admin.request(method, f"/api/admin/{path}", json=body).status_code == 403, path
    assert admin.post("/api/admin/login", json={"password": PASSWORD}).status_code == 403


def test_login_locks_after_ten_wrong_passwords(client):
    for _ in range(10):
        answer = client.post("/api/admin/login", json={"password": "falsch"}, headers=OWN_PAGE)
        assert answer.status_code == 401
    answer = client.post("/api/admin/login", json={"password": PASSWORD}, headers=OWN_PAGE)
    assert answer.status_code == 429 and answer.json()["detail"] == "too_many_attempts"


def test_a_stranger_behind_the_tunnel_does_not_lock_out_the_owner(client):
    stranger = {**OWN_PAGE, "cf-connecting-ip": "203.0.113.7", "x-forwarded-proto": "https"}
    for _ in range(10):
        assert client.post("/api/admin/login", json={"password": "falsch"}, headers=stranger).status_code == 401
    assert client.post("/api/admin/login", json={"password": PASSWORD}, headers=stranger).status_code == 429
    owner = {**stranger, "cf-connecting-ip": "198.51.100.4"}
    answer = client.post("/api/admin/login", json={"password": PASSWORD}, headers=owner)
    assert answer.status_code == 200
    # the browser used HTTPS, so the cookie is sent only over HTTPS
    assert "secure" in answer.headers["set-cookie"].lower()


def test_made_up_visitor_addresses_still_end_at_the_address_limit(client):
    for number in range(100):
        headers = {**OWN_PAGE, "cf-connecting-ip": f"203.0.113.{number}"}
        assert client.post("/api/admin/login", json={"password": "falsch"}, headers=headers).status_code == 401
    headers = {**OWN_PAGE, "cf-connecting-ip": "198.51.100.4"}
    assert client.post("/api/admin/login", json={"password": PASSWORD}, headers=headers).status_code == 429


def test_login_cookie_over_plain_http_is_not_marked_secure(client):
    answer = client.post("/api/admin/login", json={"password": PASSWORD}, headers=OWN_PAGE)
    assert answer.status_code == 200 and "secure" not in answer.headers["set-cookie"].lower()


def test_forged_and_old_cookies_are_refused(client):
    for cookie in ("9999999999.abc", f"{int(time.time()) - 5}.abc", "x", "9999999999.é"):
        answer = client.get("/api/admin/settings", headers={"cookie": f"feschtgsport_admin={cookie}".encode()})
        assert answer.status_code == 401, cookie


def test_login_survives_a_restart_but_not_a_new_password(admin, tmp_path):
    cookie = {"cookie": f"feschtgsport_admin={admin.cookies['feschtgsport_admin']}"}
    for password, expected in ((PASSWORD, 200), ("anderes", 401)):
        with TestClient(create_app(str(tmp_path / "web.db"), admin_password=password)) as restarted:
            assert restarted.get("/api/admin/settings", headers=cookie).status_code == expected


def test_logout(admin):
    assert admin.get("/api/admin/settings").status_code == 200
    admin.post("/api/admin/logout")
    assert admin.get("/api/admin/session").json() == {"enabled": True, "signedIn": False}
    assert admin.get("/api/admin/settings").status_code == 401


def test_without_a_password_the_admin_page_is_off(tmp_path):
    with TestClient(create_app(str(tmp_path / "e.db"))) as client:
        assert client.get("/api/admin/session").json() == {"enabled": False, "signedIn": False}
        assert client.post("/api/admin/login", json={"password": ""}, headers=OWN_PAGE).status_code == 503
        assert client.get("/api/admin/settings").status_code == 503


def test_settings_are_saved(admin):
    current = admin.get("/api/admin/settings").json()
    assert current["plz"] == "1010" and current["catalog"]["times"] == ["06:15"]
    current["plz"] = "9020"
    current["catalog"] = {"enabled": True, "times": ["22:00", "03:30"], "days": [6, 0]}
    saved = admin.put("/api/admin/settings", json=current).json()
    assert saved["catalog"] == {"enabled": True, "times": ["03:30", "22:00"], "days": [0, 6]}
    assert admin.get("/api/admin/settings").json() == saved
    for wrong in ({"plz": "0000"}, {"catalog": {"times": ["25:00"]}}, {"disabledSources": ["spra"]}, {"parallel": 99}):
        assert admin.put("/api/admin/settings", json={**current, **wrong}).status_code == 422, wrong


def test_sources_and_runs(admin):
    sources = {source["name"]: source for source in admin.get("/api/admin/sources").json()}
    assert sources["billa"]["enabled"] and sources["billa"]["lastRun"] is None and sources["mueller"]["experimental"]
    admin.put("/api/admin/settings", json={"disabledSources": ["penny"]})
    sources = {source["name"]: source for source in admin.get("/api/admin/sources").json()}
    assert not sources["penny"]["enabled"]


def wait_for_job(client) -> dict:
    """The job once it is finished."""
    for _ in range(500):
        job = client.get("/api/admin/job").json()["job"]
        if job and not job["running"]:
            return job
        time.sleep(0.01)
    raise AssertionError("the job never finished")


def test_collect_runs_in_the_background(admin):
    assert admin.post("/api/admin/job/collect", json={"sources": ["bila"]}).status_code == 422
    assert admin.post("/api/admin/job/collect", json={"sources": ["hofer"], "limit": 1}).status_code == 202
    job = wait_for_job(admin)  # every address answers 404 here
    assert job["kind"] == "collect" and job["results"][0]["source"] == "hofer"
    runs = admin.get("/api/admin/runs", params={"source": "hofer"}).json()
    assert runs[0]["status"] == job["results"][0]["status"]


def test_failed_import_says_why(admin):
    assert admin.post("/api/admin/job/import").status_code == 202
    assert wait_for_job(admin)["error"]


def test_try_and_live_report_the_chains_error(admin):
    answer = admin.post("/api/admin/try", json={"source": "hofer"}).json()
    assert answer["records"] == [] and "404" in answer["error"]
    assert admin.get("/api/admin/live", params={"source": "hofer", "q": "milch"}).status_code == 502
    assert admin.get("/api/admin/live", params={"source": "marktguru", "q": "milch"}).status_code == 422


def test_database_info(admin):
    info = admin.get("/api/admin/database").json()
    assert info["bytes"] > 0 and info["products"] == 3 and info["prices"] == 4


def test_display_titles():
    assert display_title("SPAR: Flugblatt KW 51", "spar") == "Flugblatt KW 51"
    assert display_title("T&G Flugblatt KW 49–50", "tundg") == "Flugblatt KW 49–50"
    assert display_title("Deluxe Magazin", "lidl") == "Deluxe Magazin"


def test_dashboard(client, tmp_path):
    with Store(str(tmp_path / "web.db")) as store:
        store.save_products([Product(chain="spar", id="up", name="Brot", price=2.0)], TODAY - timedelta(days=30))
        store.save_products([Product(chain="spar", id="up", name="Brot", price=2.5)], TODAY)
        deal = {"source": "spar-aktionen", "chain": "spar", "image": "https://i/1.jpg", "valid_to": TODAY}
        store.save_offers(
            [
                Offer(**deal, id="1", title="Käse", price=5.0, regular_price=10.0, product_id="up"),
                Offer(**deal, id="2", title="Käse, andere Sorte", price=5.0, regular_price=10.0),
                Offer(**deal, id="3", title="Masken", price=1.0, regular_price=25.0),
                Offer(**deal, id="4", title="Restposten", price=5.0, regular_price=9.0, conditions="Abverkauf"),
                Offer(**deal, id="5", title="Wurst", price=8.0, regular_price=10.0),
                Offer(**deal, id="6", title="Saft", price=8.5, regular_price=10.0),
                Offer(**{**deal, "source": "marktguru"}, id="7", title="Bier", price=1.0, regular_price=3.0),
                Offer(**{**deal, "chain": "lidl", "source": "lidl-plus"}, id="8", title="Öl", price=6, regular_price=8),
            ]
        )
        mixed = store.best_offers(TODAY, per_chain=1, limit=2)
        assert [offer["title"] for offer in mixed] == ["Käse", "Öl"]  # other chains first
        filled = store.best_offers(TODAY, per_chain=1, limit=3)
        assert [offer["title"] for offer in filled] == ["Käse", "Öl", "Wurst"]  # then more of the same
    data = client.get("/api/dashboard").json()
    assert [offer["title"] for offer in data["deals"]] == ["Käse", "Öl", "Wurst", "Saft"]
    assert data["deals"][0]["hasProduct"] is True and data["deals"][1]["hasProduct"] is False
    assert [offer["title"] for offer in data["ending"]] == ["Käse", "Öl", "Wurst", "Saft"]
    assert (data["drops"], data["rises"]) == (1, 1)
    cheaper = data["cheaper"][0]
    assert (cheaper["name"], cheaper["oldPrice"], cheaper["price"]) == ("Vollmilch", 1.59, 1.39)
    assert cheaper["changed"] == TODAY.isoformat()
    spar = next(chain for chain in data["chains"] if chain["chain"] == "spar")
    assert spar == {"chain": "spar", "name": "SPAR", "products": 2, "offers": 8, "leaflets": 0}


def test_dashboard_without_data(tmp_path):
    with TestClient(create_app(str(tmp_path / "empty.db"))) as client:
        data = client.get("/api/dashboard").json()
    assert data == {"chains": [], "deals": [], "ending": [], "cheaper": [], "drops": 0, "rises": 0}


def test_a_page_list_that_repeats_the_cover_is_not_shown(tmp_path):
    path = str(tmp_path / "r.db")
    with Store(path) as s:
        cover = "https://view.publitas.com/1/2/pages/aaa-at1600.jpg"
        s.save_leaflets(
            [
                Leaflet(
                    source="billa-flugblatt",
                    chain="billa",
                    id="kw51",
                    title="F",
                    valid_to=TODAY + timedelta(days=3),
                    page_images=[cover, cover, cover],
                    pdf_url="https://p/part.pdf",
                )
            ]
        )
    with TestClient(create_app(path)) as client:
        detail = client.get("/api/leaflets/billa-flugblatt/kw51").json()
        assert detail["pageImages"] == [] and detail["pdf"] == "/api/pdf/billa-flugblatt/kw51" and detail["readable"]


def test_service_worker_and_manifest_are_never_kept_old(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html>")
    (dist / "sw.js").write_text("self.addEventListener('fetch', () => {});")
    (dist / "manifest.webmanifest").write_text("{}")
    with TestClient(create_app(make_db(tmp_path), dist=dist)) as client:
        worker = client.get("/sw.js")
        assert worker.headers["cache-control"] == "no-cache" and "javascript" in worker.headers["content-type"]
        manifest = client.get("/manifest.webmanifest")
        assert manifest.headers["content-type"].startswith("application/manifest+json")
