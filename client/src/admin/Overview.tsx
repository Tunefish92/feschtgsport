import { api, errorText, urls } from "../api/client";
import type { Job, JobState, Kind } from "../api/types";
import { count, duration, moment } from "../lib/format";
import { KIND_NAMES } from "../lib/schedule";
import { useApi } from "../lib/useApi";
import { Badge } from "./Badge";
import { headline } from "./headline";
import { useAction } from "./useAction";

const KINDS = Object.keys(KIND_NAMES) as Kind[];

/** The running or last job with the progress of every source. */
function JobView({ job }: { job: Job }) {
  const failed = job.results.filter((result) => result.status === "error").length;
  return (
    <>
      <h2 aria-live="polite">{headline(job)}</h2>
      <p className="muted">
        {job.trigger === "schedule" ? "Vom Zeitplan gestartet" : "Von Hand gestartet"}, {moment(job.started)}
        {job.finished && `, Dauer ${duration(job.started, job.finished)}`}
        {!job.running && failed > 0 && `, ${failed} ${failed === 1 ? "Quelle" : "Quellen"} mit Fehler`}
      </p>
      {job.message && <p>{job.message}</p>}
      {job.error && job.error !== "cancelled" && <p className="problem">{job.error}</p>}
      {job.results.length > 0 && (
        <ul className="progress">
          {job.results.map((result) => (
            <li key={result.source}>
              <span className="progress-name">{result.source}</span>
              <Badge status={result.status} />
              <span className="muted">
                {result.records > 0 && `${count(result.records)} Einträge`}
                {result.requests > 0 && `, ${count(result.requests)} Abfragen`}
              </span>
              {result.error && <span className="problem">{result.error}</span>}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

interface Props {
  state: JobState | null;
  onState: (state: JobState) => void;
}

/** Starts and stops collections, and shows what is running and what comes next. */
export function Overview({ state, onState }: Props) {
  const { busy, error, run } = useAction();
  const { data: status } = useApi(urls.status, 30_000);
  const running = state?.job?.running ?? false;
  /** Starts collecting one kind, or everything. */
  const start = (kind?: Kind) => void run(async () => onState(await api.collect(kind ? { kind } : {})));

  return (
    <div className="admin-grid admin-two">
      <section className="panel admin-wide">
        <h2>Jetzt aktualisieren</h2>
        <p className="muted">
          Fragt alle eingeschalteten Quellen. Die Artikel dauern am längsten: SPAR allein etwa eine Viertelstunde.
        </p>
        <div className="buttons">
          <button type="button" className="button button-main" disabled={busy || running} onClick={() => start()}>
            Alles
          </button>
          {KINDS.map((kind) => (
            <button key={kind} type="button" className="button" disabled={busy || running} onClick={() => start(kind)}>
              Nur {KIND_NAMES[kind]}
            </button>
          ))}
          {running && (
            <button
              type="button"
              className="button button-stop"
              disabled={busy}
              onClick={() => void run(async () => onState(await api.stop()))}
            >
              Abbrechen
            </button>
          )}
        </div>
        {error ? (
          <p className="problem" role="alert">
            {errorText(error)}
          </p>
        ) : null}
      </section>

      {state?.job && (
        <section className="panel admin-wide">
          <JobView job={state.job} />
        </section>
      )}

      <section className="panel">
        <h2>Nächste Läufe</h2>
        {state && state.nextRuns.length === 0 && <p>Kein Zeitplan ist eingeschaltet.</p>}
        <dl className="stats">
          {state?.nextRuns.map((next) => (
            <div className="stat" key={next.kind}>
              <dt>{KIND_NAMES[next.kind]}</dt>
              <dd>{moment(next.at)}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="panel">
        <h2>Gespeichert</h2>
        <dl className="stats">
          <div className="stat">
            <dt>Artikel</dt>
            <dd>{status ? count(status.products) : "…"}</dd>
          </div>
          <div className="stat">
            <dt>Aktionen</dt>
            <dd>{status ? count(status.offers) : "…"}</dd>
          </div>
          <div className="stat">
            <dt>Flugblätter</dt>
            <dd>{status ? count(status.leaflets) : "…"}</dd>
          </div>
          <div className="stat">
            <dt>Zuletzt aktualisiert</dt>
            <dd>{!status ? "…" : status.lastCollected ? moment(status.lastCollected) : "noch nie"}</dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
