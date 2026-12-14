import type { ReactNode } from "react";
import { ApiError, urls } from "../api/client";
import type { PricePoint } from "../api/types";
import { ChainBadge } from "../components/ChainBadge";
import { Icon } from "../components/Icon";
import { Link } from "../components/Link";
import { ErrorNote } from "../components/Message";
import { Picture } from "../components/Picture";
import { BlankPicture } from "../components/PriceCard";
import { discount, euro, fullName, longDate, unitPrice } from "../lib/format";
import { route } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";
import { PriceChart } from "./PriceChart";

/** Lowest and highest price with their first day. */
function Extremes({ history }: { history: PricePoint[] }) {
  const priced = history.filter((point) => point.price !== null);
  if (priced.length < 2) {
    return null;
  }
  const lowest = priced.reduce((best, point) => (point.price! < best.price! ? point : best));
  const highest = priced.reduce((best, point) => (point.price! > best.price! ? point : best));
  return (
    <dl className="stats">
      <div className="stat">
        <dt>Am günstigsten</dt>
        <dd>
          {euro(lowest.price)} <small>ab {longDate(lowest.date)}</small>
        </dd>
      </div>
      <div className="stat">
        <dt>Am teuersten</dt>
        <dd>
          {euro(highest.price)} <small>ab {longDate(highest.date)}</small>
        </dd>
      </div>
    </dl>
  );
}

/** Every price change as a table: the same numbers as the chart. */
function HistoryTable({ history }: { history: PricePoint[] }) {
  return (
    <details className="history">
      <summary>Alle Preisänderungen ({history.length})</summary>
      <table>
        <thead>
          <tr>
            <th scope="col">Ab</th>
            <th scope="col" className="number">
              Preis
            </th>
            <th scope="col" className="number">
              Normalpreis
            </th>
            <th scope="col">Aktion</th>
          </tr>
        </thead>
        <tbody>
          {[...history].reverse().map((point) => (
            <tr key={point.date}>
              <td>{longDate(point.date)}</td>
              <td className="number">{euro(point.price)}</td>
              <td className="number">{euro(point.regularPrice)}</td>
              <td>{point.onPromotion ? "ja" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

/** One article: today's price, how it changed, and what it costs elsewhere. */
export function ProductPage({ chain, id }: { chain: string; id: string }) {
  const { data, error, loading, reload } = useApi(urls.product(chain, id));
  const name = data ? fullName(data.product.brand, data.product.name) : "Artikel";
  useTitle(name);

  const back: ReactNode = (
    <p className="back">
      <Link href={`/preise${location.search}`}>
        <Icon name="left" /> Zur Suche
      </Link>
    </p>
  );
  if (!data || error || data.product.chain !== chain || data.product.id !== id) {
    const missing = error instanceof ApiError && error.status === 404;
    return (
      <>
        {back}
        {error && !loading ? (
          <ErrorNote error={error} retry={missing ? undefined : reload} />
        ) : (
          <div className="panel skeleton loading" aria-busy="true" />
        )}
      </>
    );
  }

  const { product, history, elsewhere } = data;
  const cheaper = discount(product.price, product.regularPrice);
  return (
    <article className="product">
      {back}
      <section className="panel product-head">
        <div className="product-picture">
          <Picture src={product.image} width={328} height={328} eager fallback={<BlankPicture />} />
        </div>
        <div>
          <p className="product-chain">
            <ChainBadge chain={product.chain} name={product.chainName} />
          </p>
          <h1>{name}</h1>
          <p className="muted">
            {[product.sizeText, product.category?.split(" / ").at(-1)].filter(Boolean).join(" · ")}
          </p>
          <p className="product-price">
            <strong>{euro(product.price)}</strong>
            {cheaper > 0 && (
              <>
                <span className="saving">−{cheaper} %</span>
                <span className="muted">
                  statt <s>{euro(product.regularPrice)}</s>
                </span>
              </>
            )}
            <span className="muted">{unitPrice(product.unitPrice, product.unit)}</span>
          </p>
          {product.promotionText && <p className="product-extra">{product.promotionText}</p>}
          {product.loyaltyPrice !== null && (
            <p className="product-extra">Mit Kundenkarte {euro(product.loyaltyPrice)}</p>
          )}
          {product.url && (
            <div className="buttons">
              <a className="button button-main" href={product.url} target="_blank" rel="noreferrer">
                Im Shop ansehen <Icon name="arrow" />
              </a>
            </div>
          )}
        </div>
      </section>

      <section className="panel">
        <h2>Preisverlauf</h2>
        {history.length > 1 ? (
          <PriceChart history={history} until={product.lastSeen} />
        ) : (
          <p className="muted">
            Seit {longDate(product.firstSeen)} unverändert. Sobald sich der Preis ändert, steht hier der Verlauf.
          </p>
        )}
        <Extremes history={history} />
        {history.length > 1 && <HistoryTable history={history} />}
        <p className="muted">Zuletzt gesehen am {longDate(product.lastSeen)}.</p>
      </section>

      {elsewhere.length > 0 && (
        <section className="panel">
          <h2>Derselbe Artikel anderswo</h2>
          <ul className="elsewhere">
            {elsewhere.map((other) => (
              <li key={`${other.chain}/${other.id}`}>
                <Link href={route("preise", other.chain, other.id)}>
                  <ChainBadge chain={other.chain} name={other.chainName} />
                  <strong>{euro(other.price)}</strong>
                  {other.onPromotion && <small>in Aktion</small>}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
