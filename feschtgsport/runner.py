"""Starts collections from the running web app: once a day by itself, or when
somebody presses the button on the admin page.

A collection runs in its own thread with its own event loop and database
connection, so parsing and storing 40,000 articles never holds up a page. Only
one collection runs at a time.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from feschtgsport import heisse_preise, settings, sources
from feschtgsport.collector import RunResult, collect
from feschtgsport.http import Http
from feschtgsport.sources import Source
from feschtgsport.storage import Store

log = logging.getLogger(__name__)

CHECK_EVERY = 20.0  # seconds between two looks at the clock


class Busy(Exception):
    """A collection or an import is already running."""


def next_run(now: datetime, at: str) -> datetime:
    """The next time the clock shows `at` ("06:15"), today or tomorrow."""
    hour, minute = (int(part) for part in at.split(":"))
    moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return moment if moment > now else moment + timedelta(days=1)


@dataclass
class Job:
    """The running or last job, as the admin page shows it."""

    kind: str  # "collect" or "import"
    started: datetime
    trigger: str  # "manual" or "schedule"
    finished: Optional[datetime] = None
    error: Optional[str] = None
    message: Optional[str] = None
    results: dict[str, RunResult] = field(default_factory=dict)


class Runner:
    """Owns the one background job and the daily schedule."""

    def __init__(self, db_path: str, http_factory: Callable[[], Http] = Http):
        self.db_path = db_path
        self._http_factory = http_factory
        self._lock = threading.Lock()
        self._job: Optional[Job] = None
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._task: Optional[asyncio.Task] = None
        self._scheduler: Optional[asyncio.Task] = None
        self._next: Optional[datetime] = None

    # ------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        """Whether a job is at work right now."""
        return self._thread is not None and self._thread.is_alive()

    @property
    def next_collection(self) -> Optional[datetime]:
        """When the daily collection starts next; None when it is switched off."""
        return self._next

    def snapshot(self) -> Optional[dict]:
        """A copy of the job for the API, safe to read while the job goes on."""
        with self._lock:
            if self._job is None:
                return None
            job = replace(self._job, results={})
            results = [{**asdict(result), "records": result.records} for result in self._job.results.values()]
        return {
            "kind": job.kind,
            "trigger": job.trigger,
            "running": job.finished is None,
            "started": job.started.isoformat(timespec="seconds"),
            "finished": job.finished.isoformat(timespec="seconds") if job.finished else None,
            "error": job.error,
            "message": job.message,
            "results": results,
        }

    # ------------------------------------------------------------------
    # jobs
    # ------------------------------------------------------------------
    def start_collection(self, chosen: list[Source], *, limit: Optional[int] = None, trigger: str = "manual") -> None:
        """Collects from the chosen sources in the background; raises Busy when a job is running."""
        job = Job("collect", datetime.now().astimezone(), trigger)
        job.results = {source.name: RunResult(source.name, source.kind, "waiting") for source in chosen}

        async def work(store: Store) -> None:
            """The collection itself, with the settings as they are now."""
            current = settings.load(store)
            async with self._http_factory() as http:
                await collect(
                    chosen,
                    store,
                    plz=current.plz,
                    lidl_store=current.lidl_store or None,
                    limit=limit,
                    http=http,
                    on_progress=self._remember,
                )

        self._start(job, work)

    def start_import(self, trigger: str = "manual") -> None:
        """Downloads and imports the price history of heisse-preise.io in the background."""

        async def work(store: Store) -> None:
            """Download, import, then delete the archive again (a few hundred MB)."""
            target = Path(self.db_path).resolve().parent / "heisse-preise-download.json"
            try:
                self._say("Das Archiv wird heruntergeladen …")
                async with self._http_factory() as http:
                    await heisse_preise.download(http, target)
                self._say("Die Preise werden eingelesen …")
                counts = heisse_preise.import_file(store, str(target))
                self._say(f"{sum(counts.values())} Artikel von {len(counts)} Ketten eingelesen.")
            finally:
                target.unlink(missing_ok=True)

        self._start(Job("import", datetime.now().astimezone(), trigger), work)

    def stop(self) -> bool:
        """Ends the running job; what it has stored so far stays. False when nothing was running."""
        loop, task = self._loop, self._task
        if not self.running or loop is None or task is None:
            return False
        loop.call_soon_threadsafe(task.cancel)
        return True

    def _say(self, message: str) -> None:
        """Sets the line the admin page shows below the job."""
        with self._lock:
            if self._job:
                self._job.message = message

    def _remember(self, result: RunResult) -> None:
        """Keeps a source's latest numbers for the admin page."""
        with self._lock:
            if self._job:
                self._job.results[result.source] = replace(result)

    def _start(self, job: Job, work: Callable) -> None:
        """Runs `work` in a new thread, unless another job is still at it."""
        with self._lock:
            if self.running:
                raise Busy("a job is already running")
            self._job = job
            self._thread = threading.Thread(target=self._run, args=(job, work), name=job.kind, daemon=True)
            self._thread.start()

    def _run(self, job: Job, work: Callable) -> None:
        """The job's thread: one event loop, one database connection, every error caught."""

        async def main() -> None:
            """Makes the task reachable for stop() and opens the database."""
            self._loop, self._task = asyncio.get_running_loop(), asyncio.current_task()
            with Store(self.db_path) as store:
                await work(store)

        error = None
        try:
            asyncio.run(main())
        except asyncio.CancelledError:
            error = "cancelled"
        except Exception as exc:
            log.exception("%s failed", job.kind)
            error = f"{type(exc).__name__}: {exc}"
        finally:
            with self._lock:
                self._loop = self._task = None
                for result in job.results.values():
                    if result.status in ("waiting", "running"):
                        result.status = "cancelled"
                job.error = error
                job.finished = datetime.now().astimezone()

    # ------------------------------------------------------------------
    # schedule
    # ------------------------------------------------------------------
    async def start_schedule(self) -> None:
        """Starts watching the clock; called once when the web app starts."""
        with Store(self.db_path) as store:
            store.close_interrupted_runs()
        self._scheduler = asyncio.create_task(self._watch_clock())

    async def shutdown(self) -> None:
        """Ends the schedule and the running job when the web app stops."""
        if self._scheduler:
            self._scheduler.cancel()
        thread = self._thread
        if self.stop() and thread:
            await asyncio.to_thread(thread.join, 10)

    async def _watch_clock(self) -> None:
        """Starts the daily collection. The settings are read every time, so a
        new time counts at once, and an error only costs this one look."""
        due: Optional[datetime] = None
        planned_for = None
        while True:
            try:
                with Store(self.db_path) as store:
                    current = settings.load(store)
                now = datetime.now()
                plan = (current.auto_collect, current.collect_at)
                if plan != planned_for:
                    planned_for = plan
                    due = next_run(now, current.collect_at) if current.auto_collect else None
                if due and now >= due:
                    due = next_run(now, current.collect_at)
                    chosen = [source for source in sources.select() if source.name not in current.disabled_sources]
                    self.start_collection(chosen, trigger="schedule")
                self._next = due
            except Busy:
                log.warning("the daily collection was skipped: another job is still running")
            except Exception:
                log.exception("the daily collection could not be started")
            await asyncio.sleep(CHECK_EVERY)
