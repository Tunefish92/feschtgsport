"""Comparing an article with the other chains, and the basket."""

from fastapi.testclient import TestClient

from feschtgsport import compare, units
from feschtgsport.models import Product
from feschtgsport.storage import Store
from feschtgsport.web.app import create_app


def article(chain, pid, name, brand, size, price, regular=None, gtin=None):
    """An article with size and unit price filled in as the sources do."""
    quantity, unit = units.parse_size(size)
    return Product(
        chain=chain,
        id=pid,
        name=name,
        brand=brand,
        size_text=size,
        quantity=quantity,
        unit=unit,
        price=price,
        regular_price=regular,
        on_promotion=regular is not None,
        unit_price=round(price / quantity, 2),
        gtin=gtin,
    )


SHELF = [
    article("billa", "b1", "Clever Vollmilch 3,5%", None, "1 l", 1.15),
    article("billa", "b2", "Ja! Natürlich Bio Vollmilch 3,5%", None, "1 l", 1.69),
    article("billa", "b3", "Teebutter", "Schärdinger", "250 g", 2.99),
    article("billa", "b4", "Coca-Cola", "Coca-Cola", "1,5 l", 2.29),
    article("billa", "b5", "Freilandeier Größe M", "Clever", "10 Stück", 3.49),
    article("spar", "s1", "Vollmilch 3,5%", "S-BUDGET", "1 l", 1.09),
    article("spar", "s2", "Kärntner Vollmilch", "SPAR", "1 l", 1.42),
    article("spar", "s3", "Teebutter", "Schärdinger", "250 g", 3.19, regular=3.49),
    article("spar", "s4", "Coca-Cola Original", "Coca-Cola", "1,5 l", 2.39),
    article("spar", "s5", "Vollmilchschokolade", "SPAR", "100 g", 0.99),
    article("spar", "s6", "Eier aus Bodenhaltung", "S-BUDGET", "10 Stk", 2.79),
    article("hofer", "h1", "MILSANI Frische Vollmilch 3,5% Fett", None, "1 l", 1.09),
    article("hofer", "h2", "Coca-Cola 1,5l", None, "1,5 l", 2.19),
    article("hofer", "h3", "Haltbare Milch 0,5%", None, "1 l", 0.99),
    article("hofer", "h4", "Teebutter", None, "250 g", 2.79),
    article("hofer", "h5", "Eierlikör", None, "0,7 l", 7.99),
    article("dm", "d1", "Bio Vollmilch 3,8%", "dmBio", "1 l", 1.45),
    article("dm", "d2", "Cola Zero", "Pepsi", "1,5 l", 1.99, gtin="00012345678905"),
    article("bipa", "p1", "Pepsi Zero Sugar", None, "0,33 l", 0.89, gtin="12345678905"),
]


def shelf(tmp_path) -> Store:
    """A database with the shelf above."""
    store = Store(str(tmp_path / "compare.db"))
    store.save_products(SHELF)
    return store


def test_words_leave_out_sizes_brands_and_praise():
    assert compare.words("MILSANI Frische Vollmilch 3,5 % Fett 1 l") == {"vollmilch", "3.5%"}
    assert compare.words("Coca-Cola 1,5l") == {"coca", "cola"}
    assert compare.words("Äpfel aus Österreich, 6x0,5l") == {"aepfel"}


def test_same_size():
    assert compare.same_size(1.0, "l", 1.02, "l") and not compare.same_size(0.5, "l", 1.0, "l")
    assert not compare.same_size(1.0, "l", 1.0, "kg") and compare.same_size(None, None, None, None)


def test_other_chains(tmp_path):
    with shelf(tmp_path) as store:

        def found(chain, pid):
            return [
                (m.row["chain"], m.row["id"], m.kind) for m in compare.other_chains(store, store.product(chain, pid))
            ]

        # the house brands' milk of every chain, cheapest first; organic and 0.5 % milk stay out
        assert found("billa", "b1") == [("hofer", "h1", "similar"), ("spar", "s1", "similar")]
        # a brand is the same article; another chain's own butter is comparable
        assert found("billa", "b3") == [("hofer", "h4", "similar"), ("spar", "s3", "same")]
        assert found("billa", "b4") == [("hofer", "h2", "same"), ("spar", "s4", "same")]
        # the same barcode counts even with another name and size
        assert found("dm", "d2") == [("bipa", "p1", "same")]
        assert found("spar", "s5") == []  # chocolate is no milk


def test_basket_line_takes_the_lowest_price_per_unit(tmp_path):
    with shelf(tmp_path) as store:
        milk = next(item for item in compare.BASKET if item.label == "Vollmilch")
        assert {chain: row["id"] for chain, row in compare.basket_line(store, milk).items()} == {
            "billa": "b1",
            "spar": "s1",
            "hofer": "h1",
            "dm": "d1",
        }
        eggs = next(item for item in compare.BASKET if item.label == "Eier")
        assert set(compare.basket_line(store, eggs)) == {"billa", "spar"}  # Eierlikör is no egg


def test_basket_and_comparison_endpoints(tmp_path):
    shelf(tmp_path).close()
    with TestClient(create_app(str(tmp_path / "compare.db"))) as client:
        detail = client.get("/api/products/billa/b3").json()
        assert [(other["chain"], other["match"]) for other in detail["compare"]] == [
            ("hofer", "similar"),
            ("spar", "same"),
        ]
        basket = client.get("/api/basket").json()
        milk = next(line for line in basket["lines"] if line["label"] == "Vollmilch")
        assert milk["sizeText"] == "1 l" and [price["chain"] for price in milk["prices"]][:2] == ["hofer", "spar"]
        butter = next(line for line in basket["lines"] if line["label"] == "Butter")
        spar = next(price for price in butter["prices"] if price["chain"] == "spar")
        assert (spar["cost"], spar["regularCost"]) == (3.19, 3.49)  # the promotion and the normal price
        totals = {total["chain"]: total for total in basket["chains"]}
        assert totals["billa"]["found"] == 3 and totals["billa"]["total"] == round(1.15 + 2.99 + 3.49, 2)


def test_products_by_promotion(tmp_path):
    shelf(tmp_path).close()
    with TestClient(create_app(str(tmp_path / "compare.db"))) as client:
        promoted = client.get("/api/products", params={"promotion": "true"}).json()
        assert [item["id"] for item in promoted["items"]] == ["s3"]
        normal = client.get("/api/products", params={"promotion": "false", "chain": "spar"}).json()
        assert normal["total"] == 5 and all(not item["onPromotion"] for item in normal["items"])
