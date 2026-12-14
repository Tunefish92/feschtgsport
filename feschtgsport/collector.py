"""Runs sources and stores what they return. Each source runs on its own,
so one broken API is logged and the rest carry on."""

from __future__ import annotations

import asyncio
import logging
import traceback
from dataclasses import dataclass
from typing import Optional

from feschtgsport.http import Http
from feschtgsport.models import Leaflet, Offer, Product
from feschtgsport.sources import Context, Source
from feschtgsport.storage import Store

log = logging.getLogger(__name__)

BATCH = 500


@dataclass
class RunResult:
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
        return self.products + self.offers + self.leaflets


async def run_source(source: Source, store: Store, ctx: Context) -> RunResult:
    result = RunResult(source.name, source.kind, "ok")
    run_id = store.start_run(source.name, source.kind)
    before = ctx.http.requests
    batch: list = []

    def flush() -> None:
        products = [r for r in batch if isinstance(r, Product)]
        offers = [r for r in batch if isinstance(r, Offer)]
        leaflets = [r for r in batch if isinstance(r, Leaflet)]
        result.products += store.save_products(products) if products else 0
        result.offers += store.save_offers(offers) if offers else 0
        result.leaflets += store.save_leaflets(leaflets) if leaflets else 0
        batch.clear()

    try:
        async for record in source.fetch(ctx):
            batch.append(record)
            if len(batch) >= BATCH:
                flush()
        flush()
        if result.records == 0:
            result.status = "empty"
    except Exception as exc:  # one source failing must not stop the others
        flush()
        result.status = "error"
        result.error = f"{type(exc).__name__}: {exc}"
        log.warning("%s failed after %d records: %s", source.name, result.records, result.error)
        log.debug("%s", traceback.format_exc())
    result.requests = ctx.http.requests - before
    store.finish_run(run_id, result.status, result.records, result.requests, result.error)
    return result


async def collect(
    sources: list[Source],
    store: Store,
    *,
    plz: Optional[str] = None,
    limit: Optional[int] = None,
    terms: Optional[list[str]] = None,
    parallel: int = 4,
    http: Optional[Http] = None,
) -> list[RunResult]:
    """Collect source results with bounded concurrency and isolated failures."""
    if parallel < 1:
        raise ValueError("parallel must be at least 1")
    own_http = http is None
    http = http or Http()
    sem = asyncio.Semaphore(parallel)
    try:

        async def one(src: Source) -> RunResult:
            async with sem:
                ctx = Context(http=http, limit=limit, terms=list(terms or []))
                if plz:
                    ctx.plz = plz
                log.info("%s: starting", src.name)
                res = await run_source(src, store, ctx)
                log.info("%s: %s, %d records, %d requests", src.name, res.status, res.records, res.requests)
                return res

        return list(await asyncio.gather(*(one(s) for s in sources)))
    finally:
        if own_http:
            await http.close()
