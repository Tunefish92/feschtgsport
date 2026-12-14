"""Command line: `python -m feschtgsport <command>`."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from feschtgsport import heisse_preise, sources
from feschtgsport.collector import collect
from feschtgsport.http import Http
from feschtgsport.sources import Context
from feschtgsport.storage import Store, default_path


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def cmd_sources(args) -> int:
    rows = [(s.kind, s.name, s.status, s.endpoint, s.description) for s in sources.ALL]
    for kind in ("catalog", "offers", "leaflets"):
        print(
            {
                "catalog": "\nCatalogue (assortment with today's price)",
                "offers": "\nPromotions from the chains' APIs",
                "leaflets": "\nLeaflets (Flugblätter / Aktionsblätter)",
            }[kind]
        )
        for k, name, status, endpoint, desc in rows:
            if k == kind:
                flag = "" if status == "stable" else "  [experimental]"
                print(f"  {name:<21} {desc}{flag}\n  {'':<21} ↳ {endpoint}")
    return 0


def _select(args) -> list:
    names = args.names or None
    kinds = [args.kind] if getattr(args, "kind", None) else None
    try:
        return sources.select(names, kinds, include_experimental=not getattr(args, "stable_only", False))
    except KeyError as exc:
        sys.exit(str(exc))


def cmd_collect(args) -> int:
    chosen = _select(args)
    if not chosen:
        print("no source selected", file=sys.stderr)
        return 2
    with Store(args.db) as store:
        results = asyncio.run(
            collect(chosen, store, plz=args.plz, limit=args.limit, terms=args.term, parallel=args.parallel)
        )
        bad = 0
        for r in results:
            detail = f"{r.products} products, {r.offers} offers, {r.leaflets} leaflets, ~{r.requests} requests"
            print(f"{r.status:>6}  {r.source:<21} {detail}" + (f"\n        {r.error}" if r.error else ""))
            bad += r.status == "error"
    return 1 if bad == len(results) else 0


def cmd_try(args) -> int:
    """Fetch from one source and print the records, without storing anything."""
    src = sources.get(args.source)

    async def go():
        async with Http() as http:
            ctx = Context(http=http, limit=args.limit, terms=args.term or [])
            if args.plz:
                ctx.plz = args.plz
            n = 0
            async for rec in src.fetch(ctx):
                print(_json({"type": type(rec).__name__, **rec.as_dict(raw=args.raw)}))
                n += 1
            print(f"# {n} records, {http.requests} requests", file=sys.stderr)

    asyncio.run(go())
    return 0


def cmd_live(args) -> int:
    src = sources.get(args.source)
    if not hasattr(src, "search") or src.kind != "catalog":
        sys.exit(f"{args.source} has no live search")

    async def go():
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
    with Store(args.db) as store:
        for r in store.history(args.chain, args.id):
            extra = f"  was {r['regular_price']:.2f}" if r["regular_price"] else ""
            extra += f"  jö/Plus {r['loyalty_price']:.2f}" if r["loyalty_price"] else ""
            print(f"{r['date']}  {r['price'] or 0:>7.2f} €{extra}{'  promo' if r['on_promotion'] else ''}")
    return 0


def cmd_offers(args) -> int:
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
    with Store(args.db) as store:
        for leaflet in store.current_leaflets(args.chain):
            print(
                f"{leaflet['chain']:<7} {leaflet['valid_from'] or '?'} – "
                f"{leaflet['valid_to'] or '?'}  {leaflet['title']}  {leaflet['url'] or ''}"
            )
    return 0


def cmd_status(args) -> int:
    with Store(args.db) as store:
        for r in store.last_runs():
            print(
                f"{r['source']:<17} {r['status'] or '':<8} {r['records'] or 0:>7} records  "
                f"{r['started']}  {r['error'] or ''}"
            )
    return 0


def cmd_import(args) -> int:
    with Store(args.db) as store:
        path = args.file
        if not path:
            target = Path(os.path.dirname(args.db or default_path()) or ".") / "heisse-preise-latest-canonical.json"
            print(f"downloading {heisse_preise.URL} -> {target} ...")

            async def go():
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
    hour, minute = (int(x) for x in args.at.split(":"))
    if args.now:
        cmd_collect(args)
    while True:
        now = datetime.now()
        nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        logging.info("next collection at %s", nxt.isoformat(timespec="minutes"))
        time.sleep((nxt - now).total_seconds())
        cmd_collect(args)


def cmd_serve(args) -> int:
    import uvicorn

    from feschtgsport.web.app import create_app

    uvicorn.run(create_app(args.db), host=args.host, port=args.port, log_level="info", proxy_headers=True)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="feschtgsport", description="Collect Austrian supermarket prices, offers and leaflets."
    )
    p.add_argument("--db", default=None, help="SQLite file (default $FESCHTGSPORT_DB or data/feschtgsport.db)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("sources", help="list all sources").set_defaults(fn=cmd_sources)

    def collect_args(sp):
        sp.add_argument("names", nargs="*", help="sources to run (default: all)")
        sp.add_argument("--kind", choices=["catalog", "offers", "leaflets"])
        sp.add_argument("--plz", default=None, help="postcode for regional leaflets and offers")
        sp.add_argument("--limit", type=int, default=None, help="stop each source after N records")
        sp.add_argument("--term", action="append", help="extra search term (marktguru, lidl, gurkerl)")
        sp.add_argument("--parallel", type=int, default=4)
        sp.add_argument("--stable-only", action="store_true", help="skip experimental sources")

    sp = sub.add_parser("collect", help="run sources and store the results")
    collect_args(sp)
    sp.set_defaults(fn=cmd_collect)

    sp = sub.add_parser("schedule", help="collect every day at a fixed time (for Docker)")
    collect_args(sp)
    sp.add_argument("--at", default=os.environ.get("FESCHTGSPORT_AT", "06:15"))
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

    sp = sub.add_parser("serve", help="the web view: leaflets to flip through, offers to search")
    sp.add_argument("--host", default=os.environ.get("FESCHTGSPORT_HOST", "0.0.0.0"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("FESCHTGSPORT_PORT", "8080")))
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
