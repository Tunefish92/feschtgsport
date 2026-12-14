import { useState, type FormEvent } from "react";
import type { Settings } from "../api/types";
import { SaveBar } from "./SaveBar";
import type { SaveSettings } from "./settings";
import { useAction } from "./useAction";

/** The form's fields as text, the way they are typed. */
function toForm(settings: Settings) {
  return {
    plz: settings.plz,
    lidlStore: settings.lidlStore,
    parallel: String(settings.parallel),
    terms: settings.terms.join("\n"),
    marktguruApiKey: settings.marktguruApiKey,
    marktguruClientKey: settings.marktguruClientKey,
  };
}

/** Region, search words and how the chains are asked. */
export function Preferences({ settings, save }: { settings: Settings; save: SaveSettings }) {
  const [form, setForm] = useState(() => toForm(settings));
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();
  /** Puts changed values into the form; they are stored by the save bar. */
  const change = (values: Partial<typeof form>) => setForm({ ...form, ...values });
  const halfKeys = Boolean(form.marktguruApiKey.trim()) !== Boolean(form.marktguruClientKey.trim());

  /** Turns the text back into settings and saves them. */
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(
      await run(async () => {
        const stored = await save({
          plz: form.plz,
          lidlStore: form.lidlStore.trim(),
          parallel: Number(form.parallel),
          terms: form.terms.split("\n"),
          marktguruApiKey: form.marktguruApiKey.trim(),
          marktguruClientKey: form.marktguruClientKey.trim(),
        });
        setForm(toForm(stored));
      }),
    );
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <div className="admin-grid">
        <section className="panel">
          <h2>Region</h2>
          <label className="field">
            <span>Postleitzahl</span>
            <input
              value={form.plz}
              inputMode="numeric"
              pattern="[1-9][0-9]{3}"
              maxLength={4}
              required
              title="Vier Ziffern, z. B. 9020"
              autoComplete="postal-code"
              onChange={(event) => change({ plz: event.target.value })}
            />
            <small>Bestimmt die Flugblätter des Bundeslandes, die LIDL-Filiale und die Aktionen von marktguru.</small>
          </label>
          <label className="field">
            <span>LIDL-Plus-Filiale</span>
            <input
              value={form.lidlStore}
              pattern="[A-Za-z0-9]*"
              maxLength={12}
              placeholder="automatisch"
              onChange={(event) => change({ lidlStore: event.target.value })}
            />
            <small>Kennung wie AT1234. Leer nimmt die erste Filiale zur Postleitzahl.</small>
          </label>
        </section>

        <section className="panel">
          <h2>Suche in den Shops</h2>
          <label className="field">
            <span>Zusätzliche Suchwörter</span>
            <textarea
              rows={5}
              value={form.terms}
              placeholder={"ein Wort pro Zeile"}
              onChange={(event) => change({ terms: event.target.value })}
            />
            <small>
              LIDL, Gurkerl und marktguru lassen sich nur über Suchwörter abfragen. Was hier steht, wird zusätzlich zu
              den eingebauten Wörtern gesucht.
            </small>
          </label>
          <label className="field">
            <span>Quellen gleichzeitig</span>
            <input
              type="number"
              min={1}
              max={8}
              required
              value={form.parallel}
              inputMode="numeric"
              onChange={(event) => change({ parallel: event.target.value })}
            />
            <small>Jede Kette bekommt trotzdem nur eine Abfrage nach der anderen.</small>
          </label>
        </section>

        <section className="panel">
          <h2>marktguru</h2>
          <p className="muted">Nur nötig, wenn das automatische Auslesen der Schlüssel nicht mehr klappt.</p>
          <label className="field">
            <span>API-Schlüssel</span>
            <input
              value={form.marktguruApiKey}
              autoComplete="off"
              spellCheck={false}
              placeholder="automatisch"
              maxLength={200}
              onChange={(event) => change({ marktguruApiKey: event.target.value })}
            />
          </label>
          <label className="field">
            <span>Client-Schlüssel</span>
            <input
              value={form.marktguruClientKey}
              autoComplete="off"
              spellCheck={false}
              placeholder="automatisch"
              maxLength={200}
              onChange={(event) => change({ marktguruClientKey: event.target.value })}
            />
          </label>
        </section>
      </div>
      <SaveBar
        changed={JSON.stringify(form) !== JSON.stringify(toForm(settings))}
        busy={busy}
        saved={saved}
        problem={halfKeys ? "marktguru braucht beide Schlüssel oder keinen." : ""}
        error={error}
      />
    </form>
  );
}
