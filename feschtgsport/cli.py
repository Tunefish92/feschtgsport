"""Command line: `python -m feschtgsport <command>`."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import NoReturn

from feschtgsport import heisse_preise, settings, sources
from feschtgsport.collector import collect
from feschtgsport.http import Http, SourceError
from feschtgsport.sources import Context
from feschtgsport.storage import Store, default_path


def _json(obj) -> str:
    """Readable JSON for the terminal, umlauts and all."""
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def _fail(message: str) -> NoReturn:
    """Ends the command with one clear line instead of a traceback."""
    print(message, file=sys.stderr)
    sys.exit(2)


KIND_TITLES = {
    "catalog": "Catalogue (assortment with today's price)",
    "offers": "Promotions from the chains' APIs",
    "leaflets": "Leaflets (Flugblätter / Aktionsblätter)",
}


def cmd_sources(args) -> int:
    """Lists every source with its endpoint, grouped by kind."""
    for kind, title in KIND_TITLES.items():
        print(f"\n{title}")
        for source in sources.ALL:
            if source.kind != kind:
                continue
            flag = "" if source.status == "stable" else f"  [{source.status}]"
            print(f"  {source.name:<21} {source.description}{flag}\n  {'':<21} ↳ {source.endpoint}")
    return 0


def _source(name: str) -> sources.Source:
    """The named source; an unknown name ends the command with the list of known ones."""
    try:
        return sources.get(name)
    except KeyError as exc:
        _fail(str(exc.args[0]))


def _select(args) -> list[sources.Source]:
    """The sources a collection should run, from names, --kind and --stable-only."""
    try:
        return sources.select(
            args.names or None, [args.kind] if args.kind else None, include_experimental=not args.stable_only
        )
    except KeyError as exc:
        _fail(str(exc.args[0]))


def cmd_collect(args) -> int:
    """Runs the chosen sources and stores the results. Fails only when every source failed."""
    chosen = _select(args)
    if not chosen:
        _fail("no source selected")
    with Store(args.db) as store:
        current = settings.load(store)
        options = current.source_options()
        options["plz"] = args.plz or options["plz"]
        options["terms"] = [*(args.term or []), *options["terms"]]
        results = asyncio.run(
            collect(chosen, store, limit=args.limit, parallel=args.parallel or current.parallel, **options)
        )
    for result in results:
        detail = f"{result.products} products, {result.offers} offers, {result.leaflets} leaflets"
        print(f"{result.status:>6}  {result.source:<21} {detail}, {result.requests} requests")
        if result.error:
            print(f"        {result.error}")
    return 1 if all(result.status == "error" for result in results) else 0


def cmd_try(args) -> int:
    """Fetch from one source and print the records, without storing anything."""
    source = _source(args.source)

    async def go() -> None:
        """One source, one client, a few records."""
        async with Http() as http:
            ctx = Context(http=http, limit=args.limit, terms=args.term or [])
            if args.plz:
                ctx.plz = args.plz
            count = 0
            async for record in source.fetch(ctx):
                print(_json({"type": type(record).__name__, **record.as_dict(raw=args.raw)}))
                count += 1
            print(f"# {count} records, {http.requests} requests", file=sys.stderr)

    try:
        asyncio.run(go())
    except SourceError as exc:
        _fail(f"{source.name}: {exc}")
    return 0


def cmd_live(args) -> int:
    """Searches one chain's API directly, without the database."""
    src = _source(args.source)
    if src.kind != "catalog":
        _fail(f"{args.source} has no live search")

    async def go() -> None:
        """One search request and its results as lines."""
        async with Http() as http:
            for p in await src.search(Context(http=http), args.query, args.limit):
                promo = f"  was {p.regular_price:.2f}" if p.regular_price else ""
                unit = f"  ({p.unit_price:.2f} €/{p.unit})" if p.unit_price and p.unit else ""
                print(
                    f"{p.price or 0:>7.2f} €{promo}{unit}  {p.brand + ' ' if p.brand else ''}{p.name}"
                    f"  [{p.size_text or ''}]  {p.chain}:{p.id}"
                )

    asyncio.run(go())
    return 0


