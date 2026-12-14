import { count } from "../lib/format";

interface Props {
  shown: number;
  total: number;
  busy: boolean;
  more: (() => void) | null;
}

/** How much of a list is shown, and the button for the next part. */
export function MoreButton({ shown, total, busy, more }: Props) {
  return (
    <div className="more">
      <p>
        {count(shown)} von {count(total)}
      </p>
      {(more || busy) && (
        <button type="button" className="button" disabled={busy} onClick={() => more?.()}>
          {busy ? "Wird geladen …" : "Mehr anzeigen"}
        </button>
      )}
    </div>
  );
}
