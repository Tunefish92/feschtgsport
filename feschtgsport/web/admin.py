"""The endpoints behind the admin page: everything the command line can do."""

from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response

from feschtgsport import settings, sources
from feschtgsport.http import SourceError
from feschtgsport.runner import Busy
from feschtgsport.sources import Context
from feschtgsport.storage import Store
from feschtgsport.web import schemas
from feschtgsport.web.auth import COOKIE, require_header
from feschtgsport.web.deps import AdminDep, StoreDep
from feschtgsport.web.names import chain_name

session_router = APIRouter(prefix="/api/admin", tags=["admin: login"])
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[AdminDep])


@session_router.get("/session")
def session(request: Request) -> schemas.Session:
    """Whether there is an admin password, and whether this browser is signed in."""
    auth = request.app.state.auth
    return schemas.Session(enabled=auth.enabled, signed_in=auth.signed_in(request))


@session_router.post("/login")
def login(body: schemas.Login, request: Request, response: Response) -> schemas.Session:
    """Signs this browser in for 30 days."""
    require_header(request)
    request.app.state.auth.sign_in(body.password, request, response)
    return schemas.Session(enabled=True, signed_in=True)


@session_router.post("/logout")
def logout(request: Request, response: Response) -> schemas.Session:
    """Signs this browser out."""
    require_header(request)
    response.delete_cookie(COOKIE, path="/api")
    return schemas.Session(enabled=request.app.state.auth.enabled, signed_in=False)


@router.get("/sources")
def list_sources(store: Store = StoreDep) -> list[schemas.SourceInfo]:
    """Every source with its last run and whether the schedules use it."""
    last = {row["source"]: schemas.Run(**dict(row)) for row in store.last_runs()}
    disabled = settings.load(store).disabled_sources
    return [
        schemas.SourceInfo(
            name=source.name,
            chain=source.chain,
            chain_name=chain_name(source.chain),
            kind=source.kind,
            experimental=source.status != "stable",
            description=source.description,
            endpoint=source.endpoint,
            enabled=source.name not in disabled,
            last_run=last.get(source.name),
        )
        for source in sources.ALL
    ]


@router.get("/runs")
def runs(
    source: Optional[str] = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=500),
    store: Store = StoreDep,
) -> list[schemas.Run]:
    """The run log, newest first."""
    return [schemas.Run(**dict(row)) for row in store.runs(source, limit)]


def _job_state(request: Request) -> schemas.JobState:
    """The runner's state as the API sends it."""
    runner = request.app.state.runner
    running = runner.snapshot()
    planned = sorted(runner.next_runs.items(), key=lambda entry: entry[1])
    return schemas.JobState(
        job=schemas.Job(**running) if running else None,
        next_runs=[
            schemas.NextRun(kind=kind, at=moment.astimezone().isoformat(timespec="minutes")) for kind, moment in planned
        ],
    )


@router.get("/job")
def job(request: Request) -> schemas.JobState:
    """The running or last collection or import, with the progress of every source."""
    return _job_state(request)


@router.post("/job/collect", status_code=202)
def start_collection(body: schemas.CollectRequest, request: Request, store: Store = StoreDep) -> schemas.JobState:
    """Starts a collection in the background. 409 when a job is already running."""
    try:
        chosen = sources.select(body.sources or None, [body.kind] if body.kind else None)
    except KeyError as exc:
        raise HTTPException(422, "unknown_source") from exc
    if not body.sources:
        disabled = settings.load(store).disabled_sources
        chosen = [source for source in chosen if source.name not in disabled]
    if not chosen:
        raise HTTPException(422, "no_source_selected")
    try:
        request.app.state.runner.start_collection(chosen, limit=body.limit)
    except Busy as exc:
        raise HTTPException(409, "job_running") from exc
    return _job_state(request)


@router.post("/job/import", status_code=202)
def start_import(request: Request) -> schemas.JobState:
    """Downloads the price history of heisse-preise.io (a few hundred MB) and imports it."""
    try:
        request.app.state.runner.start_import()
    except Busy as exc:
        raise HTTPException(409, "job_running") from exc
    return _job_state(request)


@router.post("/job/stop")
def stop_job(request: Request) -> schemas.JobState:
    """Stops the running job. What it has stored stays."""
    request.app.state.runner.stop()
    return _job_state(request)


@router.post("/try")
async def try_source(body: schemas.TryRequest, request: Request, store: Store = StoreDep) -> schemas.TryResult:
    """Asks a source for a few records without storing them. An error of the source is part of the answer."""
    source = _known_source(body.source)
    current = settings.load(store)
    records: list[dict] = []
    error = None
    async with request.app.state.http_factory() as http:
        ctx = Context(http=http, limit=body.limit, **current.source_options())
        try:
            async for record in source.fetch(ctx):
                records.append({"type": type(record).__name__, **record.as_dict(raw=body.raw)})
                if len(records) >= body.limit:
                    break
        except Exception as exc:  # the point of trying a source is to see how it fails
            error = str(exc) if isinstance(exc, SourceError) else f"{type(exc).__name__}: {exc}"
        return schemas.TryResult(records=records, requests=http.requests, error=error)


@router.get("/live")
async def live_search(
    request: Request,
    source: str = Query(max_length=40),
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    store: Store = StoreDep,
) -> list[schemas.Product]:
    """Searches a chain's shop directly, without the database. 502 when the chain does not answer."""
    catalog = _known_source(source)
    if catalog.kind != "catalog":
        raise HTTPException(422, "no_live_search")
    async with request.app.state.http_factory() as http:
        try:
            found = await catalog.search(Context(http=http, **settings.load(store).source_options()), q, limit)
        except SourceError as exc:
            raise HTTPException(502, f"chain_error: {exc}") from exc
    return [
        schemas.Product(**product.as_dict(), chain_name=chain_name(product.chain), first_seen="", last_seen="")
        for product in found
    ]


def _known_source(name: str) -> sources.Source:
    """The source with this name, or a 422."""
    try:
        return sources.get(name)
    except KeyError as exc:
        raise HTTPException(422, "unknown_source") from exc


@router.get("/settings")
def read_settings(store: Store = StoreDep) -> settings.Settings:
    """The settings in effect."""
    return settings.load(store)


@router.put("/settings")
def write_settings(body: settings.Settings, request: Request, store: Store = StoreDep) -> settings.Settings:
    """Saves the settings. Values that did not change keep following the environment variables."""
    before = settings.load(store)
    changed = {name for name in settings.Settings.model_fields if getattr(body, name) != getattr(before, name)}
    if changed:
        settings.save(store, body, only=changed)
        request.app.state.runner.settings_changed()
    return settings.load(store)


@router.get("/database")
def database(request: Request, store: Store = StoreDep) -> schemas.Database:
    """Where the data lies and how much of it there is."""
    path = request.app.state.db_path
    return schemas.Database(path=path, bytes=os.path.getsize(path), **store.totals())
