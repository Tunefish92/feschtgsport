import { useState, type FormEvent } from "react";
import type { JobState, Kind, Schedule, Settings } from "../api/types";
import { Icon } from "../components/Icon";
import { moment } from "../lib/format";
import { DAY_NAMES, DAYS, describe, KIND_NAMES, problem } from "../lib/schedule";
import { SaveBar } from "./SaveBar";
import type { SaveSettings } from "./settings";
import { useAction } from "./useAction";

const EXPLAINED: Record<Kind, string> = {
  catalog: "Alle Artikel aller Ketten mit dem heutigen Preis. Daraus entsteht der Preisverlauf; einmal am Tag genügt.",
  offers: "Die Aktionen aus den Shops und Apps der Ketten.",
  leaflets: "Die Flugblätter mit ihren Seiten, und die Aktionen von marktguru.",
};
const MOST_TIMES = 6;

interface EditorProps {
  kind: Kind;
  value: Schedule;
  next: string | undefined;
  onChange: (schedule: Schedule) => void;
}

/** One schedule: on or off, weekdays and times of day. */
function ScheduleEditor({ kind, value, next, onChange }: EditorProps) {
  const name = KIND_NAMES[kind];
  /** Changes one of the start times. */
  const setTime = (index: number, time: string) =>
    onChange({ ...value, times: value.times.map((old, position) => (position === index ? time : old)) });
  /** Adds a weekday to the schedule or takes it out. */
  const toggleDay = (day: number) =>
    onChange({
      ...value,
      days: value.days.includes(day) ? value.days.filter((other) => other !== day) : [...value.days, day],
    });

  return (
    <fieldset className="panel schedule">
      <legend className="visually-hidden">{name}</legend>
      <label className="switch">
        <input
          type="checkbox"
          role="switch"
          checked={value.enabled}
          onChange={(event) => onChange({ ...value, enabled: event.target.checked })}
        />
        <span className="switch-name">{name}</span>
      </label>
      <p className="muted">{EXPLAINED[kind]}</p>
      {value.enabled && (
        <>
          <div className="days" role="group" aria-label={`Wochentage für ${name}`}>
            {DAYS.map((label, day) => (
              <button
                key={label}
                type="button"
                className="day"
                aria-label={DAY_NAMES[day]}
                aria-pressed={value.days.includes(day)}
                onClick={() => toggleDay(day)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="times">
            {value.times.map((time, index) => (
              <span className="time" key={index}>
                <input
                  type="time"
                  value={time}
                  required
                  aria-label={`${index + 1}. Uhrzeit für ${name}`}
                  onChange={(event) => setTime(index, event.target.value)}
                />
                {value.times.length > 1 && (
                  <button
                    type="button"
                    className="icon-button"
                    aria-label={`${index + 1}. Uhrzeit für ${name} entfernen`}
                    onClick={() => onChange({ ...value, times: value.times.filter((_, other) => other !== index) })}
                  >
                    <Icon name="close" />
                  </button>
                )}
              </span>
            ))}
            {value.times.length < MOST_TIMES && (
              <button
                type="button"
                className="button"
                onClick={() => onChange({ ...value, times: [...value.times, "18:00"] })}
              >
                <Icon name="plus" /> Uhrzeit
              </button>
            )}
          </div>
        </>
      )}
      <p className={problem(value) ? "problem" : ""}>
        {problem(value) || describe(value)}
        {next && value.enabled && <span className="muted"> (nächster Lauf: {moment(next)})</span>}
      </p>
    </fieldset>
  );
}

/** When articles, promotions and leaflets are updated by themselves. */
export function Schedules({
  settings,
  save,
  state,
}: {
  settings: Settings;
  save: SaveSettings;
  state: JobState | null;
}) {
  const [draft, setDraft] = useState({
    catalog: settings.catalog,
    offers: settings.offers,
    leaflets: settings.leaflets,
  });
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useAction();
  const kinds = Object.keys(KIND_NAMES) as Kind[];
  const changed = kinds.some((kind) => JSON.stringify(draft[kind]) !== JSON.stringify(settings[kind]));
  const blocked = kinds.map((kind) => (draft[kind].enabled ? problem(draft[kind]) : "")).find(Boolean) ?? "";

  /** Saves all three; the server answers with times and days in order. */
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(
      await run(async () => {
        const { catalog, offers, leaflets } = await save(draft);
        setDraft({ catalog, offers, leaflets });
      }),
    );
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <p className="intro">
        Fällt ein Lauf in eine Zeit, in der noch gesammelt wird, startet er danach. Die Uhrzeiten gelten in der Zeitzone
        des Servers.
      </p>
      <div className="admin-grid">
        {kinds.map((kind) => (
          <ScheduleEditor
            key={kind}
            kind={kind}
            value={draft[kind]}
            next={changed ? undefined : state?.nextRuns.find((entry) => entry.kind === kind)?.at}
            onChange={(schedule) => setDraft({ ...draft, [kind]: schedule })}
          />
        ))}
      </div>
      <SaveBar changed={changed} busy={busy} saved={saved} problem={blocked} error={error} />
    </form>
  );
}
