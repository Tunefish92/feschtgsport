"""iPaper flipbooks, the leaflet viewer of SPAR, EUROSPAR and INTERSPAR
(flugblatt.spar.at, flugblatt.interspar.at).

The flipbook's web page carries its settings as JSON:
  "aws":{"url":"https://cdn.ipaper.io/iPaper/Papers/{guid}/","policy":"token=...&expires=..."}
  "pages":[1,2,3,...]
and every page is an image at {url}Pages/{n}/{Zoom|Normal|Thumb}.jpg?{policy}.

The policy is valid for about a day and the image server refuses a request
without it. Leaflets therefore store the plain image address; the web view
reads the flipbook page again for a current policy when somebody opens it.

Where the page lacks these settings, two other things lead to the pages:
* its og:image is cdn.ipaper.io/OpenGraphImage.ashx?v={base64 JSON}, and that
  JSON holds the page count ("PageCount");
* the SPAR app's catalogue names page 1 as
  ipaper.ipapercms.dk/{account}/{path}/Image.ashx?PageNumber=1&ImageType=Normal,
  which answers every other page number the same way, without a policy.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import parse_qs, unquote

IMAGE_HOST = "cdn.ipaper.io"
_AWS = re.compile(r'"aws":\s*(\{[^{}]*\})')
_PAGES = re.compile(r'"pages":\s*(\[[\d,\s]*\])')
_OPEN_GRAPH = re.compile(r"OpenGraphImage\.ashx\?v=([A-Za-z0-9_\-+/=%]+)")
_PAGE_NUMBER = re.compile(r"([?&]PageNumber=)\d+", re.I)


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


def _count_in(value: Any) -> Optional[int]:
    """The page count somewhere in the decoded og:image settings."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower() in ("pagecount", "numberofpages", "pages") and isinstance(item, int) and item > 0:
                return item
        for item in value.values():
            found = _count_in(item)
            if found:
                return found
    return None


def page_count(html: str) -> Optional[int]:
    """How many pages the flipbook has, read from its settings or its og:image; None when it does not say."""
    pages = _PAGES.search(html or "")
    if pages:
        try:
            return len(json.loads(pages[1])) or None
        except ValueError:
            pass
    for encoded in _OPEN_GRAPH.findall(html or ""):
        text = unquote(encoded)
        try:
            settings = json.loads(base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_"))
        except (ValueError, binascii.Error):
            continue
        found = _count_in(settings)
        if found:
            return found
    return None


def is_numbered(url: Optional[str]) -> bool:
    """Whether a page picture names its page number (iPaper's Image.ashx?PageNumber=1)."""
    return bool(url and "Image.ashx" in url and _PAGE_NUMBER.search(url))


def numbered(first: str, count: int) -> list[str]:
    """The pictures of pages 1 to `count`, made from the address of one of them."""
    return [_PAGE_NUMBER.sub(rf"\g<1>{number}", first, count=1) for number in range(1, count + 1)]
