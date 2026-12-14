import type { ReactNode } from "react";
import type { Offer, Product } from "../api/types";
import { discount, euro, fullName, unitPrice, validity } from "../lib/format";
import { route } from "../lib/router";
import { ChainBadge } from "./ChainBadge";
import { Icon } from "./Icon";
import { Link } from "./Link";
import { Picture } from "./Picture";

/** What an article and an offer have in common on a card. */
type Priced = Pick<
  Product,
  "chain" | "chainName" | "image" | "price" | "regularPrice" | "unitPrice" | "unit" | "brand" | "sizeText" | "url"
>;

interface Props {
  item: Priced;
  title: ReactNode;
  details: (string | null | false)[];
  eager?: boolean;
  children?: ReactNode;
}

/** One article or offer: picture, chain, name, price. The link in the title covers the whole card. */
function PriceCard({ item, title, details, eager, children }: Props) {
  const saving = discount(item.price, item.regularPrice);
  return (
    <li className="card">
      <div className="card-picture">
        <Picture src={item.image} width={200} height={172} eager={eager} fallback={<BlankPicture />} />
        {saving > 0 && <span className="saving">−{saving} %</span>}
      </div>
      <div className="card-body">
        <ChainBadge chain={item.chain} name={item.chainName} />
        <h3>{title}</h3>
        <p className="card-details">{details.filter(Boolean).join(" · ")}</p>
        <p className="card-price">
          <strong>{euro(item.price) || "Preis im Markt"}</strong>
          {saving > 0 && <s>{euro(item.regularPrice)}</s>}
          <span>{unitPrice(item.unitPrice, item.unit)}</span>
        </p>
        {children}
      </div>
    </li>
  );
}

/** Stands in for a picture the shop doesn't have. */
export function BlankPicture() {
  return (
    <span className="card-blank">
      <Icon name="basket" />
    </span>
  );
}

/** An article; leads to its price history, or to the shop when it isn't stored here (`external`). */
export function ProductCard({
  product,
  search = "",
  external,
}: {
  product: Product;
  search?: string;
  external?: boolean;
}) {
  const name = fullName(product.brand, product.name);
  return (
    <PriceCard
      item={product}
      title={
        external ? (
          <ShopLink url={product.url}>{name}</ShopLink>
        ) : (
          <Link href={route("preise", product.chain, product.id) + search}>{name}</Link>
        )
      }
      details={[product.sizeText, product.onPromotion && (product.promotionText || "in Aktion")]}
    />
  );
}

/** An offer; leads to the shop, and to the article's price history where there is one. */
export function OfferCard({ offer, today, eager }: { offer: Offer; today: string; eager?: boolean }) {
  return (
    <PriceCard
      item={offer}
      eager={eager}
      title={<ShopLink url={offer.url}>{fullName(offer.brand, offer.title)}</ShopLink>}
      details={[
        validity(offer.validFrom, offer.validTo, today),
        offer.sizeText,
        offer.requiresLoyalty && "mit Kundenkarte",
        offer.conditions,
      ]}
    >
      {offer.hasProduct && offer.productId && (
        <Link className="card-more" href={route("preise", offer.chain, offer.productId)}>
          <Icon name="chart" /> Preisverlauf
        </Link>
      )}
    </PriceCard>
  );
}

/** The name as a link to the shop, or as plain text without one. */
function ShopLink({ url, children }: { url: string | null; children: ReactNode }) {
  return url ? (
    <a href={url} target="_blank" rel="noreferrer">
      {children}
    </a>
  ) : (
    children
  );
}
