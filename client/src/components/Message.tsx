import type { ReactNode } from "react";
import { errorText } from "../api/client";

/** What a list says when it is empty. */
export function Note({ children }: { children: ReactNode }) {
  return <p className="note">{children}</p>;
}

/** What went wrong, with a button to try again when that makes sense. */
export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="note note-error" role="alert">
      <p>{errorText(error)}</p>
      {retry && (
        <button type="button" className="button" onClick={retry}>
          Noch einmal versuchen
        </button>
      )}
    </div>
  );
}
