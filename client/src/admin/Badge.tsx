const STATES: Record<string, { name: string; tone: string }> = {
  ok: { name: "Erledigt", tone: "good" },
  empty: { name: "Nichts gefunden", tone: "warn" },
  error: { name: "Fehler", tone: "bad" },
  running: { name: "Läuft", tone: "busy" },
  waiting: { name: "Wartet", tone: "quiet" },
  cancelled: { name: "Abgebrochen", tone: "quiet" },
};

/** How a run ended, as a word with a coloured dot. */
export function Badge({ status }: { status: string | null }) {
  const state = STATES[status ?? ""] ?? { name: "Noch nie gelaufen", tone: "quiet" };
  return <span className={`badge badge-${state.tone}`}>{state.name}</span>;
}
