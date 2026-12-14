import { useState } from "react";
import { api, ApiError, urls } from "../api/client";
import type { JobState, Settings } from "../api/types";
import { Link } from "../components/Link";
import { ErrorNote } from "../components/Message";
import { PageHead } from "../components/PageHead";
import { useApi } from "../lib/useApi";
import { useTitle } from "../lib/useTitle";
import { Login } from "./Login";
import { Overview } from "./Overview";
import { Preferences } from "./Preferences";
import { RunLog } from "./RunLog";
import { Schedules } from "./Schedules";
import { Sources } from "./Sources";
import { Tools } from "./Tools";

const TABS = [
  { id: "", name: "Übersicht" },
  { id: "zeitplan", name: "Zeitplan" },
  { id: "quellen", name: "Quellen" },
  { id: "einstellungen", name: "Einstellungen" },
  { id: "protokoll", name: "Protokoll" },
  { id: "werkzeuge", name: "Werkzeuge" },
];

/** The tabs behind the login. They share the job's state and the settings. */
function SignedIn({ tab, onLogout }: { tab: string; onLogout: () => void }) {
  const [fast, setFast] = useState(false);
  const job = useApi(urls.job, fast ? 1_500 : 10_000);
  const settings = useApi(urls.settings);
  const running = job.data?.job?.running ?? false;
  if (running !== fast) {
    setFast(running); // a running job is looked at more often
  }

  /** Sends the latest settings with the changes of one tab. */
  async function save(changes: Partial<Settings>): Promise<Settings> {
    const stored = await api.saveSettings({ ...settings.data!, ...changes });
    settings.set(stored);
    return stored;
  }

  const error = job.error ?? settings.error;
  const expired = error instanceof ApiError && error.status === 401;
  const current = settings.data;
  /** Shows a new state of the running job at once, without waiting for the next poll. */
  const onState = (state: JobState) => job.set(state);
  return (
    <>
      <div className="admin-head">
        <PageHead
          icon="settings"
          label="Verwaltung"
          title={
            <>
              Alles <span className="accent-text">im Griff</span>
            </>
          }
        />
        <button type="button" className="button" onClick={onLogout}>
          Abmelden
        </button>
      </div>
      <nav className="tabs" aria-label="Verwaltung">
        {TABS.map((entry) => (
          <Link
            key={entry.id}
            className="chip"
            href={entry.id ? `/verwaltung/${entry.id}` : "/verwaltung"}
            aria-current={tab === entry.id ? "page" : undefined}
          >
            {entry.name}
          </Link>
        ))}
      </nav>
      {error ? <ErrorNote error={error} retry={expired ? onLogout : undefined} /> : null}
      {!current && !error && tab !== "protokoll" && tab !== "werkzeuge" && <div className="loading" aria-busy="true" />}
      {tab === "" && current && job.data && <Overview state={job.data} onState={onState} />}
      {tab === "zeitplan" && current && <Schedules settings={current} save={save} state={job.data} />}
      {tab === "quellen" && current && <Sources settings={current} save={save} state={job.data} onState={onState} />}
      {tab === "einstellungen" && current && <Preferences settings={current} save={save} />}
      {tab === "protokoll" && (
        <section className="panel">
          <h2>Letzte Läufe</h2>
          <RunLog source="" />
        </section>
      )}
      {tab === "werkzeuge" && <Tools state={job.data} onState={onState} />}
    </>
  );
}

/** The admin area: the login first, then everything that can be configured. */
export function AdminPage({ tab }: { tab: string }) {
  useTitle("Verwaltung");
  const { data: session, error, reload, set } = useApi(urls.session);
  if (!session) {
    return error ? <ErrorNote error={error} retry={reload} /> : <div className="loading" aria-busy="true" />;
  }
  if (!session.signedIn) {
    return <Login session={session} onSession={set} />;
  }
  const known = TABS.some((entry) => entry.id === tab) ? tab : "";
  return <SignedIn tab={known} onLogout={() => void api.logout().then(set, reload)} />;
}
