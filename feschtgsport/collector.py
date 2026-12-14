"""Runs sources and stores what they return. Each source runs on its own,
so one broken API is logged and the rest carry on."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Callable, Optional

from feschtgsport.http import Http, source_requests
from feschtgsport.models import Leaflet, Offer, Product, Record
from feschtgsport.sources import Context, Source
from feschtgsport.storage import Store

log = logging.getLogger(__name__)

BATCH = 500


@dataclass
class RunResult:
    """What one source delivered; `status` is waiting, running, ok, empty, error or cancelled."""

    source: str
    kind: str
    status: str
    products: int = 0
    offers: int = 0
    leaflets: int = 0
    requests: int = 0
    error: Optional[str] = None

    @property
    def records(self) -> int:
        """Everything the source stored, whatever its type."""
        return self.products + self.offers + self.leaflets


Progress = Callable[[RunResult], None]


def _save(store: Store, batch: list[Record], result: RunResult) -> None:
    """Writes a batch, counts it and empties it. The batch is emptied even when
    the database refuses it, so a failed write is reported once and not retried."""
    records = batch[:]
    batch.clear()
    products = [record for record in records if isinstance(record, Product)]
    offers = [record for record in records if isinstance(record, Offer)]
    leaflets = [record for record in records if isinstance(record, Leaflet)]
    if products:
        result.products += store.save_products(products)
    if offers:
        result.offers += store.save_offers(offers)
    if leaflets:
        result.leaflets += store.save_leaflets(leaflets)


async def run_source(
    source: Source,
    store: Store,
    ctx: Context,
    on_progress: Optional[Progress] = None,
    result: Optional[RunResult] = None,
) -> RunResult:
    """Runs one source to the end and records the run. Errors of the source or
    the database end up in the result; only a cancellation is passed on."""
    result = result or RunResult(source.name, source.kind, "waiting")
    result.status = "running"
    report = on_progress or (lambda _: None)
    counter = [0]
    token = source_requests.set(counter)
    batch: list[Record] = []
    run_id: Optional[int] = None
    try:
        run_id = store.start_run(source.name, source.kind)
        report(result)
        try:
            async for record in source.fetch(ctx):
                batch.append(record)
                if len(batch) >= BATCH:
                    _save(store, batch, result)
                    result.requests = counter[0]
                    report(result)
        finally:
            _save(store, batch, result)  # what came in before an error is still good data
        result.status = "ok" if result.records else "empty"
    except asyncio.CancelledError:
        result.status = "cancelled"
        raise
    except Exception as exc:  # one source failing must not stop the others
        result.status = "error"
        result.error = f"{type(exc).__name__}: {exc}"
        log.warning("%s failed after %d records: %s", source.name, result.records, result.error)
        log.debug("details", exc_info=True)
    finally:
        source_requests.reset(token)
        result.requests = counter[0]
        _finish(store, run_id, result)
        report(result)
    return result


def _finish(store: Store, run_id: Optional[int], result: RunResult) -> None:
    """Closes the run's row; a database that is still locked must not hide the result itself."""
    if run_id is None:
        return
    try:
        store.finish_run(run_id, result.status, result.records, result.requests, result.error)
    except Exception:
        log.exception("%s: the run could not be recorded", result.source)


async def collect(
    sources: list[Source],
    store: Store,
    *,
    plz: Optional[str] = None,
    limit: Optional[int] = None,
    terms: Optional[list[str]] = None,
    lidl_store: Optional[str] = None,
    marktguru_keys: Optional[tuple[str, str]] = None,
    parallel: int = 4,
    http: Optional[Http] = None,
    on_progress: Optional[Progress] = None,
) -> list[RunResult]:
    """Collect source results with bounded concurrency and isolated failures.

    `on_progress` is called with a source's result whenever it starts, stores a
    batch or ends."""
    if parallel < 1:
        raise ValueError("parallel must be at least 1")
    own_http = http is None
    http = http or Http()
    slots = asyncio.Semaphore(parallel)

    async def run_one(source: Source) -> RunResult:
        """Waits for a free slot, then runs the source."""
        async with slots:
            ctx = Context(http=http, limit=limit, terms=list(terms or []))
            if plz:
                ctx.plz = plz
            if lidl_store:
                ctx.lidl_store = lidl_store
            if marktguru_keys:
                ctx.marktguru_keys = marktguru_keys
            log.info("%s: starting", source.name)
            result = await run_source(source, store, ctx, on_progress)
            log.info("%s: %s, %d records, %d requests", source.name, result.status, result.records, result.requests)
            return result

    try:
        return list(await asyncio.gather(*(run_one(source) for source in sources)))
    finally:
        if own_http:
            await http.close()
