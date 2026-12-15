"""SQLite storage. Products keep their current state plus a price history
that only gets a row when something changes (price, regular, loyalty or
promotion flag), so a year of daily runs stays small. Offers and leaflets
are kept with first and last day seen."""

from __future__ import annotations

import json
import os
import sqlite3
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

from feschtgsport.models import Leaflet, Offer, Product

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    chain TEXT NOT NULL, id TEXT NOT NULL,
    name TEXT NOT NULL, brand TEXT, gtin TEXT, size_text TEXT, quantity REAL, unit TEXT,
    category TEXT, bio INTEGER, url TEXT, image TEXT,
    price REAL, regular_price REAL, loyalty_price REAL, unit_price REAL,
    on_promotion INTEGER NOT NULL DEFAULT 0, promotion_text TEXT, promotion_from TEXT, promotion_to TEXT,
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    PRIMARY KEY (chain, id)
);
CREATE INDEX IF NOT EXISTS products_gtin ON products (gtin);
CREATE INDEX IF NOT EXISTS products_name ON products (name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS prices (
    chain TEXT NOT NULL, id TEXT NOT NULL, date TEXT NOT NULL,
    price REAL, regular_price REAL, loyalty_price REAL, unit_price REAL, on_promotion INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chain, id, date)
);

CREATE TABLE IF NOT EXISTS offers (
    source TEXT NOT NULL, id TEXT NOT NULL, chain TEXT NOT NULL,
    title TEXT NOT NULL, brand TEXT, description TEXT,
    price REAL, regular_price REAL, unit_price REAL, unit TEXT, size_text TEXT,
    valid_from TEXT, valid_to TEXT, conditions TEXT, requires_loyalty INTEGER NOT NULL DEFAULT 0,
    product_id TEXT, leaflet_id TEXT, region TEXT, category TEXT, url TEXT, image TEXT,
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    PRIMARY KEY (source, id)
);
CREATE INDEX IF NOT EXISTS offers_chain ON offers (chain, valid_to);

CREATE TABLE IF NOT EXISTS leaflets (
    source TEXT NOT NULL, id TEXT NOT NULL, chain TEXT NOT NULL, title TEXT NOT NULL,
    valid_from TEXT, valid_to TEXT, url TEXT, pdf_url TEXT, pages INTEGER, region TEXT,
    page_images TEXT, cover TEXT,
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
    PRIMARY KEY (source, id)
);

CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, kind TEXT NOT NULL,
    started TEXT NOT NULL, finished TEXT, status TEXT, records INTEGER, requests INTEGER, error TEXT
);
"""

# Run after _migrate, because older databases get these columns there.
INDEXES = """
CREATE INDEX IF NOT EXISTS offers_leaflet ON offers (source, leaflet_id);
CREATE INDEX IF NOT EXISTS runs_source ON runs (source, id);
CREATE INDEX IF NOT EXISTS prices_date ON prices (date);
"""

# Days an article still counts as sold after the last run that saw it. Long
# enough for a source that is broken for a week, short enough to drop old goods.
CURRENT_DAYS = 14

_DISCOUNT = "CASE WHEN regular_price > 0 AND price IS NOT NULL THEN (regular_price - price) / regular_price ELSE 0 END"
PRODUCT_SORTS = {
    "relevance": "",
    "discount": f"{_DISCOUNT} DESC",
    "unit_price": "unit_price IS NULL, unit_price, price",
    "price": "price",
    "name": "name COLLATE NOCASE",
}
OFFER_SORTS = {
    "relevance": "",
    "discount": f"{_DISCOUNT} DESC",
    "unit_price": "unit_price IS NULL, unit_price, price",
    "price": "price IS NULL, price",
    "ending": "valid_to IS NULL, valid_to",
}


# Whether the article of a promotion is stored too, so the page can link to its price history.
_HAS_PRODUCT = "EXISTS (SELECT 1 FROM products p WHERE p.chain = o.chain AND p.id = o.product_id) AS has_product"
BELIEVABLE_DISCOUNT = 0.75  # more than that is clearance stock or a mistake in the chain's data


def default_path() -> str:
    """The database file: $FESCHTGSPORT_DB, else data/ in the current folder."""
    return os.environ.get("FESCHTGSPORT_DB", "data/feschtgsport.db")


def search_text(*parts: Optional[str]) -> str:
    """What a search looks at: all parts in lower case. SQLite's own LIKE folds
    only A-Z, so "ÖSTERREICH" would not be found by "österreich"."""
    return " ".join(part for part in parts if part).casefold()


def _conditions(text: Optional[str], chain: Optional[str]) -> tuple[str, list]:
    """SQL that keeps rows containing every word of the text, from one chain if given."""
    sql, args = "", []
    for word in (text or "").casefold().split():
        escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        sql += " AND search LIKE ? ESCAPE '\\'"
        args.append(f"%{escaped}%")
    if chain:
        sql += " AND chain = ?"
        args.append(chain)
    return sql, args


def _relevance(text: Optional[str]) -> tuple[str, list]:
    """Sorts names that start with the first word up, then names with a word starting
    like it, so "butter" lists butter before buttermilk biscuits and "Teebutter"."""
    words = (text or "").casefold().split()
    if not words:
        return "", []
    first = words[0].replace("%", "").replace("_", "")
    return (
        "CASE WHEN search || ' ' LIKE ? THEN 0 WHEN search || ' ' LIKE ? THEN 1 WHEN search LIKE ? THEN 2 ELSE 3 END",
        [f"{first} %", f"% {first} %", f"% {first}%"],
    )


def _order(*parts: str) -> str:
    """ORDER BY from the parts that are set."""
    return " ORDER BY " + ", ".join(part for part in parts if part)


def _d(value: Optional[date]) -> Optional[str]:
    """A date as SQLite stores it."""
    return value.isoformat() if value else None


def _now() -> str:
    """The current moment in UTC, to the second."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    """One connection to the database. Use it as a with-block; opening it creates or upgrades the file."""

    def __init__(self, path: Optional[str] = None):
        """Opens the database, creating it or bringing an older one up to date."""
        path = path or default_path()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self._migrate()
        self.db.executescript(INDEXES)

    def __enter__(self) -> "Store":
        """Keep store lifetime explicit for CLI and import operations."""
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """Close the SQLite connection after a with-block completes or fails."""
        self.close()

    def _migrate(self) -> None:
        """Columns added after the first release. The search column is filled for the rows already there."""
        with self.db:
            self._add_columns("leaflets", "page_images", "cover")
            if self._add_columns("products", "search"):
                rows = self.db.execute("SELECT chain, id, name, brand, gtin FROM products").fetchall()
                self.db.executemany(
                    "UPDATE products SET search=? WHERE chain=? AND id=?",
                    [(search_text(row["name"], row["brand"], row["gtin"]), row["chain"], row["id"]) for row in rows],
                )
            if self._add_columns("offers", "search"):
                rows = self.db.execute("SELECT source, id, title, brand, description FROM offers").fetchall()
                self.db.executemany(
                    "UPDATE offers SET search=? WHERE source=? AND id=?",
                    [
                        (search_text(row["title"], row["brand"], row["description"]), row["source"], row["id"])
                        for row in rows
                    ],
                )

    def _add_columns(self, table: str, *columns: str) -> bool:
        """Adds the text columns the table does not have yet; True when there were any."""
        have = {row["name"] for row in self.db.execute(f"PRAGMA table_info({table})")}
        missing = [column for column in columns if column not in have]
        for column in missing:
            self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
        return bool(missing)

    def close(self) -> None:
        """Closes the connection; the store can't be used afterwards."""
        self.db.close()

    # ------------------------------------------------------------------
    # writing
    # ------------------------------------------------------------------
    def save_products(self, products: Iterable[Product], day: Optional[date] = None) -> int:
        """Adds or updates articles and, where the price changed, their history."""
        day_s = (day or date.today()).isoformat()
        n = 0
        with self.db:
            for p in products:
                self._price_point(
                    p.chain, p.id, day_s, p.price, p.regular_price, p.loyalty_price, p.unit_price, p.on_promotion
                )
                self.db.execute(
                    """INSERT INTO products (chain, id, name, brand, gtin, size_text, quantity, unit, category, bio,
                           url, image, price, regular_price, loyalty_price, unit_price, on_promotion, promotion_text,
                           promotion_from, promotion_to, first_seen, last_seen, search)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT (chain, id) DO UPDATE SET
                           name=excluded.name, brand=COALESCE(excluded.brand, brand), search=excluded.search,
                           gtin=COALESCE(excluded.gtin, gtin), size_text=COALESCE(excluded.size_text, size_text),
                           quantity=COALESCE(excluded.quantity, quantity), unit=COALESCE(excluded.unit, unit),
                           category=COALESCE(excluded.category, category), bio=COALESCE(excluded.bio, bio),
                           url=COALESCE(excluded.url, url), image=COALESCE(excluded.image, image),
                           price=excluded.price, regular_price=excluded.regular_price,
                           loyalty_price=excluded.loyalty_price, unit_price=excluded.unit_price,
                           on_promotion=excluded.on_promotion, promotion_text=excluded.promotion_text,
                           promotion_from=excluded.promotion_from, promotion_to=excluded.promotion_to,
                           last_seen=MAX(last_seen, excluded.last_seen),
                           first_seen=MIN(first_seen, excluded.first_seen)""",
                    (
                        p.chain,
                        p.id,
                        p.name,
                        p.brand,
                        p.gtin,
                        p.size_text,
                        p.quantity,
                        p.unit,
                        p.category,
                        None if p.bio is None else int(p.bio),
                        p.url,
                        p.image,
                        p.price,
                        p.regular_price,
                        p.loyalty_price,
                        p.unit_price,
                        int(p.on_promotion),
                        p.promotion_text,
                        _d(p.promotion_from),
                        _d(p.promotion_to),
                        day_s,
                        day_s,
                        search_text(p.name, p.brand, p.gtin),
                    ),
                )
                n += 1
        return n

    def _price_point(self, chain, pid, day_s, price, regular, loyalty, unit_price, promo) -> None:
        """Add a history row unless the last known state before `day_s` is the same."""
        last = self.db.execute(
            "SELECT price, regular_price, loyalty_price, on_promotion FROM prices "
            "WHERE chain=? AND id=? AND date<=? ORDER BY date DESC LIMIT 1",
            (chain, pid, day_s),
        ).fetchone()
        state = (price, regular, loyalty, int(bool(promo)))
        if last is not None and tuple(last) == state:
            return
        self.db.execute(
            "INSERT OR REPLACE INTO prices (chain, id, date, price, regular_price, loyalty_price, "
            "unit_price, on_promotion) VALUES (?,?,?,?,?,?,?,?)",
            (chain, pid, day_s, price, regular, loyalty, unit_price, int(bool(promo))),
        )

    def save_offers(self, offers: Iterable[Offer], day: Optional[date] = None) -> int:
        """Adds or updates promotions; a validity the source no longer sends is kept."""
        day_s = (day or date.today()).isoformat()
        n = 0
        with self.db:
            for o in offers:
                self.db.execute(
                    """INSERT INTO offers (source, id, chain, title, brand, description, price, regular_price,
                           unit_price, unit, size_text, valid_from, valid_to, conditions, requires_loyalty,
                           product_id, leaflet_id, region, category, url, image, first_seen, last_seen, search)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT (source, id) DO UPDATE SET
                           chain=excluded.chain, title=excluded.title, brand=excluded.brand,
                           description=excluded.description, price=excluded.price,
                           regular_price=excluded.regular_price, unit_price=excluded.unit_price,
                           unit=excluded.unit, size_text=excluded.size_text,
                           valid_from=COALESCE(excluded.valid_from, valid_from),
                           valid_to=COALESCE(excluded.valid_to, valid_to), conditions=excluded.conditions,
                           requires_loyalty=excluded.requires_loyalty, product_id=excluded.product_id,
                           leaflet_id=excluded.leaflet_id, region=excluded.region, category=excluded.category,
                           url=excluded.url, image=excluded.image, search=excluded.search,
                           last_seen=MAX(last_seen, excluded.last_seen)""",
                    (
                        o.source,
                        o.id,
                        o.chain,
                        o.title,
                        o.brand,
                        o.description,
                        o.price,
                        o.regular_price,
                        o.unit_price,
                        o.unit,
                        o.size_text,
                        _d(o.valid_from),
                        _d(o.valid_to),
                        o.conditions,
                        int(o.requires_loyalty),
                        o.product_id,
                        o.leaflet_id,
                        o.region,
                        o.category,
                        o.url,
                        o.image,
                        day_s,
                        day_s,
                        search_text(o.title, o.brand, o.description),
                    ),
                )
                n += 1
        return n

    def save_leaflets(self, leaflets: Iterable[Leaflet], day: Optional[date] = None) -> int:
        """Adds or updates leaflets; pages that could not be read this time are kept from before."""
        day_s = (day or date.today()).isoformat()
        n = 0
        with self.db:
            for leaflet in leaflets:
                images = json.dumps(leaflet.page_images) if leaflet.page_images else None
                self.db.execute(
                    """INSERT INTO leaflets (source, id, chain, title, valid_from, valid_to, url, pdf_url, pages,
                           region, page_images, cover, first_seen, last_seen) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT (source, id) DO UPDATE SET title=excluded.title, chain=excluded.chain,
                           valid_from=COALESCE(excluded.valid_from, valid_from),
                           valid_to=COALESCE(excluded.valid_to, valid_to), url=excluded.url,
                           pdf_url=COALESCE(excluded.pdf_url, pdf_url), pages=COALESCE(excluded.pages, pages),
                           page_images=COALESCE(excluded.page_images, page_images),
                           cover=COALESCE(excluded.cover, cover),
                           region=excluded.region, last_seen=MAX(last_seen, excluded.last_seen)""",
                    (
                        leaflet.source,
                        leaflet.id,
                        leaflet.chain,
                        leaflet.title,
                        _d(leaflet.valid_from),
                        _d(leaflet.valid_to),
                        leaflet.url,
                        leaflet.pdf_url,
                        leaflet.pages,
                        leaflet.region,
                        images,
                        leaflet.cover or (leaflet.page_images[0] if leaflet.page_images else None),
                        day_s,
                        day_s,
                    ),
                )
                n += 1
        return n

    def start_run(self, source: str, kind: str) -> int:
        """Notes that a source starts; the number goes back to finish_run."""
        with self.db:
            cur = self.db.execute(
                "INSERT INTO runs (source, kind, started, status) VALUES (?,?,?,'running')", (source, kind, _now())
            )
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, records: int, requests: int, error: Optional[str] = None) -> None:
        """Notes how a source's run ended."""
        with self.db:
            self.db.execute(
                "UPDATE runs SET finished=?, status=?, records=?, requests=?, error=? WHERE id=?",
                (_now(), status, records, requests, error, run_id),
            )

    def close_interrupted_runs(self) -> None:
        """Marks runs as cancelled that were cut off by a restart and would stay "running" forever."""
        with self.db:
            self.db.execute("UPDATE runs SET status='cancelled', finished=? WHERE status='running'", (_now(),))

    def save_settings(self, values: dict) -> None:
        """Stores settings by name; others stay as they are."""
        with self.db:
            self.db.executemany(
                "INSERT INTO settings (name, value) VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET value=excluded.value",
                [(name, json.dumps(value)) for name, value in values.items()],
            )

    # ------------------------------------------------------------------
    # reading
    # ------------------------------------------------------------------
    def settings(self) -> dict:
        """Every stored setting."""
        return {row["name"]: json.loads(row["value"]) for row in self.db.execute("SELECT name, value FROM settings")}

    def search_products(
        self,
        text: str = "",
        chain: Optional[str] = None,
        limit: int = 50,
        *,
        offset: int = 0,
        sort: str = "relevance",
        day: Optional[date] = None,
        promotion: Optional[bool] = None,
    ) -> list[sqlite3.Row]:
        """Articles containing every word. With `day`, only those still sold around that day;
        with `promotion`, only those on promotion (True) or at their normal price (False)."""
        where, args = self._product_filter(text, chain, day, promotion)
        relevance, relevance_args = _relevance(text) if sort == "relevance" else ("", [])
        order = _order(
            relevance, PRODUCT_SORTS[sort], "last_seen DESC", "unit_price IS NULL", "unit_price", "chain", "id"
        )
        return self.db.execute(
            f"SELECT * FROM products WHERE {where}{order} LIMIT ? OFFSET ?", [*args, *relevance_args, limit, offset]
        ).fetchall()

    def count_products(
        self, text: str = "", day: Optional[date] = None, promotion: Optional[bool] = None
    ) -> dict[str, int]:
        """How many articles per chain the same search finds."""
        where, args = self._product_filter(text, None, day, promotion)
        rows = self.db.execute(f"SELECT chain, COUNT(*) FROM products WHERE {where} GROUP BY chain", args)
        return {chain: count for chain, count in rows}

    @staticmethod
    def _product_filter(
        text: Optional[str], chain: Optional[str], day: Optional[date], promotion: Optional[bool] = None
    ) -> tuple[str, list]:
        """The WHERE part shared by searching and counting articles."""
        where, args = _conditions(text, chain)
        if promotion is not None:
            where += " AND on_promotion = ?"
            args.append(int(promotion))
        if day:
            where += f" AND last_seen >= date(?, '-{CURRENT_DAYS} day')"
            args.append(day.isoformat())
        return "1=1" + where, args

    def product(self, chain: str, pid: str) -> Optional[sqlite3.Row]:
        """One article in its current state."""
        return self.db.execute("SELECT * FROM products WHERE chain=? AND id=?", (chain, pid)).fetchone()

    def same_article(self, product: sqlite3.Row) -> list[sqlite3.Row]:
        """The same barcode at other chains, cheapest first. Few chains publish barcodes, so this is often empty."""
        barcode = (product["gtin"] or "").lstrip("0")
        if not barcode:
            return []
        variants = {barcode, *(barcode.zfill(length) for length in (8, 12, 13, 14))}
        return self.db.execute(
            f"SELECT * FROM products WHERE gtin IN ({','.join('?' * len(variants))}) AND chain != ? ORDER BY price",
            [*variants, product["chain"]],
        ).fetchall()

    def history(self, chain: str, pid: str) -> list[sqlite3.Row]:
        """Every price change of an article, oldest first."""
        return self.db.execute("SELECT * FROM prices WHERE chain=? AND id=? ORDER BY date", (chain, pid)).fetchall()

    def current_offers(
        self,
        text: Optional[str] = None,
        chain: Optional[str] = None,
        day: Optional[date] = None,
        limit: int = 100,
        *,
        offset: int = 0,
        sort: str = "relevance",
    ) -> list[sqlite3.Row]:
        """Promotions that run now or start within a week."""
        where, args = self._offer_filter(text, chain, day)
        relevance, relevance_args = _relevance(text) if sort == "relevance" else ("", [])
        order = _order(
            relevance, OFFER_SORTS[sort], "valid_from", "chain", "unit_price IS NULL", "unit_price", "source", "id"
        )
        return self.db.execute(
            f"SELECT o.*, {_HAS_PRODUCT} FROM offers o WHERE {where}{order} LIMIT ? OFFSET ?",
            [*args, *relevance_args, limit, offset],
        ).fetchall()

    def best_offers(
        self, day: Optional[date] = None, *, ending_by: Optional[date] = None, per_chain: int = 2, limit: int = 10
    ) -> list[sqlite3.Row]:
        """The running promotions with the largest discounts, a few of every chain, the best first.
        When that isn't enough to fill the list, the chains that have more give more.

        With `ending_by`, only those that end until that day. Left out are clearance
        sales, offers without a picture, and marktguru, whose old prices are read off
        the printed page and are sometimes far off.
        """
        day = day or date.today()
        where, args = self._offer_filter(None, None, day)
        if ending_by:
            where += " AND valid_to <= ?"
            args.append(ending_by.isoformat())
        rows = self.db.execute(
            f"""SELECT * FROM (
                    SELECT o.*, {_DISCOUNT} AS discount, {_HAS_PRODUCT},
                           ROW_NUMBER() OVER (PARTITION BY chain, price, regular_price ORDER BY id) AS twin
                    FROM offers o WHERE {where} AND source != 'marktguru' AND image IS NOT NULL
                        AND (valid_from IS NULL OR valid_from <= ?) AND COALESCE(conditions, '') NOT LIKE '%abverkauf%')
                WHERE twin = 1 AND discount BETWEEN 0.1 AND {BELIEVABLE_DISCOUNT} ORDER BY discount DESC, source, id""",
            [*args, day.isoformat()],
        )
        taken: Counter[str] = Counter()
        best, passed_over = [], []
        for row in rows:
            if taken[row["chain"]] < per_chain:
                taken[row["chain"]] += 1
                best.append(row)
            else:
                passed_over.append(row)
        chosen = best[:limit] + passed_over[: max(0, limit - len(best))]
        return sorted(chosen, key=lambda row: -row["discount"])

    def price_changes(self, day: Optional[date] = None, days: int = 7) -> list[sqlite3.Row]:
        """Articles whose latest price of the last days differs from the one before, with
        `old_price` and `changed` (the day), the largest drop first and the largest rise last."""
        day_s = (day or date.today()).isoformat()
        return self.db.execute(
            """WITH recent AS (
                   SELECT chain, id, MAX(date) AS changed FROM prices WHERE date > date(?, ?) GROUP BY chain, id)
               SELECT p.*, before.price AS old_price, recent.changed
               FROM recent
               JOIN prices before ON before.chain = recent.chain AND before.id = recent.id AND before.date =
                   (SELECT MAX(date) FROM prices WHERE chain = recent.chain AND id = recent.id AND date < recent.changed)
               JOIN products p ON p.chain = recent.chain AND p.id = recent.id
               WHERE p.price > 0 AND before.price > 0 AND p.price != before.price
               ORDER BY p.price / before.price, p.chain, p.id""",
            (day_s, f"-{days} day"),
        ).fetchall()

    def count_offers(self, text: Optional[str] = None, day: Optional[date] = None) -> dict[str, int]:
        """How many promotions per chain the same search finds."""
        where, args = self._offer_filter(text, None, day)
        rows = self.db.execute(f"SELECT chain, COUNT(*) FROM offers WHERE {where} GROUP BY chain", args)
        return {chain: count for chain, count in rows}

    @staticmethod
    def _offer_filter(text: Optional[str], chain: Optional[str], day: Optional[date]) -> tuple[str, list]:
        """The WHERE part shared by listing and counting promotions. One without an
        end ("while stocks last") counts as long as a recent run still listed it."""
        day_s = (day or date.today()).isoformat()
        where, args = _conditions(text, chain)
        return (
            "(valid_to >= ? OR (valid_to IS NULL AND last_seen >= date(?, '-2 day'))) "
            "AND (valid_from IS NULL OR valid_from <= date(?, '+7 day'))" + where,
            [day_s, day_s, day_s, *args],
        )

    def current_leaflets(self, chain: Optional[str] = None, day: Optional[date] = None) -> list[sqlite3.Row]:
        """Leaflets that are valid now or later."""
        day_s = (day or date.today()).isoformat()
        sql = "SELECT * FROM leaflets WHERE (valid_to >= ? OR (valid_to IS NULL AND last_seen >= date(?, '-2 day')))"
        args: list = [day_s, day_s]
        if chain:
            sql += " AND chain = ?"
            args.append(chain)
        return self.db.execute(sql + " ORDER BY chain, valid_from", args).fetchall()

    def leaflet(self, source: str, lid: str) -> Optional[sqlite3.Row]:
        """One leaflet, also one that has expired."""
        return self.db.execute("SELECT * FROM leaflets WHERE source=? AND id=?", (source, lid)).fetchone()

    def leaflet_offers(self, source: str, lid: str, limit: int = 300) -> list[sqlite3.Row]:
        """The products printed in a leaflet, where the source knows them."""
        return self.db.execute(
            "SELECT * FROM offers WHERE source=? AND leaflet_id=? ORDER BY title LIMIT ?", (source, lid, limit)
        ).fetchall()

    def leaflet_offer_counts(self) -> dict[tuple[str, str], int]:
        """How many products each leaflet lists."""
        rows = self.db.execute(
            "SELECT source, leaflet_id, COUNT(*) FROM offers WHERE leaflet_id IS NOT NULL GROUP BY 1, 2"
        )
        return {(source, leaflet): count for source, leaflet, count in rows}

    def last_runs(self) -> list[sqlite3.Row]:
        """The latest run of every source."""
        return self.db.execute(
            "SELECT * FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY source) ORDER BY source"
        ).fetchall()

    def runs(self, source: Optional[str] = None, limit: int = 50) -> list[sqlite3.Row]:
        """The run log, newest first."""
        if source:
            return self.db.execute(
                "SELECT * FROM runs WHERE source=? ORDER BY id DESC LIMIT ?", (source, limit)
            ).fetchall()
        return self.db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    def totals(self) -> dict[str, int]:
        """How many rows each table holds."""
        tables = ("products", "prices", "offers", "leaflets")
        return {table: self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
