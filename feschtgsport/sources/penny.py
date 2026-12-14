"""PENNY: since PENNY moved onto the REWE shop platform it answers the same
product-discovery API as BILLA, at www.penny.at."""

from feschtgsport.sources.rewe import ReweCatalog, ReweOffers, ReweShop

SHOP = ReweShop("penny", "https://www.penny.at", fallback_categories=[])


class PennyCatalog(ReweCatalog):
    """Articles of the PENNY website."""

    name = "penny"
    chain = "penny"
    shop = SHOP
    status = "experimental"  # search verified by others; the category walk is unverified
    endpoint = "www.penny.at/api/product-discovery"
    description = "PENNY online assortment with today's prices."


class PennyOffers(ReweOffers):
    """Articles on promotion on the PENNY website."""

    name = "penny-aktionen"
    chain = "penny"
    shop = SHOP
    status = "experimental"
    endpoint = "www.penny.at/api/product-discovery (inPromotion=true)"
    description = "PENNY articles on promotion, with validity and multi-buy conditions."
