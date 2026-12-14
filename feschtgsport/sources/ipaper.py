"""iPaper flipbooks, the leaflet viewer of SPAR, EUROSPAR and INTERSPAR
(flugblatt.spar.at, flugblatt.interspar.at).

The flipbook's web page carries its settings as JSON:
  "aws":{"url":"https://cdn.ipaper.io/iPaper/Papers/{guid}/","policy":"token=...&expires=..."}
  "pages":[1,2,3,...]
and every page is an image at {url}Pages/{n}/{Zoom|Normal|Thumb}.jpg?{policy}.

The policy is valid for about a day and the image server refuses a request
without it. Leaflets therefore store the plain image address; the web view
reads the flipbook page again for a current policy when somebody opens it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import parse_qs

IMAGE_HOST = "cdn.ipaper.io"
_AWS = re.compile(r'"aws":\s*(\{[^{}]*\})')
_PAGES = re.compile(r'"pages":\s*(\[[\d,\s]*\])')


@dataclass(frozen=True)
class Flipbook:
    """One flipbook: where its page images live and the policy that opens them."""

    base: str
    policy: str
    pages: list[int]

    @property
    def expires(self) -> float:
        """When the policy stops working, as epoch seconds; 0 when it does not say."""
        value = parse_qs(self.policy).get("expires", ["0"])[0]
        return float(value) if value.isdigit() else 0.0

    def images(self) -> list[str]:
        """The unsigned address of every page image, in reading order."""
        return [f"{self.base}Pages/{page}/Zoom.jpg" for page in self.pages]


def parse(html: str) -> Flipbook | None:
    """Reads the flipbook settings out of its web page; None for any other page."""
    aws, pages = _AWS.search(html or ""), _PAGES.search(html or "")
    if not aws or not pages:
        return None
    try:
        settings = json.loads(aws[1])
        numbers = json.loads(pages[1])
    except ValueError:
        return None
    base = str(settings.get("url") or "")
    if not base.startswith(f"https://{IMAGE_HOST}/") or not numbers:
        return None
    return Flipbook(base=base, policy=str(settings.get("policy") or ""), pages=numbers)


def is_image(url: str) -> bool:
    """Whether this page image needs a policy before it can be fetched."""
    return url.startswith(f"https://{IMAGE_HOST}/")
