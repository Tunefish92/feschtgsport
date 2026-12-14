import { useState, type FormEvent } from "react";
import { api, errorText, urls } from "../api/client";
import type { JobState, Product, TryResult } from "../api/types";
import { PriceRow } from "../components/PriceRow";
import { count, fileSize, fullName } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useAction } from "./useAction";

/** Shows a few fresh records of one source without storing them. */
function TrySource({ names }: { names: string[] }) {
  const [source, setSource] = useState("");
  const [raw, setRaw] = useState(false);
  const [result, setResult] = useState<TryResult | null>(null);
  const { busy, error, run } = useAction();

  /** Asks the source; its own error is part of the result. */
  function submit(event: FormEvent) {
    event.preventDefault();
    setResult(null);
    void run(async () => setResult(await api.trySource(source || names[0], 3, raw)));
  }

  return (
    <form className="panel" onSubmit={submit}>
      <h2>Quelle ausprobieren</h2>
      <p className="muted">Holt drei Einträge und zeigt sie an. Gespeichert wird nichts.</p>
      <div className="inline">
        <label className="field">
          <span>Quelle</span>
          <select value={source || names[0]} onChange={(event) => setSource(event.target.value)}>
            {names.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={raw} onChange={(event) => setRaw(event.target.checked)} />
          mit Originalantwort
        </label>
        <button type="submit" className="button" disabled={busy || names.length === 0}>
          {busy ? "Wird abgefragt …" : "Abfragen"}
        </button>
      </div>
      <div aria-live="polite">
        {error ? <p className="problem">{errorText(error)}</p> : null}
        {result && (
          <p className={result.error ? "problem" : "muted"}>
            {result.error ?? `${result.records.length} Einträge, ${result.requests} Abfragen`}
          </p>
        )}
      </div>
      {result && result.records.length > 0 && (
        <pre className="scroll" tabIndex={0}>
          {JSON.stringify(result.records, null, 2)}
        </pre>
      )}
    </form>
  );
}

/** Searches a chain's shop directly, for prices newer than the last collection. */
function LiveSearch({ names }: { names: string[] }) {
  const [source, setSource] = useState("");
  const [text, setText] = useState("");
  const [found, setFound] = useState<Product[] | null>(null);
  const { busy, error, run } = useAction();

  /** One search at the chain. */
  function submit(event: FormEvent) {
    event.preventDefault();
    setFound(null);
    void run(async () => setFound(await api.live(source || names[0], text.trim())));
  }

  return (
    <form className="panel" onSubmit={submit}>
      <h2>Direkt im Shop suchen</h2>
      <div className="inline">
        <label className="field">
          <span>Shop</span>
          <select value={source || names[0]} onChange={(event) => setSource(event.target.value)}>
            {names.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Suchwort</span>
          <input
            type="search"
            value={text}
            required
            maxLength={100}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <button type="submit" className="button" disabled={busy || !text.trim()}>
          {busy ? "Wird gesucht …" : "Suchen"}
        </button>
      </div>
      <div aria-live="polite">
        {error ? <p className="problem">{errorText(error)}</p> : null}
        {found?.length === 0 && <p>Nichts gefunden.</p>}
      </div>
      {found && found.length > 0 && (
        <ol className="rows">
          {found.map((product) => (
            <PriceRow
              key={product.id}
              image={product.image}
              title={fullName(product.brand, product.name)}
              details={[product.chainName, product.sizeText]}
              price={product.price}
              regularPrice={product.regularPrice}
              unitPrice={product.unitPrice}
              unit={product.unit}
            />
          ))}
        </ol>
      )}
    </form>
  );
}

/** Adds the price history that heisse-preise.io has collected since 2022; asks first, the download is large. */
function ImportHistory({ state, onState }: { state: JobState | null; onState: (state: JobState) => void }) {
  const [asking, setAsking] = useState(false);
  const { busy, error, run } = useAction();
  const running = state?.job?.running ?? false;
  return (
    <section className="panel">
      <h2>Alte Preise einlesen</h2>
      <p className="muted">
        Holt die gesammelten Preise von heisse-preise.io, damit der Preisverlauf weiter zurückreicht. Der Download hat
        einige hundert MB und wird danach gelöscht. Einmal genügt.
      </p>
      <div className="buttons">
        {asking ? (
          <>
            <button
              type="button"
              className="button button-main"
              disabled={busy || running}
              onClick={() =>
                void run(async () => onState(await api.importHistory())).then((worked) => worked && setAsking(false))
              }
            >
              Ja, herunterladen
            </button>
            <button type="button" className="button" onClick={() => setAsking(false)}>
              Doch nicht
            </button>
          </>
        ) : (
          <button type="button" className="button" disabled={running} onClick={() => setAsking(true)}>
            Einlesen …
          </button>
        )}
      </div>
      {state?.job?.kind === "import" && <p>{state.job.message ?? "Läuft …"}</p>}
      {error ? <p className="problem">{errorText(error)}</p> : null}
    </section>
  );
}

/** Where the data lies and how much there is. */
function DatabaseInfo() {
  const { data } = useApi(urls.database);
  if (!data) {
    return null;
  }
  return (
    <section className="panel">
      <h2>Datenbank</h2>
      <dl className="facts">
        <div>
          <dt>Größe</dt>
          <dd>{fileSize(data.bytes)}</dd>
        </div>
        <div>
          <dt>Artikel</dt>
          <dd>{count(data.products)}</dd>
        </div>
        <div>
          <dt>Gespeicherte Preise</dt>
          <dd>{count(data.prices)}</dd>
        </div>
      </dl>
      <p className="muted">
        Datei auf dem Server: <code>{data.path}</code>
      </p>
    </section>
  );
}

/** Things needed now and then: trying sources, searching shops, importing, the API. */
export function Tools({ state, onState }: { state: JobState | null; onState: (state: JobState) => void }) {
  const { data } = useApi(urls.sources);
  const names = (data ?? []).map((source) => source.name);
  const shops = (data ?? []).filter((source) => source.kind === "catalog").map((source) => source.name);
  return (
    <>
      <TrySource names={names} />
      <LiveSearch names={shops} />
      <ImportHistory state={state} onState={onState} />
      <DatabaseInfo />
      <section className="panel">
        <h2>API</h2>
        <p className="muted">
          Alles auf diesen Seiten geht auch aus eigenen Programmen. Die Beschreibung zeigt jede Adresse und lässt sie
          ausprobieren.
        </p>
        <a className="button" href="/api/docs" target="_blank" rel="noreferrer">
          API-Beschreibung öffnen
        </a>
      </section>
    </>
  );
}
