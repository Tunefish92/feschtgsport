import { useEffect, useState } from "react";
import { query } from "../api/client";
import type { Offer } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { ListControls } from "../components/ListControls";
import { ErrorNote, Note } from "../components/Message";
import { MoreButton } from "../components/MoreButton";
import { PageHead } from "../components/PageHead";
import { OfferCard } from "../components/PriceCard";
import { CardSkeletons } from "../components/Skeleton";
import { todayIso } from "../lib/format";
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
  const [chosen, setSort] = useQuery("sort");
  const [text, setText] = useState(saved);
  const settled = useDebounced(text.trim());
  useEffect(() => save(settled), [settled, save]);

  // without a search word there is nothing to match, so the best discounts come first
  const standard = settled ? "relevance" : "discount";
  const sort = chosen || standard;
  const list = usePaged<Offer>(`/api/offers${query({ q: settled, chain, sort })}`);
  const today = todayIso();
  return (
    <>
      <PageHead
        icon="percent"
        label="Aktionen"
        title={
          <>
            Was gerade <span className="accent-text">weniger kostet</span>
          </>
        }
      >
        Alle Aktionen, die jetzt laufen oder in den nächsten sieben Tagen beginnen.
      </PageHead>
      <ListControls
        query={text}
        onQuery={setText}
        placeholder="Aktion suchen, z. B. Butter"
        sort={sort}
        sorts={SORTS}
        onSort={(value) => setSort(value === standard ? "" : value)}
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
      {!list.page && !list.error && <CardSkeletons count={15} />}
      {list.page && list.page.total > 0 && (
        <>
          <ol className="cards" aria-busy={list.loading}>
            {list.page.items.map((offer, index) => (
              <OfferCard key={`${offer.source}/${offer.id}`} offer={offer} today={today} eager={index < 4} />
            ))}
          </ol>
          <MoreButton shown={list.page.items.length} total={list.page.total} busy={list.loadingMore} more={list.more} />
        </>
      )}
    </>
  );
}
