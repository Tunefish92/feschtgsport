import { errorText } from "../api/client";

interface Props {
  changed: boolean;
  busy: boolean;
  saved: boolean;
  problem?: string;
  error: unknown;
}

/** The save button of a form, with what is in the way or that it worked. */
export function SaveBar({ changed, busy, saved, problem = "", error }: Props) {
  return (
    <div className="save">
      <button type="submit" className="button button-main" disabled={!changed || busy || problem !== ""}>
        Speichern
      </button>
      <span role="status" className={problem || error ? "problem" : "muted"}>
        {problem || (error ? errorText(error) : saved && !changed ? "Gespeichert." : "")}
      </span>
    </div>
  );
}
