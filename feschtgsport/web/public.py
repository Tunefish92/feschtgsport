"""The open endpoints: leaflets, offers, articles with their price history, and pictures."""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response

from feschtgsport import __version__, compare
from feschtgsport.storage import BELIEVABLE_DISCOUNT, Store
from feschtgsport.web import schemas
from feschtgsport.web.deps import StoreDep
from feschtgsport.web.media import page_images
from feschtgsport.web.names import REGION_NAMES, chain_name, display_title

router = APIRouter(prefix="/api")

ChainQuery = Query(default=None, max_length=40, description="Only this chain, e.g. billa")
TextQuery = Query(default="", max_length=100, description="Every word must occur")


def _flat(row: sqlite3.Row) -> dict:
    """A database row with the chain's readable name."""
    return {**dict(row), "chain_name": chain_name(row["chain"])}


def _chain_counts(counts: dict[str, int]) -> list[schemas.ChainCount]:
    """The filter entries, sorted by name."""
    entries = [schemas.ChainCount(chain=chain, name=chain_name(chain), count=count) for chain, count in counts.items()]
    return sorted(entries, key=lambda entry: entry.name.casefold())


def _total(counts: dict[str, int], chain: Optional[str]) -> int:
    """The number of results with the chain filter applied."""
    return counts.get(chain, 0) if chain else sum(counts.values())


@router.get("/health", tags=["status"])
def health(store: Store = StoreDep) -> dict:
    """Answers when the app and its database work; Docker's health check asks here."""
    store.db.execute("SELECT 1")
    return {"status": "ok"}


@router.get("/status", tags=["status"])
def status(request: Request, store: Store = StoreDep) -> schemas.Status:
    """How much data there is and how fresh it is."""
    finished = [run["finished"] for run in store.last_runs() if run["status"] == "ok" and run["finished"]]
    totals = store.totals()
    return schemas.Status(
        version=__version__,
        last_collected=max(finished, default=None),
        collecting=request.app.state.runner.running,
        products=totals["products"],
        offers=totals["offers"],
        leaflets=totals["leaflets"],
    )


@router.get("/dashboard", tags=["status"])
def dashboard(store: Store = StoreDep) -> schemas.Dashboard:
    """The start page in one answer: best offers, price changes, and how much each chain has."""
    today = date.today()
    products, offers = store.count_products(day=today), store.count_offers(day=today)
    leaflets = Counter(row["chain"] for row in store.current_leaflets(day=today))
    chains = [
        schemas.ChainOverview(
            chain=chain,
            name=chain_name(chain),
            products=products.get(chain, 0),
            offers=offers.get(chain, 0),
            leaflets=leaflets[chain],
        )
        for chain in {*products, *offers, *leaflets}
    ]
    chains.sort(key=lambda entry: (-entry.offers, -entry.products, entry.name.casefold()))
    changes = [schemas.PriceChange(**_flat(row)) for row in store.price_changes(today)]
    drops = [change for change in changes if change.price < change.old_price]
    believable = [change for change in drops if change.price >= (1 - BELIEVABLE_DISCOUNT) * change.old_price]
    return schemas.Dashboard(
        chains=chains,
        deals=[schemas.Offer(**_flat(row)) for row in store.best_offers(today)],
        ending=[
            schemas.Offer(**_flat(row))
            for row in store.best_offers(today, ending_by=today + timedelta(days=1), per_chain=3, limit=6)
        ],
        cheaper=believable[:6],
        drops=len(drops),
        rises=len(changes) - len(drops),
    )


def _leaflet(row: sqlite3.Row, today: date, offers: int) -> dict:
    """The fields of a leaflet that both the overview and the detail show."""
    images = page_images(row)
    has_cover = bool(images or row["cover"] or row["pdf_url"])
    return {
        **dict(row),
        "chain_name": chain_name(row["chain"]),
        "title": display_title(row["title"], row["chain"]),
        "upcoming": bool(row["valid_from"] and row["valid_from"] > today.isoformat()),
        "is_new": row["first_seen"] >= (today - timedelta(days=1)).isoformat(),
        "region": REGION_NAMES.get(row["region"] or "", row["region"]),
        "pages": len(images) or row["pages"],
        "offers": offers,
        "cover": f"/api/cover/{row['source']}/{row['id']}" if has_cover else None,
        "readable": bool(images or row["pdf_url"]),
    }


