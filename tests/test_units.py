from datetime import date

from feschtgsport import units
from feschtgsport.regions import province_name, province_slug


def test_money_and_cents():
    assert units.money("€ 1,42") == 1.42
    assert units.money("3,45 €") == 3.45
    assert units.money("-,99") == 0.99
    assert units.money(2) == 2.0
    assert units.money(None) is None
    assert units.cents(199) == 1.99
    assert units.cents("289") == 2.89
    assert units.cents(None) is None


def test_sizes():
    assert units.parse_size("500 g") == (0.5, "kg")
    assert units.parse_size("6 x 0,5 l") == (3.0, "l")
    assert units.parse_size("6x330ml") == (1.98, "l")
    assert units.parse_size("Je 250 g") == (0.25, "kg")
    assert units.parse_size("10 Stück") == (10, "stk")
    assert units.parse_size("per kg") == (1, "kg")
    assert units.parse_size("Packung") == (None, None)
    assert units.normalize(100, "ml") == (0.1, "l")


def test_unit_prices():
    assert units.parse_unit_price("1 kg = 11.96") == (11.96, "kg")
    assert units.parse_unit_price("6,90 € je 100 ml") == (69.0, "l")
    assert units.parse_unit_price("€ 1,42/1 l") == (1.42, "l")
    assert units.parse_unit_price("2,76 €/L") == (2.76, "l")
    assert units.parse_unit_price("(1 l = € 1,45)") == (1.45, "l")
    assert units.per_base(0.5, 30, "Stück") == (0.0167, "stk")


def test_days_are_austrian():
    assert units.to_day("2026-12-24T22:59:59Z") == date(2026, 12, 24)
    assert units.to_day("2026-12-13T23:30:00Z") == date(2026, 12, 14)  # past midnight in Vienna
    assert units.to_day("2026-12-24") == date(2026, 12, 24)
    assert units.to_day("24.12.2026") == date(2026, 12, 24)
    assert units.to_day(1796252400) == date(2026, 12, 3)
    assert units.to_day(None) is None


def test_provinces():
    assert province_slug("9020") == "kaernten"
    assert province_slug("9900") == "tirol"  # East Tyrol
    assert province_slug("6850") == "vorarlberg"
    assert province_slug("3100") == "niederoesterreich"
    assert province_name("9020") == "Kärnten"


def test_size_of_single_pieces():
    assert units.parse_size("per Stück") == (1.0, "stk")
    assert units.parse_size("pro kg") == (1.0, "kg")
