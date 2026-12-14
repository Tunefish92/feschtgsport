import { useEffect, useState } from "react";
import { query, urls } from "../api/client";
import type { Product } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { Link } from "../components/Link";
import { ListControls } from "../components/ListControls";
import { ErrorNote, Note } from "../components/Message";
import { MoreButton } from "../components/MoreButton";
import { PriceRow } from "../components/PriceRow";
import { count, fullName } from "../lib/format";
import { route, useQuery } from "../lib/router";
import { useApi, usePaged } from "../lib/useApi";
import { useDebounced } from "../lib/useDebounced";
import { useTitle } from "../lib/useTitle";

const SORTS = {
  relevance: "Passendste zuerst",
  unit_price: "Grundpreis",
  price: "Preis",
  name: "Name",
};

/** The articles that match the search, of all chains in one list. */
function Results({ text }: { text: string }) {
  const [chain, setChain] = useQuery("kette");
  const [sort] = useQuery("sort");
  const [old] = useQuery("alt");
  const list = usePaged<Product>(`/api/products${query({ q: text, chain, sort, old: old === "1" })}`);
  if (!list.page) {
    return list.error ? <ErrorNote error={list.error} /> : <div className="loading" aria-busy="true" />;
  }
  return (
    <>
      <ChainFilter chains={list.page.chains} value={chain} onChange={setChain} />
      {list.error ? <ErrorNote error={list.error} /> : null}
      {list.page.total === 0 && !list.loading && (
        <Note>Kein Artikel für „{text}“. Vielleicht hilft eine andere Schreibweise oder Kette.</Note>
      )}
      <ol className="rows" aria-busy={list.loading}>
        {list.page.items.map((product) => (
          <PriceRow
            key={`${product.chain}/${product.id}`}
            image={product.image}
            title={
              <Link href={route("preise", product.chain, product.id) + location.search}>
                {fullName(product.brand, product.name)}
              </Link>
            }
            details={[
              product.chainName,
              product.sizeText,
              product.onPromotion && (product.promotionText || "in Aktion"),
            ]}
            price={product.price}
            regularPrice={product.regularPrice}
            unitPrice={product.unitPrice}
            unit={product.unit}
          />
        ))}
      </ol>
      {list.page.total > 0 && (
        <MoreButton shown={list.page.items.length} total={list.page.total} busy={list.loadingMore} more={list.more} />
      )}
    </>
  );
}

/** Search across the assortments of all chains. */
export function PricesPage() {
  useTitle("Preise");
  const [saved, save] = useQuery("q");
  const [sort, setSort] = useQuery("sort");
  const [old, setOld] = useQuery("alt");
  const [text, setText] = useState(saved);
  const settled = useDebounced(text.trim());
  const { data: status } = useApi(urls.status);
  useEffect(() => save(settled), [settled, save]);

  return (
    <>
      <h1 className="visually-hidden">Preise</h1>
      <ListControls
        query={text}
        onQuery={setText}
        placeholder="Artikel suchen, z. B. Vollmilch 1l"
        sort={sort || "relevance"}
        sorts={SORTS}
        onSort={(value) => setSort(value === "relevance" ? "" : value)}
      >
        <label className="check">
          <input type="checkbox" checked={old === "1"} onChange={(event) => setOld(event.target.checked ? "1" : "")} />
          auch nicht mehr gelistete
        </label>
      </ListControls>
      {settled ? (
        <Results text={settled} />
      ) : (
        <Note>
          {status && status.products > 0
            ? `${count(status.products)} Artikel gespeichert. Ein Suchwort zeigt die Preise aller Ketten nebeneinander, jeder Artikel hat seinen Preisverlauf.`
            : "Noch keine Artikel gespeichert. In der Verwaltung lässt sich die erste Sammlung starten."}
        </Note>
      )}
    </>
  );
}