@router.get("/leaflets", tags=["leaflets"])
def leaflets(chain: Optional[str] = ChainQuery, store: Store = StoreDep) -> schemas.LeafletList:
    """Leaflets valid today or later, the running ones first."""
    today = date.today()
    counts = store.leaflet_offer_counts()
    found = [
        schemas.LeafletSummary(**_leaflet(row, today, counts.get((row["source"], row["id"]), 0)))
        for row in store.current_leaflets(chain, today)
    ]
    found.sort(key=lambda leaflet: (leaflet.upcoming, leaflet.chain_name.casefold(), leaflet.valid_from or ""))
    return schemas.LeafletList(today=today.isoformat(), leaflets=found)


def _stored_leaflet(store: Store, source: str, leaflet_id: str) -> sqlite3.Row:
    """The leaflet, or a 404."""
    row = store.leaflet(source, leaflet_id)
    if not row:
        raise HTTPException(404, "leaflet_not_found")
    return row


@router.get("/leaflets/{source}/{leaflet_id}", tags=["leaflets"])
def leaflet(source: str, leaflet_id: str, store: Store = StoreDep) -> schemas.LeafletDetail:
    """One leaflet with its page pictures. Pictures that need a fresh signature go through this server."""
    from feschtgsport.sources import ipaper

    row = _stored_leaflet(store, source, leaflet_id)
    images = [
        f"/api/page/{source}/{leaflet_id}/{number}" if ipaper.is_image(url) else url
        for number, url in enumerate(page_images(row))
    ]
    offers = store.leaflet_offer_counts().get((source, leaflet_id), 0)
    pdf_address = f"/api/pdf/{source}/{leaflet_id}" if row["pdf_url"] else None
    return schemas.LeafletDetail(**{**_leaflet(row, date.today(), offers), "page_images": images, "pdf": pdf_address})


@router.get("/leaflets/{source}/{leaflet_id}/offers", tags=["leaflets"])
def leaflet_offers(source: str, leaflet_id: str, store: Store = StoreDep) -> list[schemas.Offer]:
    """The products printed in a leaflet, for chains that list them."""
    return [schemas.Offer(**_flat(row)) for row in store.leaflet_offers(source, leaflet_id)]


@router.get("/offers", tags=["offers"])
def offers(
    q: str = TextQuery,
    chain: Optional[str] = ChainQuery,
    sort: Literal["relevance", "discount", "unit_price", "price", "ending"] = "relevance",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    store: Store = StoreDep,
) -> schemas.OfferPage:
    """Promotions that run now or start within a week."""
    counts = store.count_offers(q)
    rows = store.current_offers(q, chain, limit=limit, offset=offset, sort=sort)
    return schemas.OfferPage(
        total=_total(counts, chain), chains=_chain_counts(counts), items=[schemas.Offer(**_flat(row)) for row in rows]
    )


@router.get("/products", tags=["products"])
def products(
    q: str = TextQuery,
    chain: Optional[str] = ChainQuery,
    sort: Literal["relevance", "discount", "unit_price", "price", "name"] = "relevance",
    old: bool = Query(default=False, description="Also articles no chain has listed for two weeks"),
    promotion: Optional[bool] = Query(
        default=None, description="true: only articles on promotion; false: only those at their normal price"
    ),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    store: Store = StoreDep,
) -> schemas.ProductPage:
    """Articles of every chain with their latest price; with a chain and no text, that chain's whole assortment."""
    day = None if old else date.today()
    counts = store.count_products(q, day, promotion)
    rows = store.search_products(q, chain, limit, offset=offset, sort=sort, day=day, promotion=promotion)
    return schemas.ProductPage(
        total=_total(counts, chain), chains=_chain_counts(counts), items=[schemas.Product(**_flat(row)) for row in rows]
    )


