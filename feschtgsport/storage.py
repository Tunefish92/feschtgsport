"""SQLite storage. Products keep their current state plus a price history
that only gets a row when something changes (price, regular, loyalty or
promotion flag), so a year of daily runs stays small. Offers and leaflets
are kept with first and last day seen."""

from __future__ import annotations

import json
import os
import sqlite3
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

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, kind TEXT NOT NULL,
    started TEXT NOT NULL, finished TEXT, status TEXT, records INTEGER, requests INTEGER, error TEXT
);
"""


def default_path() -> str:
    return os.environ.get("FESCHTGSPORT_DB", "data/feschtgsport.db")


def _d(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Optional[str] = None):
        path = path or default_path()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self._migrate()

    def __enter__(self) -> "Store":
        """Keep store lifetime explicit for CLI and import operations."""
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        """Close the SQLite connection after a with-block completes or fails."""
        self.close()

    def _migrate(self) -> None:
        """Columns added after the first release."""
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(leaflets)")}
        with self.db:
            for column in ("page_images", "cover"):
                if column not in have:
                    self.db.execute(f"ALTER TABLE leaflets ADD COLUMN {column} TEXT")

    def close(self) -> None:
        self.db.close()

    # ------------------------------------------------------------------
    # writing
    # ------------------------------------------------------------------
    def save_products(self, products: Iterable[Product], day: Optional[date] = None) -> int:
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
                           promotion_from, promotion_to, first_seen, last_seen)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT (chain, id) DO UPDATE SET
                           name=excluded.name, brand=COALESCE(excluded.brand, brand),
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
        day_s = (day or date.today()).isoformat()
        n = 0
        with self.db:
            for o in offers:
                self.db.execute(
                    """INSERT INTO offers (source, id, chain, title, brand, description, price, regular_price,
                           unit_price, unit, size_text, valid_from, valid_to, conditions, requires_loyalty,
                           product_id, leaflet_id, region, category, url, image, first_seen, last_seen)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT (source, id) DO UPDATE SET
                           chain=excluded.chain, title=excluded.title, brand=excluded.brand,
                           description=excluded.description, price=excluded.price,
                           regular_price=excluded.regular_price, unit_price=excluded.unit_price,
                           unit=excluded.unit, size_text=excluded.size_text,
                           valid_from=COALESCE(excluded.valid_from, valid_from),
                           valid_to=COALESCE(excluded.valid_to, valid_to), conditions=excluded.conditions,
                           requires_loyalty=excluded.requires_loyalty, product_id=excluded.product_id,
                           leaflet_id=excluded.leaflet_id, region=excluded.region, category=excluded.category,
                           url=excluded.url, image=excluded.image, last_seen=MAX(last_seen, excluded.last_seen)""",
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
                    ),
                )
                n += 1
        return n

    def save_leaflets(self, leaflets: Iterable[Leaflet], day: Optional[date] = None) -> int:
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
        with self.db:
            cur = self.db.execute(
                "INSERT INTO runs (source, kind, started, status) VALUES (?,?,?,'running')", (source, kind, _now())
            )
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, records: int, requests: int, error: Optional[str] = None) -> None:
        with self.db:
            self.db.execute(
                "UPDATE runs SET finished=?, status=?, records=?, requests=?, error=? WHERE id=?",
                (_now(), status, records, requests, error, run_id),
            )

    # ------------------------------------------------------------------
    # reading
    # ------------------------------------------------------------------
    def search_products(self, text: str, chain: Optional[str] = None, limit: int = 50) -> list[sqlite3.Row]:
        words = [w for w in text.split() if w]
        sql = "SELECT * FROM products WHERE 1=1"
        args: list = []
        for w in words:
            sql += " AND (name LIKE ? OR brand LIKE ? OR gtin = ?)"
            args += [f"%{w}%", f"%{w}%", w]
        if chain:
            sql += " AND chain = ?"
            args.append(chain)
        sql += " ORDER BY last_seen DESC, unit_price IS NULL, unit_price LIMIT ?"
        return self.db.execute(sql, [*args, limit]).fetchall()

    def history(self, chain: str, pid: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM prices WHERE chain=? AND id=? ORDER BY date", (chain, pid)).fetchall()

    def current_offers(
        self, text: Optional[str] = None, chain: Optional[str] = None, day: Optional[date] = None, limit: int = 100
    ) -> list[sqlite3.Row]:
        day_s = (day or date.today()).isoformat()
        # an offer without an end ("while stocks last") counts as long as a recent run still listed it
        sql = (
            "SELECT * FROM offers WHERE (valid_to >= ? OR (valid_to IS NULL AND last_seen >= date(?, '-2 day'))) "
            "AND (valid_from IS NULL OR valid_from <= date(?, '+7 day'))"
        )
        args: list = [day_s, day_s, day_s]
        for w in (text or "").split():
            sql += " AND (title LIKE ? OR brand LIKE ? OR description LIKE ?)"
            args += [f"%{w}%"] * 3
        if chain:
            sql += " AND chain = ?"
            args.append(chain)
        sql += " ORDER BY valid_from, chain, unit_price IS NULL, unit_price LIMIT ?"
        return self.db.execute(sql, [*args, limit]).fetchall()

    def current_leaflets(self, chain: Optional[str] = None, day: Optional[date] = None) -> list[sqlite3.Row]:
        day_s = (day or date.today()).isoformat()
        sql = "SELECT * FROM leaflets WHERE (valid_to >= ? OR (valid_to IS NULL AND last_seen >= date(?, '-2 day')))"
        args: list = [day_s, day_s]
        if chain:
            sql += " AND chain = ?"
            args.append(chain)
        return self.db.execute(sql + " ORDER BY chain, valid_from", args).fetchall()

    def leaflet(self, source: str, lid: str) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM leaflets WHERE source=? AND id=?", (source, lid)).fetchone()

    def leaflet_offers(self, source: str, lid: str, limit: int = 300) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM offers WHERE source=? AND leaflet_id=? ORDER BY title LIMIT ?", (source, lid, limit)
        ).fetchall()

    def chains(self) -> list[str]:
        rows = self.db.execute("SELECT chain FROM leaflets UNION SELECT chain FROM offers ORDER BY 1").fetchall()
        return [r[0] for r in rows]

    def last_runs(self, limit: int = 30) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM runs WHERE id IN (SELECT MAX(id) FROM runs GROUP BY source) ORDER BY source LIMIT ?",
            (limit,),
        ).fetchall()
