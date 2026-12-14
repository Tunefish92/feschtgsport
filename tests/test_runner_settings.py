import threading
import time
from datetime import date, datetime

import httpx
import pytest

from feschtgsport import cli, settings
from feschtgsport.http import Http
from feschtgsport.models import Product
from feschtgsport.runner import Busy, Runner, next_run
from feschtgsport.sources.base import CatalogSource
from feschtgsport.storage import Store


def offline() -> Http:
    return Http(transport=httpx.MockTransport(lambda request: httpx.Response(404)))


class Waiting(CatalogSource):
    """Delivers one article, then waits until the test lets it go on."""

    name, chain = "waiting", "billa"

    def __init__(self):
        self.started, self.go_on = threading.Event(), threading.Event()

    async def fetch(self, ctx):
        import asyncio

        yield Product(chain="billa", id=ctx.plz, name="Milch", price=1.0)
        self.started.set()
        while not self.go_on.is_set():
            await asyncio.sleep(0.01)


def wait_until_idle(runner: Runner) -> None:
    deadline = time.monotonic() + 5
    while runner.running and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not runner.running


@pytest.fixture
def runner(tmp_path):
    return Runner(str(tmp_path / "r.db"), http_factory=offline)


def test_next_run():
    assert next_run(datetime(2026, 12, 14, 5, 0), "06:15") == datetime(2026, 12, 14, 6, 15)
    assert next_run(datetime(2026, 12, 14, 6, 15), "06:15") == datetime(2026, 12, 15, 6, 15)


def test_only_one_collection_at_a_time(runner):
    with Store(runner.db_path) as store:
        settings.save(store, settings.Settings(plz="9020"))
    source = Waiting()
    runner.start_collection([source])
    assert source.started.wait(5)
    with pytest.raises(Busy):
        runner.start_collection([Waiting()])
    assert runner.snapshot()["running"] and runner.snapshot()["results"][0]["status"] == "running"
    source.go_on.set()
    wait_until_idle(runner)
    job = runner.snapshot()
    assert (job["running"], job["error"], job["results"][0]["status"], job["results"][0]["records"]) == (
        False,
        None,
        "ok",
        1,
    )
    with Store(runner.db_path) as store:
        assert store.product("billa", "9020")  # collected with the postcode from the settings


def test_stopping_keeps_what_was_collected(runner):
    source = Waiting()
    runner.start_collection([source])
    assert source.started.wait(5) and runner.stop()
    wait_until_idle(runner)
    assert runner.snapshot()["results"][0]["status"] == "cancelled" and runner.stop() is False
    with Store(runner.db_path) as store:
        assert store.totals()["products"] == 1 and store.last_runs()[0]["status"] == "cancelled"


def test_settings_saved_win_over_the_environment(monkeypatch):
    store = Store(":memory:")
    assert settings.load(store).plz == "1010"
    monkeypatch.setenv("FESCHTGSPORT_PLZ", "9020")
    assert settings.load(store).plz == "9020"
    settings.save(store, settings.Settings(plz="6020"), only={"plz"})
    assert settings.load(store).plz == "6020"


def test_invalid_environment_value_falls_back(monkeypatch):
    monkeypatch.setenv("FESCHTGSPORT_AT", "25:99")
    monkeypatch.setenv("FESCHTGSPORT_PLZ", "9020")
    loaded = settings.load(Store(":memory:"))
    assert (loaded.collect_at, loaded.plz) == ("06:15", "9020")


def test_settings_refuse_unknown_sources():
    with pytest.raises(ValueError, match="spra"):
        settings.Settings(disabled_sources=["spra"])


def test_schedule_survives_a_failed_collection(monkeypatch, caplog):
    def broken(args):
        raise RuntimeError("disk full")

    monkeypatch.setattr(cli, "cmd_collect", broken)
    cli._collect_safely(None)
    assert "disk full" in caplog.text


@pytest.mark.parametrize("command", [["try", "bila"], ["collect", "billa", "bila"], ["live", "bila", "x"]])
def test_mistyped_source_gives_one_clear_line(command, capsys, tmp_path):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["--db", str(tmp_path / "c.db"), *command])
    assert stopped.value.code == 2 and "unknown source 'bila'" in capsys.readouterr().err


def test_commands_read_the_database(tmp_path, capsys):
    path = str(tmp_path / "c.db")
    with Store(path) as store:
        store.save_products([Product(chain="billa", id="1", name="Milch", price=1.39)], date(2026, 12, 1))
    for command in (["search", "milch"], ["history", "billa", "1"], ["offers"], ["leaflets"], ["status"], ["sources"]):
        assert cli.main(["--db", path, *command]) == 0
    assert "1.39" in capsys.readouterr().out
