"""BILLA and BILLA PLUS: the shop.billa.at catalogue and its promotions (one
online shop serves both), and each banner's weekly leaflet on Publitas.

Leaflets live at view.publitas.com/{group}/{prefix}_kw{week}_{year}_{province};
one runs Thursday to Wednesday under the ISO week it starts in, and the next
one only appears on the day it starts (reference: Samxel/rabatt-mcp).
"""

from datetime import date, timedelta
from typing import AsyncIterator

from feschtgsport.models import Leaflet, Offer
from feschtgsport.regions import province_slug
from feschtgsport.sources import publitas
from feschtgsport.sources.base import Context, LeafletSource
from feschtgsport.sources.rewe import BILLA_FALLBACK, ReweCatalog, ReweOffers, ReweShop

SHOP = ReweShop("billa", "https://shop.billa.at", BILLA_FALLBACK)


class BillaCatalog(ReweCatalog):
    """Articles of the BILLA online shop."""

    name = "billa"
    chain = "billa"
    shop = SHOP
    endpoint = "shop.billa.at/api/product-discovery"
    description = "Full BILLA online assortment with today's prices (about 12,000 articles)."


class BillaOffers(ReweOffers):
    """Articles on promotion in the BILLA online shop."""

    name = "billa-aktionen"
    chain = "billa"
    shop = SHOP
    endpoint = "shop.billa.at/api/product-discovery (inPromotion=true)"
    description = "Every BILLA article on promotion, with validity, multi-buy and jö conditions."


def leaflet_weeks(today: date) -> list[tuple[int, int, date]]:
    """(year, week, thursday) of the running leaflet and the next one."""
    out = []
    for shift in (0, 7):
        year, week, _ = (today - timedelta(days=3) + timedelta(days=shift)).isocalendar()
        out.append((year, week, date.fromisocalendar(year, week, 4)))
    return out


class _BillaLeaflets(LeafletSource):
    """What the BILLA and BILLA PLUS leaflets have in common; they differ in the Publitas group and name."""

    group: str
    prefix: str
    label: str

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet | Offer]:
        """Reads the leaflets of the weeks around today, whose addresses follow from week and province."""
        region = province_slug(ctx.plz)
        n = 0
        for year, week, thursday in leaflet_weeks(date.today()):
            slug = f"{self.prefix}_kw{week}_{year}_{region}"
            async for rec in publitas.read_publication(
                ctx,
                f"https://view.publitas.com/{self.group}/{slug}",
                source=self.name,
                chain=self.chain,
                leaflet_id=slug,
                title=f"{self.label} Flugblatt KW {week}",
                valid_from=thursday,
                valid_to=thursday + timedelta(days=6),
                region=region,
            ):
                yield rec
                n += 1
                if ctx.limit and n >= ctx.limit:
                    return


class BillaLeaflets(_BillaLeaflets):
    """Leaflets of BILLA."""

    name = "billa-flugblatt"
    chain = "billa"
    group, prefix, label = "billa-at", "billa_fb", "BILLA"
    endpoint = "view.publitas.com/billa-at"
    description = "BILLA leaflets for your province, with page images."


class BillaPlusLeaflets(_BillaLeaflets):
    """Leaflets of BILLA PLUS."""

    name = "billa-plus-flugblatt"
    chain = "billa-plus"
    group, prefix, label = "billa-plus", "billa_plus_fb", "BILLA PLUS"
    endpoint = "view.publitas.com/billa-plus"
    description = "BILLA PLUS leaflets for your province, with page images."
