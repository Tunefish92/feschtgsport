"""The shapes the API sends and accepts. The TypeScript client mirrors them in
client/src/api/types.ts; change both together."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel


class Api(BaseModel):
    """camelCase outside, snake_case in Python; unknown database columns are ignored."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _web_address(value: Optional[str]) -> Optional[str]:
    """Only http(s) links leave the server: what a chain sends must not become a javascript: link."""
    return value if value and value.startswith(("https://", "http://", "/")) else None


class LeafletSummary(Api):
    """A leaflet in the overview."""

    source: str
    id: str
    chain: str
    chain_name: str
    title: str
    valid_from: Optional[str]
    valid_to: Optional[str]
    upcoming: bool
    is_new: bool
    region: Optional[str]
    pages: Optional[int]
    offers: int = Field(description="Products the leaflet lists, 0 when the chain does not say")
    cover: Optional[str] = Field(description="Address of a small cover picture")
    readable: bool = Field(description="Whether the pages can be shown here")
    url: Optional[str]

    _url = field_validator("url")(_web_address)


class LeafletDetail(LeafletSummary):
    """A leaflet with everything needed to read it."""

    page_images: list[str]
    pdf: Optional[str] = Field(description="Address of the PDF through this server")


class LeafletList(Api):
    """All leaflets valid today or later."""

    today: str
    leaflets: list[LeafletSummary]


class Offer(Api):
    """One promotion."""

    source: str
    id: str
    chain: str
    chain_name: str
    title: str
    brand: Optional[str]
    description: Optional[str]
    price: Optional[float]
    regular_price: Optional[float]
    unit_price: Optional[float]
    unit: Optional[str]
    size_text: Optional[str]
    valid_from: Optional[str]
    valid_to: Optional[str]
    conditions: Optional[str]
    requires_loyalty: bool
    product_id: Optional[str]
    has_product: bool = Field(default=False, description="Whether /products/{chain}/{productId} knows the article")
    url: Optional[str]
    image: Optional[str]

    _url = field_validator("url", "image")(_web_address)


class ChainCount(Api):
    """How many results a chain has for the current search."""

    chain: str
    name: str
    count: int


class OfferPage(Api):
    """One page of promotions, with the totals for the filter."""

    total: int
    chains: list[ChainCount]
    items: list[Offer]


class Product(Api):
    """One article with its latest price."""

    chain: str
    id: str
    chain_name: str
    name: str
    brand: Optional[str]
    size_text: Optional[str]
    price: Optional[float]
    regular_price: Optional[float]
    loyalty_price: Optional[float]
    unit_price: Optional[float]
    unit: Optional[str]
    on_promotion: bool
    promotion_text: Optional[str]
    category: Optional[str]
    url: Optional[str]
    image: Optional[str]
    first_seen: str
    last_seen: str

    _url = field_validator("url", "image")(_web_address)


class ProductPage(Api):
    """One page of articles, with the totals for the filter."""

    total: int
    chains: list[ChainCount]
    items: list[Product]


class PricePoint(Api):
    """From this day on, the article cost this much."""

    date: str
    price: Optional[float]
    regular_price: Optional[float]
    loyalty_price: Optional[float]
    on_promotion: bool


class ComparedProduct(Product):
    """An article of another chain next to the one shown."""

    match: Literal["same", "similar"] = Field(
        description="same: the same article (barcode, or brand, name and size); similar: a comparable one of that size"
    )


class ProductDetail(Api):
    """An article with its price history."""

    product: Product
    history: list[PricePoint]
    elsewhere: list[Product] = Field(description="The same barcode at other chains")
    compare: list[ComparedProduct] = Field(
        default_factory=list, description="The best fitting article of every other chain, cheapest first"
    )


class BasketPrice(Api):
    """What one chain asks for one basket line."""

    chain: str
    product: Product
    cost: float = Field(description="Today's price for the line's quantity")
    regular_cost: float = Field(description="The same without a promotion")


