import { useEffect, useState } from "react";
import { query } from "../api/client";
import type { Offer } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { ListControls } from "../components/ListControls";
import { ErrorNote, Note } from "../components/Message";
import { MoreButton } from "../components/MoreButton";
import { PriceRow } from "../components/PriceRow";
import { fullName, todayIso, validity } from "../lib/format";
import { useQuery } from "../lib/router";
import { usePaged } from "../lib/useApi";
import { useDebounced } from "../lib/useDebounced";
import { useTitle } from "../lib/useTitle";

const SORTS = {
  relevance: "Passendste zuerst",
  discount: "Größter Rabatt",
  unit_price: "Grundpreis",
  price: "Preis",
  ending: "Endet bald",
};

/** Every promotion that runs now or starts within a week. */
export function OffersPage() {
  useTitle("Aktionen");
  const [saved, save] = useQuery("q");
  const [chain, setChain] = useQuery("kette");
  const [sort, setSort] = useQuery("sort");
  const [text, setText] = useState(saved);
  const settled = useDebounced(text.trim());
  useEffect(() => save(settled), [settled, save]);

  const list = usePaged<Offer>(`/api/offers${query({ q: settled, chain, sort })}`);
  const today = todayIso();
  return (
    <>
      <h1 className="visually-hidden">Aktionen</h1>
      <ListControls
        query={text}
        onQuery={setText}
        placeholder="Aktion suchen, z. B. Butter"
        sort={sort || "relevance"}
        sorts={SORTS}
        onSort={(value) => setSort(value === "relevance" ? "" : value)}
      />
      {list.page && <ChainFilter chains={list.page.chains} value={chain} onChange={setChain} />}
      {list.error ? <ErrorNote error={list.error} /> : null}
      {list.page && list.page.total === 0 && !list.loading && (
        <Note>
          {settled
            ? `Keine aktuelle Aktion für „${settled}“. Vielleicht hilft eine andere Schreibweise oder Kette.`
            : "Gerade sind keine Aktionen gespeichert."}
        </Note>
      )}
      {!list.page && !list.error && <div className="loading" aria-busy="true" />}
      {list.page && list.page.total > 0 && (
        <>
          <ol className="rows" aria-busy={list.loading}>
            {list.page.items.map((offer) => {
              const name = fullName(offer.brand, offer.title);
              return (
                <PriceRow
                  key={`${offer.source}/${offer.id}`}
                  image={offer.image}
                  title={
                    offer.url ? (
                      <a href={offer.url} target="_blank" rel="noreferrer">
                        {name}
                      </a>
                    ) : (
                      name
                    )
                  }
                  details={[
                    offer.chainName,
                    validity(offer.validFrom, offer.validTo, today),
                    offer.sizeText,
                    offer.requiresLoyalty && "mit Kundenkarte",
                    offer.conditions,
                  ]}
                  price={offer.price}
                  regularPrice={offer.regularPrice}
                  unitPrice={offer.unitPrice}
                  unit={offer.unit}
                />
              );
            })}
          </ol>
          <MoreButton shown={list.page.items.length} total={list.page.total} busy={list.loadingMore} more={list.more} />
        </>
      )}
    </>
  );
}
