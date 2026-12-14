import type { LeafletSummary } from "../api/types";
import { ChainBadge } from "../components/ChainBadge";
import { Link } from "../components/Link";
import { Picture } from "../components/Picture";
import { shortDate } from "../lib/format";
import { route } from "../lib/router";

/** One leaflet as a cover with its chain and dates; opens the reader. */
export function LeafletCard({ leaflet, eager = false }: { leaflet: LeafletSummary; eager?: boolean }) {
  return (
    <li className="card leaflet">
      <div className="card-picture">
        <Picture
          src={leaflet.cover}
          width={240}
          height={320}
          eager={eager}
          fallback={<span className="cover-blank">{leaflet.chainName}</span>}
        />
        {leaflet.isNew && <span className="saving">Neu</span>}
      </div>
      <div className="card-body">
        <ChainBadge chain={leaflet.chain} name={leaflet.chainName} />
        <h3>
          <Link href={route("flugblatt", leaflet.source, leaflet.id)}>{leaflet.title}</Link>
        </h3>
        <p className="leaflet-when">
          {leaflet.upcoming && leaflet.validFrom ? (
            <span className="soon">ab {shortDate(leaflet.validFrom)}</span>
          ) : (
            <span>{leaflet.validTo ? `bis ${shortDate(leaflet.validTo)}` : "solange der Vorrat reicht"}</span>
          )}
          {leaflet.pages ? <span className="muted">{leaflet.pages} Seiten</span> : null}
        </p>
      </div>
    </li>
  );
}
