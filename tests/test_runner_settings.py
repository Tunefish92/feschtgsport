import threading
import time
from datetime import date, datetime

import httpx
import pytest

from feschtgsport import cli, settings
from feschtgsport.http import Http
from feschtgsport.models import Product
from feschtgsport.runner import Busy, Clock, Runner
from feschtgsport.settings import Schedule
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


def test_next_run_follows_times_and_weekdays():
    monday = datetime(2026, 12, 14, 6, 15)
    assert Schedule().next_run(monday.replace(hour=5)) == monday
    assert Schedule().next_run(monday) == datetime(2026, 12, 15, 6, 15)
    assert Schedule(times=["18:00", "06:15"]).next_run(monday) == datetime(2026, 12, 14, 18, 0)
    assert Schedule(days=[0]).next_run(monday) == datetime(2026, 12, 21, 6, 15)  # only Mondays, and today's is over
    assert Schedule(days=[3, 5]).next_run(monday) == datetime(2026, 12, 17, 6, 15)
    assert Schedule(enabled=False).next_run(monday) is None


@pytest.mark.parametrize(
    "values", [{"times": ["24:00"]}, {"times": ["6:15"]}, {"times": []}, {"days": [7]}, {"days": []}]
)
def test_schedule_refuses_impossible_plans(values):
    with pytest.raises(ValueError):
        Schedule(**values)


def test_clock_starts_each_kind_at_its_own_time():
    clock = Clock()
    plan = settings.Settings(catalog=Schedule(times=["03:00"]), leaflets=Schedule(enabled=False))
    assert clock.look(datetime(2026, 12, 14, 2, 0), plan) == set()
    assert clock.next_runs == {"catalog": datetime(2026, 12, 14, 3, 0), "offers": datetime(2026, 12, 14, 6, 15)}
    assert clock.look(datetime(2026, 12, 14, 3, 0, 5), plan) == {"catalog"}
    # nobody could start it, because a job was running: it still waits when the offers are due
    assert clock.look(datetime(2026, 12, 14, 6, 15, 5), plan) == {"catalog", "offers"}
    clock.done()
    assert clock.look(datetime(2026, 12, 14, 6, 16), plan) == set()
    assert clock.next_runs["catalog"] == datetime(2026, 12, 15, 3, 0)


def test_clock_follows_a_changed_schedule_at_once():
    clock = Clock()
    clock.look(datetime(2026, 12, 14, 2, 0), settings.Settings())
    changed = settings.Settings(catalog=Schedule(times=["02:30"]))
    assert clock.look(datetime(2026, 12, 14, 2, 1), changed) == set()
    assert clock.next_runs["catalog"] == datetime(2026, 12, 14, 2, 30)


async def test_schedule_collects_the_enabled_sources(runner, monkeypatch):
    import asyncio

    started = []
    monkeypatch.setattr("feschtgsport.runner.CHECK_EVERY", 0.01)
    monkeypatch.setattr(Clock, "look", lambda self, now, current: set() if started else {"offers"})
    monkeypatch.setattr(runner, "start_collection", lambda chosen, trigger: started.append((chosen, trigger)))
    with Store(runner.db_path) as store:
        store.start_run("billa", "catalog")
        settings.save(store, settings.Settings(disabled_sources=["spar-aktionen"]))
    await runner.start_schedule()
    for _ in range(200):
        if started:
            break
        await asyncio.sleep(0.01)
    await runner.shutdown()
    chosen, trigger = started[0]
    names = {source.name for source in chosen}
    assert trigger == "schedule" and "billa-aktionen" in names and not names & {"spar-aktionen", "billa"}


def test_a_new_installation_collects_at_once():
    clock = Clock()
    plan = settings.Settings(catalog=Schedule(enabled=False))
    clock.everything_is_due(plan)
    assert clock.look(datetime(2026, 12, 14, 20, 0), plan) == {"offers", "leaflets"}


async def test_a_saved_schedule_counts_at_once(runner):
    import asyncio

    with Store(runner.db_path) as store:
        store.start_run("billa", "catalog")
    await runner.start_schedule()  # looks at the clock only every 20 seconds
    for _ in range(200):
        if runner.next_runs:
            break
        await asyncio.sleep(0.01)
    with Store(runner.db_path) as store:
        settings.save(store, settings.Settings(catalog=Schedule(enabled=False)))
    runner.settings_changed()
    for _ in range(200):
        if "catalog" not in runner.next_runs:
            break
        await asyncio.sleep(0.01)
    await runner.shutdown()
    assert set(runner.next_runs) == {"offers", "leaflets"}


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
    assert (loaded.catalog.times, loaded.plz) == (["06:15"], "9020")
    monkeypatch.setenv("FESCHTGSPORT_AT", "04:30")
    assert settings.load(Store(":memory:")).leaflets.times == ["04:30"]


def test_options_for_the_sources():
    current = settings.Settings(plz="9020", terms=[" Tofu ", "Tofu", ""], marktguru_api_key="a")
    assert current.source_options() == {"plz": "9020", "lidl_store": None, "terms": ["Tofu"], "marktguru_keys": None}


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
