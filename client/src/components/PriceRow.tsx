import type { ReactNode } from "react";
import { discount, euro, unitPrice } from "../lib/format";
import { Picture } from "./Picture";

interface Props {
  image: string | null;
  title: ReactNode;
  details: (string | null | false)[];
  price: number | null;
  regularPrice: number | null;
  unitPrice: number | null;
  unit: string | null;
}

/** One article or promotion in a list: picture, name with details, price. */
export function PriceRow({ image, title, details, price, regularPrice, unitPrice: perUnit, unit }: Props) {
  const cheaper = discount(price, regularPrice);
  return (
    <li className="row">
      <Picture src={image} width={64} height={64} fallback={<span className="row-blank" />} />
      <div className="row-text">
        <h3>{title}</h3>
        <p>{details.filter(Boolean).join(" · ")}</p>
      </div>
      <div className="money">
        <strong>{euro(price)}</strong>
        {cheaper > 0 && (
          <span>
            <s>{euro(regularPrice)}</s> −{cheaper} %
          </span>
        )}
        {unitPrice(perUnit, unit) && <span>{unitPrice(perUnit, unit)}</span>}
      </div>
    </li>
  );
}
