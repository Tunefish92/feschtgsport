import { useEffect, useRef, useState } from "react";
import type { LeafletPages } from "./pages";

/** One page enlarged, to read the small print; it scrolls in both directions. */
export function ZoomedPage({ pages, page }: { pages: LeafletPages; page: number }) {
  const scroller = useRef<HTMLDivElement>(null);
  const holder = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const target = holder.current;
    const box = scroller.current;
    if (!target || !box) {
      return;
    }
    let left = false;
    // drawn next to the page first, so a page turned quickly never ends up in the wrong place
    const draft = document.createElement("div");
    const width = Math.max(box.clientWidth * (box.clientWidth < 700 ? 2.4 : 1.3), 900);
    pages
      .draw(page, draft, width)
      .then(() => {
        if (!left) {
          target.style.width = `${width}px`;
          target.replaceChildren(...draft.childNodes);
          box.scrollTo(0, 0);
          setFailed(false);
        }
      })
      .catch(() => !left && setFailed(true));
    return () => {
      left = true;
    };
  }, [pages, page]);

  return (
    <div className="zoomed" ref={scroller} tabIndex={0} role="region" aria-label={`Seite ${page + 1}, vergrößert`}>
      {failed && <p className="stage-note">Diese Seite lässt sich gerade nicht laden.</p>}
      <div className="zoomed-page" ref={holder} hidden={failed} />
    </div>
  );
}