class BasketLine(Api):
    """One everyday article and its cheapest offer at every chain."""

    label: str
    size_text: str
    prices: list[BasketPrice] = Field(description="Cheapest first")


class BasketTotal(Api):
    """The whole basket at one chain."""

    chain: str
    name: str
    found: int = Field(description="Lines this chain sells")
    total: float = Field(description="Sum of today's costs of the lines found")
    regular_total: float = Field(description="Sum of the costs without promotions")
    shared_total: Optional[float] = Field(description="Today's cost of the lines every listed chain sells")


class Basket(Api):
    """Everyday goods compared across chains."""

    lines: list[BasketLine]
    chains: list[BasketTotal] = Field(description="Most lines first, then the cheapest")
    shared: int = Field(description="Lines that every chain in `chains` sells")


class Status(Api):
    """What the page shows about the data as a whole."""

    version: str
    last_collected: Optional[str]
    collecting: bool
    products: int
    offers: int
    leaflets: int


class ChainOverview(Api):
    """What is stored of one chain."""

    chain: str
    name: str
    products: int
    offers: int
    leaflets: int


class PriceChange(Product):
    """An article that got cheaper or dearer."""

    old_price: float
    changed: str = Field(description="The day of the new price")


class Dashboard(Api):
    """What the start page shows besides the leaflets."""

    chains: list[ChainOverview] = Field(description="The chain with the most promotions first")
    deals: list[Offer] = Field(description="The largest discounts, a few of every chain")
    ending: list[Offer] = Field(description="Promotions that end today or tomorrow")
    cheaper: list[PriceChange] = Field(description="The largest price drops of the last seven days")
    drops: int = Field(description="How many articles got cheaper in the last seven days")
    rises: int = Field(description="How many articles got dearer in the last seven days")


class Session(Api):
    """Whether the admin page can be used."""

    enabled: bool = Field(description="False while FESCHTGSPORT_ADMIN_PASSWORD is not set")
    signed_in: bool


class Login(Api):
    """The admin password."""

    password: str = Field(max_length=500)


class Run(Api):
    """One run of one source."""

    id: int
    source: str
    kind: str
    started: str
    finished: Optional[str]
    status: Optional[str]
    records: Optional[int]
    requests: Optional[int]
    error: Optional[str]


class SourceInfo(Api):
    """A source, whether the schedules use it, and how it did last."""

    name: str
    chain: str
    chain_name: str
    kind: Literal["catalog", "offers", "leaflets"]
    experimental: bool
    description: str
    endpoint: str
    enabled: bool
    last_run: Optional[Run]


class CollectRequest(Api):
    """Which sources to run: by name, by kind, or every enabled one when both are empty."""

    sources: list[str] = Field(default_factory=list)
    kind: Optional[Literal["catalog", "offers", "leaflets"]] = None
    limit: Optional[int] = Field(default=None, ge=1, description="Stop each source after this many records")


class JobResult(Api):
    """What one source has delivered so far in the running job."""

    source: str
    kind: str
    status: str
    records: int
    products: int
    offers: int
    leaflets: int
    requests: int
    error: Optional[str]


class Job(Api):
    """The running or last background job."""

    kind: Literal["collect", "import"]
    trigger: str
    running: bool
    started: str
    finished: Optional[str]
    error: Optional[str]
    message: Optional[str]
    results: list[JobResult]


class NextRun(Api):
    """When a kind of source is collected next."""

    kind: Literal["catalog", "offers", "leaflets"]
    at: str


class JobState(Api):
    """The background job and the next ones planned."""

    job: Optional[Job]
    next_runs: list[NextRun]


class TryRequest(Api):
    """Asks one source for a few records without storing them."""

    source: str
    limit: int = Field(default=3, ge=1, le=20)
    raw: bool = Field(default=False, description="Include the chain's own answer")


class TryResult(Api):
    """What the source returned; `error` says why it stopped."""

    records: list[dict]
    requests: int
    error: Optional[str]


class Database(Api):
    """Size and contents of the database."""

    path: str
    bytes: int
    products: int
    prices: int
    offers: int
    leaflets: int
