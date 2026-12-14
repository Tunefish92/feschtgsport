"""T&G and MPREIS leaflets from the MPREIS brochure server.

  https://brochures.mpreis.at/flugblatt/{brand}/{region}/{year}/kw{week}/index.html

brand is "tundg" (T&G, MPREIS group's beverage and bulk markets) or
"mpreis"; region is tirol, osttirol, kaernten, salzburg or steiermark. The
page's og:image is the first page, docs/{file}.pdf_1.jpg; the other pages
follow as _2, _3, ... A T&G leaflet runs two weeks, Thursday to the second
Wednesday after, and its file name says so: T-G_KW49_50_2026_K-rnten_HR.pdf.
The folder is named after the first week, so the last few weeks are tried.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import AsyncIterator, Optional

from feschtgsport.models import Leaflet
from feschtgsport.sources import pages
from feschtgsport.sources.base import Context, LeafletSource

BASE = "https://brochures.mpreis.at/flugblatt/{brand}/{region}/{year}/kw{week}/index.html"
REGIONS = {"tirol", "osttirol", "kaernten", "salzburg", "steiermark"}


def brochure_region(plz: str) -> str:
    """The region name the brochure server uses for a postcode; Tyrol when it has none of its own."""
    plz = (plz or "6020").strip()
    if plz.startswith("99"):
        return "osttirol"
    return {"9": "kaernten", "5": "salzburg", "8": "steiermark"}.get(plz[:1], "tirol")


def weeks_from_file(name: str) -> Optional[tuple[int, int]]:
    """The first and last week in a file name: "T-G_KW49_50_2026_K-rnten_HR.pdf_1.jpg" -> (49, 50),
    "FB_KW50_2026_Tirol.pdf_1.jpg" -> (50, 50); the year after the week is not a second week."""
    m = re.search(r"KW(\d{1,2})(?!\d)(?:[_-](\d{1,2})(?!\d))?", name, re.I)
    if not m:
        return None
    return int(m[1]), int(m[2] or m[1])


def validity(year: int, first: int, last: int) -> tuple[date, date]:
    """First and last day of a leaflet for calendar weeks ``first`` to ``last``: Thursday to Wednesday."""
    starts = date.fromisocalendar(year, first, 4)  # Thursday
    end_year = year + 1 if last < first else year
    return starts, date.fromisocalendar(end_year, last, 4) + timedelta(days=6)


class _Brochures(LeafletSource):
    """What the leaflets of the MPREIS group have in common; they differ in the brand's path."""

    brand: str
    label: str
    weeks_back = 3

    async def fetch(self, ctx: Context) -> AsyncIterator[Leaflet]:
        """Tries the addresses of the last weeks up to next week and yields the leaflets that exist."""
        region = brochure_region(ctx.plz)
        today = date.today()
        seen: set[str] = set()
        for back in range(self.weeks_back, -2, -1):  # oldest first, next week last
            year, week, _ = (today - timedelta(weeks=back)).isocalendar()
            url = BASE.format(brand=self.brand, region=region, year=year, week=week)
            html = await ctx.http.get_text(url, headers={"accept": "text/html"}, ok=(403, 404))
            if not html:
                continue
            first = next((i for i in pages.meta_images(html, url) if re.search(r"_1\.(jpg|png|webp)$", i)), None)
            file_name = first.rsplit("/", 1)[-1] if first else ""
            weeks = weeks_from_file(file_name) or (week, week + 1)
            starts, ends = validity(year, *weeks)
            if ends < today or url in seen:
                continue
            seen.add(url)
            images = await pages.numbered_images(ctx, first) if first else []
            pdf = re.sub(r"_1\.(jpg|png|webp)$", "", first) if first and ".pdf_1." in first else None
            yield Leaflet(
                source=self.name,
                chain=self.chain,
                id=f"{self.brand}-{region}-{year}-kw{week}",
                title=f"{self.label} Flugblatt KW {weeks[0]}–{weeks[1]}"
                if weeks[0] != weeks[1]
                else f"{self.label} Flugblatt KW {weeks[0]}",
                valid_from=starts,
                valid_to=ends,
                url=url,
                pdf_url=pdf,
                pages=len(images) or None,
                region=region,
                page_images=images or None,
            )


class TundgLeaflets(_Brochures):
    """Leaflets of T&G."""

    name = "tundg-flugblatt"
    chain = "tundg"
    brand, label = "tundg", "T&G"
    endpoint = "brochures.mpreis.at/flugblatt/tundg"
    description = "T&G leaflets (MPREIS group's beverage and bulk markets) for your region, with page images."


class MpreisLeaflets(_Brochures):
    """Leaflets of MPREIS."""

    name = "mpreis-flugblatt"
    chain = "mpreis"
    brand, label = "mpreis", "MPREIS"
    status = "experimental"  # same server as T&G; the MPREIS path is inferred
    endpoint = "brochures.mpreis.at/flugblatt/mpreis"
    description = "MPREIS leaflets for your region, with page images."