def cmd_search(args) -> int:
    """Searches the stored articles and the current promotions."""
    with Store(args.db) as store:
        for r in store.search_products(args.text, args.chain, args.limit):
            unit = f" ({r['unit_price']:.2f} €/{r['unit']})" if r["unit_price"] and r["unit"] else ""
            promo = " PROMO" if r["on_promotion"] else ""
            print(
                f"{r['price'] or 0:>7.2f} €{unit}{promo}  {r['chain']:<7} {r['name']}  [{r['size_text'] or ''}]"
                f"  id={r['id']}  last seen {r['last_seen']}"
            )
        print("\nCurrent offers:")
        for o in store.current_offers(args.text, args.chain, limit=args.limit):
            valid = f"{o['valid_from'] or '?'} – {o['valid_to'] or 'while stocks last'}"
            print(f"{o['price'] or 0:>7.2f} €  {o['chain']:<9} {o['title']}  ({valid}, {o['source']})")
    return 0


def cmd_history(args) -> int:
    """Prints every price change of one article."""
    with Store(args.db) as store:
        for r in store.history(args.chain, args.id):
            extra = f"  was {r['regular_price']:.2f}" if r["regular_price"] else ""
            extra += f"  jö/Plus {r['loyalty_price']:.2f}" if r["loyalty_price"] else ""
            print(f"{r['date']}  {r['price'] or 0:>7.2f} €{extra}{'  promo' if r['on_promotion'] else ''}")
    return 0


def cmd_offers(args) -> int:
    """Lists promotions that run now or start within a week."""
    with Store(args.db) as store:
        rows = store.current_offers(args.query, args.chain, limit=args.limit)
        for o in rows:
            old = f" was {o['regular_price']:.2f}" if o["regular_price"] else ""
            print(
                f"{o['price'] or 0:>7.2f} €{old}  {o['chain']:<9} {o['title']}  "
                f"{o['valid_from'] or '?'} – {o['valid_to'] or '…'}  [{o['source']}]"
            )
    return 0


def cmd_leaflets(args) -> int:
    """Lists the leaflets that are valid now or later."""
    with Store(args.db) as store:
        for leaflet in store.current_leaflets(args.chain):
            print(
                f"{leaflet['chain']:<7} {leaflet['valid_from'] or '?'} – "
                f"{leaflet['valid_to'] or '?'}  {leaflet['title']}  {leaflet['url'] or ''}"
            )
    return 0


def cmd_status(args) -> int:
    """Shows the latest run of every source."""
    with Store(args.db) as store:
        for r in store.last_runs():
            print(
                f"{r['source']:<21} {r['status'] or '':<9} {r['records'] or 0:>7} records  "
                f"{r['started']}  {r['error'] or ''}"
            )
    return 0


def cmd_import(args) -> int:
    """Imports the price history of heisse-preise.io, from a file or a fresh download."""
    with Store(args.db) as store:
        path = args.file
        if not path:
            target = Path(os.path.dirname(args.db or default_path()) or ".") / "heisse-preise-latest-canonical.json"
            print(f"downloading {heisse_preise.URL} -> {target} ...")

            async def go() -> None:
                """The download alone; the import itself needs no network."""
                async with Http() as http:
                    await heisse_preise.download(http, target)

            asyncio.run(go())
            path = str(target)
        counts = heisse_preise.import_file(store, path, set(args.chain) if args.chain else None)
        for chain, n in sorted(counts.items()):
            print(f"{chain:<9} {n:>7} products with price history imported")
    return 0


def cmd_schedule(args) -> int:
    """Run `collect` every day at --at (local time) forever: the Docker entry point."""
    if args.now:
        _collect_safely(args)
    while True:
        now = datetime.now()
        moment = settings.Schedule(times=[args.at]).next_run(now)
        logging.info("next collection at %s", moment.isoformat(timespec="minutes"))
        time.sleep((moment - now).total_seconds())
        _collect_safely(args)


def _collect_safely(args) -> None:
    """Collects and only logs what goes wrong. If the process ended instead, Docker
    would restart it and --now would ask every chain again, over and over."""
    try:
        cmd_collect(args)
    except Exception:
        logging.exception("the collection failed, trying again at the next planned time")


def cmd_serve(args) -> int:
    """Starts the web view, its API and the daily collection."""
    import uvicorn

    from feschtgsport.web.app import create_app

    app = create_app(args.db, collect_daily=not args.no_schedule)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info", proxy_headers=True)
    return 0


