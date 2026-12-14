import { useState } from "react";
import { api, errorText, urls } from "../api/client";
import type { JobState, Kind, Settings, SourceInfo } from "../api/types";
import { ErrorNote } from "../components/Message";
import { count, moment } from "../lib/format";
import { KIND_NAMES } from "../lib/schedule";
import { useApi } from "../lib/useApi";
import { Badge } from "./Badge";
import { RunLog } from "./RunLog";
import type { SaveSettings } from "./settings";
import { useAction } from "./useAction";

interface Props {
  settings: Settings;
  save: SaveSettings;
  state: JobState | null;
  onState: (state: JobState) => void;
}

/** Every source with its switch, its last run and a button to ask it now. */
export function Sources({ settings, save, state, onState }: Props) {
  const running = state?.job?.running ?? false;
  // reads the list again when a job has started or ended
  const { data, error, reload } = useApi(urls.sources, running ? 5_000 : 60_000);
  const action = useAction();
  const [logOf, setLogOf] = useState("");
  if (!data) {
    return error ? <ErrorNote error={error} retry={reload} /> : <div className="loading" aria-busy="true" />;
  }
  const disabled = settings.disabledSources;

  /** Takes a source out of the schedules or puts it back. */
  function toggle(source: SourceInfo) {
    const next = disabled.includes(source.name)
      ? disabled.filter((name) => name !== source.name)
      : [...disabled, source.name];
    void action.run(() => save({ disabledSources: next }));
  }

  return (
    <>
      <p className="intro">Ausgeschaltete Quellen lassen Zeitplan und „Alles“ aus. Einzeln abrufen geht trotzdem.</p>
      {action.error ? (
        <p className="problem" role="alert">
          {errorText(action.error)}
        </p>
      ) : null}
      {(Object.keys(KIND_NAMES) as Kind[]).map((kind) => (
        <section className="panel" key={kind}>
          <h2>{KIND_NAMES[kind]}</h2>
          <ul className="sources">
            {data
              .filter((source) => source.kind === kind)
              .map((source) => (
                <li key={source.name} className={logOf === source.name ? "source-open" : undefined}>
                  <label className="switch">
                    <input
                      type="checkbox"
                      role="switch"
                      checked={!disabled.includes(source.name)}
                      disabled={action.busy}
                      onChange={() => toggle(source)}
                    />
                    <span className="switch-name">{source.chain === "*" ? "Alle Ketten" : source.chainName}</span>
                    <span className="hint">
                      {source.name}
                      {source.experimental && ", nicht immer erreichbar"}
                    </span>
                  </label>
                  <p className="source-state">
                    <Badge status={source.lastRun?.status ?? null} />
                    {source.lastRun && (
                      <span className="muted">
                        {moment(source.lastRun.started)}
                        {source.lastRun.records !== null && `, ${count(source.lastRun.records)} Einträge`}
                      </span>
                    )}
                  </p>
                  <p className="muted source-about">
                    <code>{source.endpoint}</code>
                  </p>
                  {source.lastRun?.error && <p className="problem">{source.lastRun.error}</p>}
                  <div className="buttons">
                    <button
                      type="button"
                      className="button"
                      disabled={running || action.busy}
                      aria-label={`${source.name} jetzt abrufen`}
                      onClick={() =>
                        void action.run(async () => onState(await api.collect({ sources: [source.name] })))
                      }
                    >
                      Jetzt abrufen
                    </button>
                    <button
                      type="button"
                      className="button"
                      aria-label={`Protokoll von ${source.name}`}
                      aria-expanded={logOf === source.name}
                      onClick={() => setLogOf(logOf === source.name ? "" : source.name)}
                    >
                      Protokoll
                    </button>
                  </div>
                  {logOf === source.name && <RunLog source={source.name} />}
                </li>
              ))}
          </ul>
        </section>
      ))}
    </>
  );
}