@router.get("/products/{chain}/{product_id:path}", tags=["products"])
def product(chain: str, product_id: str, store: Store = StoreDep) -> schemas.ProductDetail:
    """One article, every change of its price, and the same article at other chains."""
    row = store.product(chain, product_id)
    if not row:
        raise HTTPException(404, "product_not_found")
    return schemas.ProductDetail(
        product=schemas.Product(**_flat(row)),
        history=[schemas.PricePoint(**dict(point)) for point in store.history(chain, product_id)],
        elsewhere=[schemas.Product(**_flat(other)) for other in store.same_article(row)],
        compare=[
            schemas.ComparedProduct(**_flat(match.row), match=match.kind) for match in compare.other_chains(store, row)
        ],
    )


def _amount(quantity: float, unit: str) -> str:
    """0.25 kg -> "250 g", 1.5 l -> "1,5 l", 10 stk -> "10 Stück"."""
    if unit == "stk":
        return f"{quantity:g} Stück"
    if quantity < 1:
        return f"{quantity * 1000:g} {'g' if unit == 'kg' else 'ml'}"
    return f"{quantity:g} {unit}".replace(".", ",")


@router.get("/basket", tags=["products"])
def basket(store: Store = StoreDep) -> schemas.Basket:
    """Everyday goods at every chain: the cheapest article per kg, l or piece, priced for one shopping basket.
    The totals compare chains on the lines they all sell."""
    today = date.today()
    lines: list[schemas.BasketLine] = []
    found: dict[str, list[tuple[int, float, float]]] = {}
    for number, item in enumerate(compare.BASKET):
        prices = []
        for chain, row in compare.basket_line(store, item, today).items():
            cost, regular_cost = compare.costs(row, item.quantity)
            prices.append(
                schemas.BasketPrice(
                    chain=chain, product=schemas.Product(**_flat(row)), cost=cost, regular_cost=regular_cost
                )
            )
            found.setdefault(chain, []).append((number, cost, regular_cost))
        prices.sort(key=lambda price: (price.cost, price.chain))
        lines.append(schemas.BasketLine(label=item.label, size_text=_amount(item.quantity, item.unit), prices=prices))

    # chains that sell at least half of it are compared on the lines they all have
    full = [chain for chain, costs in found.items() if len(costs) * 2 >= len(compare.BASKET)]
    shared = set.intersection(*({number for number, _, _ in found[chain]} for chain in full)) if full else set()
    totals = [
        schemas.BasketTotal(
            chain=chain,
            name=chain_name(chain),
            found=len(costs),
            total=round(sum(cost for _, cost, _ in costs), 2),
            regular_total=round(sum(regular for _, _, regular in costs), 2),
            shared_total=round(sum(cost for number, cost, _ in costs if number in shared), 2)
            if chain in full
            else None,
        )
        for chain, costs in found.items()
    ]
    totals.sort(key=lambda total: (total.shared_total is None, total.shared_total or 0, -total.found, total.name))
    return schemas.Basket(lines=lines, chains=totals, shared=len(shared))


@router.get("/cover/{source}/{leaflet_id}", tags=["pictures"], response_class=Response)
async def cover(request: Request, source: str, leaflet_id: str, store: Store = StoreDep) -> Response:
    """A small picture of the leaflet's first page."""
    return await request.app.state.media.cover(_stored_leaflet(store, source, leaflet_id))


@router.get("/page/{source}/{leaflet_id}/{number}", tags=["pictures"], response_class=Response)
async def page(request: Request, source: str, leaflet_id: str, number: int, store: Store = StoreDep) -> Response:
    """One page picture through this server, counted from 0."""
    row = _stored_leaflet(store, source, leaflet_id)
    images = page_images(row)
    if not 0 <= number < len(images):
        raise HTTPException(404, "page_not_found")
    return await request.app.state.media.relay(row, images[number], "image/", 7 * 86400)


@router.get("/pdf/{source}/{leaflet_id}", tags=["pictures"], response_class=Response)
async def pdf(request: Request, source: str, leaflet_id: str, store: Store = StoreDep) -> Response:
    """The leaflet's PDF through this server."""
    row = _stored_leaflet(store, source, leaflet_id)
    if not row["pdf_url"]:
        raise HTTPException(404, "no_pdf")
    return await request.app.state.media.relay(
        row, row["pdf_url"], "application/pdf", 86400, request.headers.get("range")
    )
