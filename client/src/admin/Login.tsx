import { useState, type FormEvent } from "react";
import { api, errorText } from "../api/client";
import type { Session } from "../api/types";
import { Eyebrow } from "../components/PageHead";
import { useAction } from "./useAction";

/** Asks for the admin password, or explains how to set one. */
export function Login({ session, onSession }: { session: Session; onSession: (session: Session) => void }) {
  const [password, setPassword] = useState("");
  const { busy, error, run } = useAction();

  if (!session.enabled) {
    return (
      <section className="panel login">
        <Eyebrow icon="settings">Verwaltung</Eyebrow>
        <h1>Noch kein Passwort</h1>
        <p>
          Die Verwaltung ist ausgeschaltet, weil kein Passwort gesetzt ist. Dafür beim Start die Umgebungsvariable{" "}
          <code>FESCHTGSPORT_ADMIN_PASSWORD</code> setzen (bei Docker in der Datei <code>admin.env</code>) und
          Feschtgsport neu starten.
        </p>
        <p className="muted">Flugblätter, Aktionen und Preise funktionieren auch ohne Passwort.</p>
      </section>
    );
  }

  /** Signs in; the cookie lasts 30 days. */
  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => onSession(await api.login(password)));
  }

  return (
    <form className="panel login" onSubmit={submit}>
      <Eyebrow icon="settings">Verwaltung</Eyebrow>
      <h1>Anmelden</h1>
      <label className="field">
        <span>Passwort</span>
        <input
          type="password"
          value={password}
          autoComplete="current-password"
          autoFocus
          required
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      {error ? (
        <p className="problem" role="alert">
          {errorText(error)}
        </p>
      ) : null}
      <button type="submit" className="button button-main" disabled={busy}>
        Anmelden
      </button>
    </form>
  );
}
