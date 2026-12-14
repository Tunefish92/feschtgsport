import { useState, type FormEvent, type ReactNode } from "react";
import { urls } from "../api/client";
import type { ChainOverview, Dashboard, LeafletSummary, Offer, PriceChange, Status } from "../api/types";
import { ChainBadge } from "../components/ChainBadge";
import { Icon, type IconName } from "../components/Icon";
import { Link } from "../components/Link";
import { ErrorNote, Note } from "../components/Message";
import { Eyebrow } from "../components/PageHead";
import { Picture } from "../components/Picture";
import { OfferCard } from "../components/PriceCard";
import { CardSkeletons } from "../components/Skeleton";
import { LeafletCard } from "../leaflets/LeafletCard";
import { amount, count, discount, euro, fullName, moment, todayIso, validity } from "../lib/format";
import { follow, route } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";

const WORDS = ["Butter", "Milch", "Kaffee", "Eier", "Bier"];
const MOST_LEAFLETS = 12;

/** The first leaflet of every chain, so the start page isn't filled by one chain with many regions. */
function onePerChain(leaflets: LeafletSummary[]): LeafletSummary[] {
  const seen = new Set<string>();
  return leaflets.filter((leaflet) => {
    const first = !seen.has(leaflet.chain);
    seen.add(leaflet.chain);
    return first;
  });
}

/** How fresh the numbers are. */
function Freshness({ status }: { status: Status | null }) {
  const busy = status?.collecting ?? false;
  return (
    <p className={busy ? "hero-state hero-state-busy" : "hero-state"}>
      {!status
        ? "Stand wird geladen"
        : busy
          ? "Preise werden gerade aktualisiert"
          : status.lastCollected
            ? `Stand ${moment(status.lastCollected)}`
            : "Noch keine Daten"}
    </p>
  );
}

/** The question of the page, the search, and three of today's leaflets. */
function Hero({ status, leaflets }: { status: Status | null; leaflets: LeafletSummary[] }) {
  const [text, setText] = useState("");
  const fan = leaflets.filter((leaflet) => leaflet.cover).slice(0, 3);

  /** Opens the price page with the typed word. */
  function search(event: FormEvent) {
    event.preventDefault();
    const word = text.trim();
    follow(word ? `/preise?q=${encodeURIComponent(word)}` : "/preise");
  }

  return (
    <section className="hero">
      <div className="hero-sky" aria-hidden="true" />
      <div className="hero-text">
        <Freshness status={status} />
        <h1>
          Was ist heute <span className="accent-text">günstig?</span>
        </h1>
        <p className="hero-tagline">
          Preise, Aktionen und Flugblätter der österreichischen Supermärkte auf einen Blick.
        </p>
        <form className="hero-search" role="search" onSubmit={search}>
          <label className="search">
            <span className="visually-hidden">Artikel suchen</span>
            <Icon name="search" />
            <input
              type="search"
              value={text}
              placeholder="Artikel suchen"
              autoComplete="off"
              enterKeyHint="search"
              maxLength={100}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          <button type="submit" className="button button-main">
            Suchen
          </button>
        </form>
        <p className="hero-words">
          <span>Zum Beispiel:</span>
          {WORDS.map((word) => (
            <Link key={word} href={`/preise?q=${word}`}>
              {word}
            </Link>
          ))}
        </p>
      </div>
      <div className="fan">
        {fan.map((leaflet) => (
          <Link
            key={`${leaflet.source}/${leaflet.id}`}
            href={route("flugblatt", leaflet.source, leaflet.id)}
            aria-label={`${leaflet.chainName}: ${leaflet.title}`}
          >
            <Picture src={leaflet.cover} width={224} height={299} eager />
          </Link>
        ))}
      </div>
    </section>
  );
}

