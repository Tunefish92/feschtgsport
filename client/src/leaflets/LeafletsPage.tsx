import { urls } from "../api/client";
import type { ChainCount, LeafletSummary } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { Link } from "../components/Link";
import { ErrorNote, Note } from "../components/Message";
import { PageHead } from "../components/PageHead";
import { CardSkeletons } from "../components/Skeleton";
import { compare } from "../lib/format";
import { useQuery } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";
import { LeafletCard } from "./LeafletCard";

/** The chains that have a leaflet, with their number, sorted by name. */
function countChains(leaflets: LeafletSummary[]): ChainCount[] {
  const chains = new Map<string, ChainCount>();
  for (const leaflet of leaflets) {
    const entry = chains.get(leaflet.chain) ?? { chain: leaflet.chain, name: leaflet.chainName, count: 0 };
    entry.count += 1;
    chains.set(leaflet.chain, entry);
  }
  return [...chains.values()].sort((first, second) => compare(first.name, second.name));
}

/** Every current and coming leaflet. */
export function LeafletsPage() {
  useTitle("Flugblätter");
  const { data, error, reload } = useApi(urls.leaflets);
  const [chain, setChain] = useQuery("kette");
  const head = (
    <PageHead
      icon="leaflet"
      label="Flugblätter"
      title={
        <>
          Durchblättern <span className="accent-text">wie auf Papier</span>
        </>
      }
    >
      Alle Flugblätter, die jetzt gelten oder bald beginnen.
    </PageHead>
  );
  if (!data) {
    return (
      <>
        {head}
        {error ? <ErrorNote error={error} retry={reload} /> : <CardSkeletons className="covers" />}
      </>
    );
  }
  if (data.leaflets.length === 0) {
    return (
      <>
        {head}
        <Note>
          Noch keine Flugblätter da. In der <Link href="/verwaltung">Verwaltung</Link> lässt sich die erste Sammlung
          starten.
        </Note>
      </>
    );
  }
  const shown = data.leaflets.filter((leaflet) => !chain || leaflet.chain === chain);
  const groups = [
    { title: "Gilt jetzt", leaflets: shown.filter((leaflet) => !leaflet.upcoming) },
    { title: "Demnächst", leaflets: shown.filter((leaflet) => leaflet.upcoming) },
  ];
  return (
    <>
      {head}
      <ChainFilter chains={countChains(data.leaflets)} value={chain} onChange={setChain} />
      {shown.length === 0 && <Note>Diese Kette hat gerade kein Flugblatt.</Note>}
      {groups
        .filter((group) => group.leaflets.length > 0)
        .map((group, position) => (
          <section className="group" key={group.title}>
            <div className="group-head">
              <h2>{group.title}</h2>
              <span className="muted">
                {group.leaflets.length} {group.leaflets.length === 1 ? "Flugblatt" : "Flugblätter"}
              </span>
            </div>
            <ol className="covers">
              {group.leaflets.map((leaflet, index) => (
                <LeafletCard
                  key={`${leaflet.source}/${leaflet.id}`}
                  leaflet={leaflet}
                  eager={position === 0 && index < 4}
                />
              ))}
            </ol>
          </section>
        ))}
    </>
  );
}
