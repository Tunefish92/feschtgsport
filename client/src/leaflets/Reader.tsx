import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { errorText, urls } from "../api/client";
import type { LeafletDetail } from "../api/types";
import { Icon } from "../components/Icon";
import { Link } from "../components/Link";
import { euro, fullName, todayIso, validity } from "../lib/format";
import { navigate } from "../lib/router";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";
import { FlipBook, type FlipBookHandle } from "./FlipBook";
import { pageLabel } from "./layout";
import { openPages, type LeafletPages } from "./pages";
import { ZoomedPage } from "./ZoomedPage";

/** The products a chain says are printed in the leaflet. */
function PrintedProducts({ leaflet }: { leaflet: LeafletDetail }) {
  const { data, error } = useApi(urls.leafletOffers(leaflet.source, leaflet.id));
  return (
    <aside className="printed" aria-label="Produkte in diesem Flugblatt">
      {error ? <p>{errorText(error)}</p> : null}
      <ol>
        {(data ?? []).map((offer) => (
          <li key={offer.id}>
            <span>{fullName(offer.brand, offer.title)}</span>
            <strong>{euro(offer.price)}</strong>
          </li>
        ))}
      </ol>
    </aside>
  );
}

/** The pages with everything to turn and enlarge them. */
function Book({ leaflet }: { leaflet: LeafletDetail }) {
  const [pages, setPages] = useState<LeafletPages | "none" | "failed" | null>(null);
  const [view, setView] = useState({ page: 0, spread: false });
  const [zoomed, setZoomed] = useState(false);
  const book = useRef<FlipBookHandle>(null);

  useEffect(() => {
    let left = false;
    let opened: LeafletPages | null = null;
    openPages(leaflet)
      .then((found) => {
        opened = found;
        if (left) {
          found?.close();
        } else {
          setPages(found ?? "none");
        }
      })
      .catch(() => !left && setPages("failed"));
    return () => {
      left = true;
      opened?.close();
    };
  }, [leaflet]);

  if (pages === "none" || pages === "failed") {
    return (
      <div className="reader-pages">
        <p className="stage-note">
          {pages === "none"
            ? "Dieses Flugblatt lässt sich hier nicht durchblättern."
            : "Das Flugblatt lässt sich gerade nicht laden."}
          {leaflet.url && (
            <a href={leaflet.url} target="_blank" rel="noreferrer">
              Beim Händler öffnen
            </a>
          )}
        </p>
      </div>
    );
  }

  const total = pages?.count ?? 0;
  const atEnd = view.page >= total - (view.spread && !zoomed && view.page > 0 ? 2 : 1);

  /** One page (or spread) on or back; enlarged pages go one at a time. */
  function turn(step: 1 | -1) {
    if (zoomed) {
      setView((old) => ({ ...old, page: Math.min(total - 1, Math.max(0, old.page + step)) }));
    } else if (step === 1) {
      book.current?.next();
    } else {
      book.current?.previous();
    }
  }

  /** Arrow keys turn pages; enlarged, up and down are left for scrolling. */
  function onKey(event: KeyboardEvent) {
    const step = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }[event.key];
    if (step && total > 0 && !(zoomed && event.key.startsWith("Page"))) {
      event.preventDefault();
      turn(step as 1 | -1);
    }
  }

  return (
    <div className="reader-pages" onKeyDown={onKey}>
      {pages === null ? (
        <div className="stage stage-waiting" aria-busy="true">
          {leaflet.cover && <img src={leaflet.cover} alt="" width={240} height={320} />}
          <p>Seiten werden geladen …</p>
        </div>
      ) : zoomed ? (
        <ZoomedPage pages={pages} page={view.page} />
      ) : (
        <FlipBook ref={book} pages={pages} page={view.page} onPage={(page, spread) => setView({ page, spread })} />
      )}
      <div className="reader-controls">
        <button
          type="button"
          className="turn"
          aria-label="Zurückblättern"
          disabled={view.page <= 0}
          onClick={() => turn(-1)}
        >
          <Icon name="left" />
        </button>
        <span className="reader-counter" aria-live="polite">
          {total > 0 && pageLabel(view.page, total, view.spread && !zoomed)}
        </span>
        <button type="button" className="turn" aria-label="Weiterblättern" disabled={atEnd} onClick={() => turn(1)}>
          <Icon name="right" />
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={zoomed ? "Ganze Seite zeigen" : "Seite vergrößern"}
          aria-pressed={zoomed}
          disabled={total === 0}
          onClick={() => setZoomed(!zoomed)}
        >
          <Icon name={zoomed ? "zoomOut" : "zoomIn"} />
        </button>
      </div>
    </div>
  );
}

/** The full-screen reader for one leaflet; closing it goes back to the overview. */
export function Reader({ source, id }: { source: string; id: string }) {
  const { data: leaflet, error } = useApi(urls.leaflet(source, id));
  const [showProducts, setShowProducts] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const title = leaflet ? `${leaflet.chainName} ${leaflet.title}` : "Flugblatt";
  useTitle(title);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  /** The overview is below the dialog, so closing only changes the address. */
  function close() {
    navigate(`/flugblaetter${location.search}`);
  }

  return (
    <dialog
      className="reader"
      ref={dialog}
      aria-labelledby="reader-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <div className="reader-bar">
        <div className="reader-heading">
          <h2 id="reader-title">{title}</h2>
          {leaflet && (
            <p>
              {[validity(leaflet.validFrom, leaflet.validTo, todayIso()), leaflet.region].filter(Boolean).join(", ")}
            </p>
          )}
        </div>
        <button type="button" className="icon-button" aria-label="Schließen" onClick={close}>
          <Icon name="close" />
        </button>
        {leaflet && (
          <div className="reader-actions">
            {leaflet.offers > 0 ? (
              <button
                type="button"
                className="chip"
                aria-expanded={showProducts}
                onClick={() => setShowProducts(!showProducts)}
              >
                Produkte ({leaflet.offers})
              </button>
            ) : (
              <Link className="chip" href={`/aktionen?kette=${encodeURIComponent(leaflet.chain)}`}>
                Aktionen dieser Kette
              </Link>
            )}
            {leaflet.pdf && (
              <a className="chip" href={leaflet.pdf} target="_blank" rel="noreferrer">
                PDF
              </a>
            )}
            {leaflet.url && (
              <a className="chip" href={leaflet.url} target="_blank" rel="noreferrer">
                Beim Händler
              </a>
            )}
          </div>
        )}
      </div>
      <div className="reader-body">
        {leaflet ? (
          <Book leaflet={leaflet} key={`${source}/${id}`} />
        ) : (
          <div className="reader-pages">
            <p className="stage-note">{error ? errorText(error) : "Wird geöffnet …"}</p>
          </div>
        )}
        {leaflet && showProducts && <PrintedProducts leaflet={leaflet} />}
      </div>
    </dialog>
  );
}