def _positive(text: str) -> int:
    """A whole number from 1 up, for argparse."""
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _clock_time(text: str) -> str:
    """A time of day such as 06:15, for argparse."""
    try:
        datetime.strptime(text, "%H:%M")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a time like 06:15") from None
    return text


def main(argv=None) -> int:
    """Parses the command line and runs the command; the result is the exit code."""
    p = argparse.ArgumentParser(
        prog="feschtgsport", description="Collect Austrian supermarket prices, offers and leaflets."
    )
    p.add_argument("--db", default=None, help="SQLite file (default $FESCHTGSPORT_DB or data/feschtgsport.db)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sources", help="list all sources").set_defaults(fn=cmd_sources)

    def collect_args(sp: argparse.ArgumentParser) -> None:
        """The options collect and schedule share."""
        sp.add_argument("names", nargs="*", help="sources to run (default: all)")
        sp.add_argument("--kind", choices=["catalog", "offers", "leaflets"])
        sp.add_argument("--plz", default=None, help="postcode for regional leaflets and offers")
        sp.add_argument("--limit", type=int, default=None, help="stop each source after N records")
        sp.add_argument("--term", action="append", help="extra search term (marktguru, lidl, gurkerl)")
        sp.add_argument("--parallel", type=_positive, default=None, help="sources at the same time")
        sp.add_argument("--stable-only", action="store_true", help="skip experimental sources")

    sp = sub.add_parser("collect", help="run sources and store the results")
    collect_args(sp)
    sp.set_defaults(fn=cmd_collect)

    sp = sub.add_parser("schedule", help="collect every day at a fixed time, without the web view")
    collect_args(sp)
    sp.add_argument("--at", type=_clock_time, default=os.environ.get("FESCHTGSPORT_AT", "06:15"))
    sp.add_argument("--now", action="store_true", help="also collect once right away")
    sp.set_defaults(fn=cmd_schedule)

    sp = sub.add_parser("try", help="print what one source returns, without storing")
    sp.add_argument("source")
    sp.add_argument("--limit", type=int, default=5)
    sp.add_argument("--plz", default=None)
    sp.add_argument("--term", action="append")
    sp.add_argument("--raw", action="store_true", help="include the raw API record")
    sp.set_defaults(fn=cmd_try)

    sp = sub.add_parser("live", help="search one chain's API directly")
    sp.add_argument("source")
    sp.add_argument("query")
    sp.add_argument("--limit", type=int, default=20)
    sp.set_defaults(fn=cmd_live)

    sp = sub.add_parser("search", help="search stored products and current offers")
    sp.add_argument("text")
    sp.add_argument("--chain")
    sp.add_argument("--limit", type=int, default=30)
    sp.set_defaults(fn=cmd_search)

    sp = sub.add_parser("history", help="price history of one product")
    sp.add_argument("chain")
    sp.add_argument("id")
    sp.set_defaults(fn=cmd_history)

    sp = sub.add_parser("offers", help="current and upcoming offers")
    sp.add_argument("query", nargs="?")
    sp.add_argument("--chain")
    sp.add_argument("--limit", type=int, default=100)
    sp.set_defaults(fn=cmd_offers)

    sp = sub.add_parser("leaflets", help="current leaflets")
    sp.add_argument("--chain")
    sp.set_defaults(fn=cmd_leaflets)

    sub.add_parser("status", help="last run of every source").set_defaults(fn=cmd_status)

    sp = sub.add_parser("serve", help="the web view with its admin page, and the daily collection")
    sp.add_argument("--host", default=os.environ.get("FESCHTGSPORT_HOST", "0.0.0.0"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("FESCHTGSPORT_PORT", "8080")))
    sp.add_argument("--no-schedule", action="store_true", help="never collect by itself, only serve")
    sp.set_defaults(fn=cmd_serve)

    sp = sub.add_parser("import-heisse-preise", help="import the heisse-preise.io price history")
    sp.add_argument("file", nargs="?", help="local latest-canonical.json (downloaded when omitted)")
    sp.add_argument("--chain", action="append")
    sp.set_defaults(fn=cmd_import)

    args = p.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
