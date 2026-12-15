import { useEffect, useState } from "react";
import { query } from "../api/client";
import type { Product } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { ListControls } from "../components/ListControls";
import { ErrorNote, Note } from "../components/Message";
import { MoreButton } from "../components/MoreButton";
import { PageHead } from "../components/PageHead";
import { Select } from "../components/Select";
import { ProductCard } from "../components/PriceCard";
import { CardSkeletons } from "../components/Skeleton";
import { useQuery } from "../lib/router";
import { usePaged } from "../lib/useApi";
import { useDebounced } from "../lib/useDebounced";
import { useTitle } from "../lib/useTitle";
import { PricesTabs } from "./PricesTabs";

// which prices to list: all, only promotions, or only articles at their normal price (the assortment)
const KINDS = { "": "Alle Preise", aktion: "Nur Aktionen", normal: "Nur Normalpreise" };

const SORTS = {
  relevance: "Passendste zuerst",
  discount: "Größter Rabatt",
  unit_price: "Grundpreis",
  price: "Preis",
  name: "Name",
};

/** Search across the assortments of all chains, every article as a card. */
export function PricesPage() {
  useTitle("Preise");
  const [saved, save] = useQuery("q");
  const [chain, setChain] = useQuery("kette");
  const [chosen, setSort] = useQuery("sort");
  const [old, setOld] = useQuery("alt");
  const [kind, setKind] = useQuery("preisart");
  const [text, setText] = useState(saved);
  const settled = useDebounced(text.trim());
  useEffect(() => save(settled), [settled, save]);

  // without a search word there is nothing to match, so the best discounts come first
  const standard = settled ? "relevance" : "discount";
  const sort = chosen || standard;
  const promotion = kind === "aktion" ? "true" : kind === "normal" ? "false" : null;
  const list = usePaged<Product>(`/api/products${query({ q: settled, chain, sort, old: old === "1", promotion })}`);
  return (
    <>
      <PageHead
        icon="tag"
        label="Preise"
        title={
          <>
            Ein Artikel, <span className="accent-text">alle Ketten</span>
          </>
        }
      >
        Ein Suchwort zeigt die Preise aller Ketten nebeneinander, eine Kette ohne Suchwort ihr ganzes Sortiment. Jeder
        Artikel hat seinen Preisverlauf und den Vergleich mit den anderen Ketten.
      </PageHead>
      <PricesTabs active="artikel" />
      <ListControls
        query={text}
        onQuery={setText}
        placeholder="Artikel suchen, z. B. Vollmilch 1l"
        sort={sort}
        sorts={SORTS}
        onSort={(value) => setSort(value === standard ? "" : value)}
      >
        <Select label="Preisart" value={kind in KINDS ? kind : ""} onChange={setKind}>
          {Object.entries(KINDS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <label className="check">
          <input type="checkbox" checked={old === "1"} onChange={(event) => setOld(event.target.checked ? "1" : "")} />
          auch nicht mehr gelistete
        </label>
      </ListControls>
      {list.page && <ChainFilter chains={list.page.chains} value={chain} onChange={setChain} />}
      {list.error ? <ErrorNote error={list.error} /> : null}
      {list.page && list.page.total === 0 && !list.loading && (
        <Note>
          {settled
            ? `Kein Artikel für „${settled}“. Vielleicht hilft eine andere Schreibweise oder Kette.`
            : "Noch keine Artikel gespeichert. In der Verwaltung lässt sich die erste Sammlung starten."}
        </Note>
      )}
      {!list.page && !list.error && <CardSkeletons count={15} />}
      {list.page && list.page.total > 0 && (
        <>
          <ol className="cards" aria-busy={list.loading}>
            {list.page.items.map((product) => (
              <ProductCard key={`${product.chain}/${product.id}`} product={product} search={location.search} />
            ))}
          </ol>
          <MoreButton shown={list.page.items.length} total={list.page.total} busy={list.loadingMore} more={list.more} />
        </>
      )}
    </>
  );
}
