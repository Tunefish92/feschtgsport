import { urls } from "../api/client";
import type { Basket, BasketLine, BasketTotal } from "../api/types";
import { ChainBadge } from "../components/ChainBadge";
import { Link } from "../components/Link";
import { ErrorNote, Note } from "../components/Message";
import { PageHead } from "../components/PageHead";
import { chainStyle } from "../lib/chains";
import { euro, fullName } from "../lib/format";
import { route } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";
import { PricesTabs } from "./PricesTabs";

/** The chains side by side: what the lines they all sell cost, and how many lines each has. */
function Totals({ basket }: { basket: Basket }) {
  const compared = basket.chains.filter((total) => total.sharedTotal !== null);
  const cheapest = compared[0]?.sharedTotal ?? null;
  return (
    <section className="panel">
      <h2>Wer ist am günstigsten?</h2>
      <p className="muted">
        {compared.length > 1
          ? `Verglichen werden die ${basket.shared} Artikel, die jede dieser Ketten führt, zum heutigen Preis.`
          : "Für einen Vergleich braucht es mindestens zwei Ketten mit genug Artikeln aus dem Warenkorb."}
      </p>
      <ol className="basket-totals">
        {basket.chains.map((total: BasketTotal, place) => {
          const compared = total.sharedTotal !== null;
          const extra = compared && cheapest !== null ? total.sharedTotal! - cheapest : 0;
          return (
            <li key={total.chain} style={chainStyle(total.chain)}>
              <span className="basket-place">{compared ? place + 1 : ""}</span>
              <ChainBadge chain={total.chain} name={total.name} />
              <span className="basket-sum">
                <strong>{euro(compared ? total.sharedTotal : total.total)}</strong>
                <small>
                  {[
                    extra > 0.005 ? `+ ${euro(extra)}` : null,
                    compared
                      ? `führt ${total.found} von ${basket.lines.length}`
                      : `nur ${total.found} von ${basket.lines.length} Artikeln`,
                    total.regularTotal > total.total + 0.005
                      ? `${euro(total.regularTotal - total.total)} gespart durch Aktionen`
                      : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** One line of the basket: the cheapest article of every chain for it. */
function Line({ line }: { line: BasketLine }) {
  return (
    <li className="panel basket-line">
      <h3>
        {line.label} <small>{line.sizeText}</small>
      </h3>
      {line.prices.length === 0 ? (
        <p className="muted">Bei keiner Kette gefunden.</p>
      ) : (
        <ol className="basket-prices">
          {line.prices.map((price, place) => (
            <li key={price.chain}>
              <Link href={route("preise", price.product.chain, price.product.id)}>
                <ChainBadge chain={price.chain} name={price.product.chainName} />
                <span className="basket-article">
                  <span>{fullName(price.product.brand, price.product.name)}</span>
                  <small>
                    {[price.product.sizeText, price.cost < price.regularCost ? "in Aktion" : null]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </span>
                <span className={place === 0 ? "basket-cost basket-best" : "basket-cost"}>
                  {euro(price.cost)}
                  {price.cost < price.regularCost && <s>{euro(price.regularCost)}</s>}
                </span>
              </Link>
            </li>
          ))}
        </ol>
      )}
    </li>
  );
}

/** Everyday goods at every chain: the cheapest fitting article of each, and what the whole basket costs. */
export function BasketPage() {
  useTitle("Warenkorb");
  const { data, error, reload } = useApi(urls.basket);
  return (
    <>
      <PageHead
        icon="basket"
        label="Preise"
        title={
          <>
            Der <span className="accent-text">Warenkorb</span> im Vergleich
          </>
        }
      >
        Alltägliche Einkäufe bei jeder Kette: der günstigste passende Artikel, umgerechnet auf dieselbe Menge. Packungen
        von der halben bis zur doppelten Größe zählen mit.
      </PageHead>
      <PricesTabs active="warenkorb" />
      {error ? <ErrorNote error={error} retry={reload} /> : null}
      {!data && !error && <div className="panel skeleton loading" aria-busy="true" />}
      {data && data.chains.length === 0 && (
        <Note>Noch keine Artikel gespeichert. In der Verwaltung lässt sich die erste Sammlung starten.</Note>
      )}
      {data && data.chains.length > 0 && (
        <>
          <Totals basket={data} />
          <ol className="basket-lines">
            {data.lines.map((line) => (
              <Line key={line.label} line={line} />
            ))}
          </ol>
        </>
      )}
    </>
  );
}
