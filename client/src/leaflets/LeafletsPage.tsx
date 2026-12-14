import { urls } from "../api/client";
import type { ChainCount, LeafletSummary } from "../api/types";
import { ChainFilter } from "../components/ChainFilter";
import { Link } from "../components/Link";
import { ErrorNote, Note } from "../components/Message";
import { Picture } from "../components/Picture";
import { compare, shortDate } from "../lib/format";
import { route, useQuery } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";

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

/** One leaflet as a cover with its dates. */
function LeafletCard({ leaflet, eager }: { leaflet: LeafletSummary; eager: boolean }) {
  return (
    <li>
      <Link className="leaflet" href={route("flugblatt", leaflet.source, leaflet.id)}>
        <span className="cover">
          <Picture
            src={leaflet.cover}
            width={240}
            height={320}
            eager={eager}
            fallback={<span className="cover-blank">{leaflet.chainName}</span>}
          />
          {leaflet.isNew && <span className="cover-new">Neu</span>}
        </span>
        <span className="leaflet-chain">{leaflet.chainName}</span>
        <span className="leaflet-title">{leaflet.title}</span>
        <span className="leaflet-when">
          {leaflet.upcoming && leaflet.validFrom ? (
            <span className="tag">ab {shortDate(leaflet.validFrom)}</span>
          ) : (
            <span>{leaflet.validTo ? `bis ${shortDate(leaflet.validTo)}` : "solange der Vorrat reicht"}</span>
          )}
          {leaflet.pages ? <span className="muted">{leaflet.pages} Seiten</span> : null}
        </span>
      </Link>
    </li>
  );
}

/** The start page: every current and coming leaflet. */
export function LeafletsPage() {
  useTitle("");
  const { data, error, reload } = useApi(urls.leaflets);
  const [chain, setChain] = useQuery("kette");
  if (!data) {
    return error ? <ErrorNote error={error} retry={reload} /> : <div className="loading" aria-busy="true" />;
  }
  if (data.leaflets.length === 0) {
    return (
      <Note>
        Noch keine Flugblätter da. In der <Link href="/verwaltung">Verwaltung</Link> lässt sich die erste Sammlung
        starten.
      </Note>
    );
  }
  const shown = data.leaflets.filter((leaflet) => !chain || leaflet.chain === chain);
  const groups = [
    { title: "Gilt jetzt", leaflets: shown.filter((leaflet) => !leaflet.upcoming) },
    { title: "Demnächst", leaflets: shown.filter((leaflet) => leaflet.upcoming) },
  ];
  return (
    <>
      <h1 className="visually-hidden">Flugblätter</h1>
      <ChainFilter chains={countChains(data.leaflets)} value={chain} onChange={setChain} />
      {shown.length === 0 && <Note>Diese Kette hat gerade kein Flugblatt.</Note>}
      {groups
        .filter((group) => group.leaflets.length > 0)
        .map((group, position) => (
          <section className="group" key={group.title}>
            <h2>
              {group.title}{" "}
              <small>
                {group.leaflets.length} {group.leaflets.length === 1 ? "Flugblatt" : "Flugblätter"}
              </small>
            </h2>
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