/** One number with its name; leads to the list behind it. */
function Figure({ icon, value, href, children }: { icon: IconName; value?: number; href: string; children: string }) {
  return (
    <li className="card figure">
      <span className="figure-icon">
        <Icon name={icon} />
      </span>
      <span>
        <strong>{value === undefined ? "…" : count(value)}</strong>
        <span>
          <Link href={href}>{children}</Link>
        </span>
      </span>
    </li>
  );
}

interface PartProps {
  icon: IconName;
  label: string;
  title: string;
  more?: { href: string; name: string };
  children: ReactNode;
}

/** A part of the page: label, title, a link to everything, and the content. */
function Part({ icon, label, title, more, children }: PartProps) {
  return (
    <section className="home-part">
      <div className="part-head">
        <div>
          <Eyebrow icon={icon}>{label}</Eyebrow>
          <h2>{title}</h2>
        </div>
        {more && (
          <Link className="part-link" href={more.href}>
            {more.name} <Icon name="arrow" />
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

interface MiniProps {
  item: Offer | PriceChange;
  title: ReactNode;
  price: ReactNode;
  note: ReactNode;
}

/** A row in one of the two small lists. */
function Mini({ item, title, price, note }: MiniProps) {
  return (
    <li>
      <span className="mini-picture">
        <Picture src={item.image} width={48} height={48} fallback={<Icon name="basket" />} />
      </span>
      <div>
        <h3>{title}</h3>
        <ChainBadge chain={item.chain} name={item.chainName} />
      </div>
      <p className="mini-price">
        <strong>{price}</strong>
        <span>{note}</span>
      </p>
    </li>
  );
}

/** Articles whose price went down within a week. */
function Cheaper({ data }: { data: Dashboard }) {
  return (
    <section className="panel">
      <Eyebrow icon="drop">Preisänderungen</Eyebrow>
      <h2>Billiger geworden</h2>
      {data.drops + data.rises > 0 ? (
        <p>
          In den letzten sieben Tagen sind {count(data.drops)} Preise gesunken und {count(data.rises)} gestiegen.
        </p>
      ) : (
        <p>Noch keine Änderungen. Ab dem zweiten Tag mit Daten stehen hier die Artikel, die billiger geworden sind.</p>
      )}
      {data.cheaper.length > 0 && (
        <ol className="mini">
          {data.cheaper.map((change) => (
            <Mini
              key={`${change.chain}/${change.id}`}
              item={change}
              title={<Link href={route("preise", change.chain, change.id)}>{fullName(change.brand, change.name)}</Link>}
              price={euro(change.price)}
              note={
                <>
                  vorher {amount(change.oldPrice)} <b>−{discount(change.price, change.oldPrice)} %</b>
                </>
              }
            />
          ))}
        </ol>
      )}
    </section>
  );
}

/** Good offers that are over by tomorrow. */
function Ending({ offers }: { offers: Offer[] }) {
  const today = todayIso();
  return (
    <section className="panel">
      <Eyebrow icon="clock">Läuft aus</Eyebrow>
      <h2>Nur noch heute oder morgen</h2>
      <p>{offers.length > 0 ? "Gute Aktionen, die bald vorbei sind." : "Gerade läuft keine größere Aktion aus."}</p>
      {offers.length > 0 && (
        <ol className="mini">
          {offers.map((offer) => {
            const name = fullName(offer.brand, offer.title);
            return (
              <Mini
                key={`${offer.source}/${offer.id}`}
                item={offer}
                title={
                  offer.url ? (
                    <a href={offer.url} target="_blank" rel="noreferrer">
                      {name}
                    </a>
                  ) : (
                    name
                  )
                }
                price={euro(offer.price)}
                note={
                  <>
                    {validity(offer.validFrom, offer.validTo, today)}{" "}
                    <b>−{discount(offer.price, offer.regularPrice)} %</b>
                  </>
                }
              />
            );
          })}
        </ol>
      )}
    </section>
  );
}

/** What there is of each chain; the bars compare the number of offers. */
function Chains({ chains }: { chains: ChainOverview[] }) {
  const most = Math.max(1, ...chains.map((entry) => entry.offers));
  return (
    <ul className="chain-tiles">
      {chains.map((entry) => {
        const list = entry.offers ? "aktionen" : entry.products ? "preise" : "flugblaetter";
        return (
          <li className="card chain-tile" key={entry.chain}>
            <div>
              <Link href={`/${list}?kette=${encodeURIComponent(entry.chain)}`}>
                <ChainBadge chain={entry.chain} name={entry.name} />
              </Link>
              <span>
                <strong>{count(entry.offers)}</strong> <small>Aktionen</small>
              </span>
            </div>
            <div className="bar" aria-hidden="true">
              <span style={{ width: `${(entry.offers / most) * 100}%` }} />
            </div>
            <p>
              {[
                entry.products > 0 && `${count(entry.products)} Artikel`,
                entry.leaflets > 0 && `${count(entry.leaflets)} ${entry.leaflets === 1 ? "Flugblatt" : "Flugblätter"}`,
              ]
                .filter(Boolean)
                .join(", ") || "nur Aktionen"}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

/** The start page: what is cheap today, across all chains. */
export function HomePage() {
  useTitle("");
  const { data: status } = useApi(urls.status, 60_000);
  const dashboard = useApi(urls.dashboard);
  const leaflets = useApi(urls.leaflets);
  const data = dashboard.data;
  const today = todayIso();
  const current = onePerChain((leaflets.data?.leaflets ?? []).filter((leaflet) => !leaflet.upcoming));
  const empty = data !== null && data.chains.length === 0;
  return (
    <>
      <Hero status={status} leaflets={current} />
      <ul className="figures">
        <Figure icon="tag" value={status?.products} href="/preise">
          Artikel mit Preis
        </Figure>
        <Figure icon="percent" value={status?.offers} href="/aktionen">
          laufende Aktionen
        </Figure>
        <Figure icon="leaflet" value={status?.leaflets} href="/flugblaetter">
          Flugblätter
        </Figure>
        <Figure icon="shop" value={data?.chains.length} href="/aktionen">
          Ketten im Vergleich
        </Figure>
      </ul>

      {dashboard.error && !data ? <ErrorNote error={dashboard.error} retry={dashboard.reload} /> : null}
      {empty && (
        <Note>
          Hier ist noch nichts gesammelt. In der <Link href="/verwaltung">Verwaltung</Link> startet „Alles“ die erste
          Sammlung; die ersten Ergebnisse sind nach wenigen Minuten da.
        </Note>
      )}

      {!empty && !(dashboard.error && !data) && (
        <Part
          icon="percent"
          label="Aktionen"
          title="Die größten Rabatte"
          more={{ href: "/aktionen", name: "Alle Aktionen" }}
        >
          {data ? (
            data.deals.length > 0 ? (
              <ol className="cards home-deals">
                {data.deals.map((offer) => (
                  <OfferCard key={`${offer.source}/${offer.id}`} offer={offer} today={today} />
                ))}
              </ol>
            ) : (
              <Note>Gerade sind keine Aktionen gespeichert.</Note>
            )
          ) : (
            <CardSkeletons className="cards home-deals" />
          )}
        </Part>
      )}

      {current.length > 0 && (
        <Part
          icon="leaflet"
          label="Flugblätter"
          title="Frisch aus dem Postkasten"
          more={{ href: "/flugblaetter", name: "Alle Flugblätter" }}
        >
          <ol className="rail">
            {current.slice(0, MOST_LEAFLETS).map((leaflet) => (
              <LeafletCard key={`${leaflet.source}/${leaflet.id}`} leaflet={leaflet} />
            ))}
          </ol>
        </Part>
      )}

      {data && !empty && (
        <>
          <div className="home-part home-pair">
            <Cheaper data={data} />
            <Ending offers={data.ending} />
          </div>
          <Part icon="shop" label="Ketten" title="Wer hat wie viel in Aktion?">
            <Chains chains={data.chains} />
          </Part>
        </>
      )}
    </>
  );
}
