import { PageFlip } from "page-flip";
import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import { fit } from "./layout";
import type { LeafletPages } from "./pages";

/** What the buttons and keys of the reader can do with the book. */
export interface FlipBookHandle {
  next: () => void;
  previous: () => void;
}

interface Props {
  pages: LeafletPages;
  page: number;
  onPage: (page: number, spread: boolean) => void;
  ref: Ref<FlipBookHandle>;
}

/** A leaflet as a book: two pages on a wide screen, one on a phone, turned by swipe or click. */
export function FlipBook({ pages, page, onPage, ref }: Props) {
  const stage = useRef<HTMLDivElement>(null);
  const book = useRef<PageFlip | null>(null);
  const current = useRef(page);
  const report = useRef(onPage);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);

  useEffect(() => {
    report.current = onPage;
  });

  useImperativeHandle(ref, () => ({
    next: () => book.current?.flipNext(),
    previous: () => book.current?.flipPrev(),
  }));

  // the book is built for one size, so it waits until a resize has settled
  useEffect(() => {
    const element = stage.current;
    if (!element) {
      return;
    }
    let timer = 0;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setSize({ width: Math.floor(width), height: Math.floor(height) }), 120);
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    const element = stage.current;
    if (!element || !size || size.width < 50 || size.height < 50) {
      return;
    }
    const box = fit(size.width, size.height, pages.aspect);
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const holders = Array.from({ length: pages.count }, () => {
      const holder = document.createElement("div");
      holder.className = "page";
      return holder;
    });
    const drawn = new Set<number>();
    let closed = false;

    /** Draws a page once; a page that fails says so and is tried again at the next visit. */
    async function draw(index: number) {
      if (index < 0 || index >= pages.count || drawn.has(index)) {
        return;
      }
      drawn.add(index);
      try {
        await pages.draw(index, holders[index], box.width);
      } catch {
        if (!closed) {
          drawn.delete(index);
          holders[index].textContent = "Diese Seite lässt sich gerade nicht laden.";
        }
      }
    }

    const frame = document.createElement("div");
    const mount = document.createElement("div");
    frame.className = "book";
    frame.style.width = `${box.spread ? box.width * 2 : box.width}px`;
    frame.append(mount);
    element.replaceChildren(frame);

    /** After every turn: draw what is visible first, then its neighbours, and tell the reader. */
    function arrived(index: number) {
      current.current = index;
      // a single first or last page lies in the middle, not on one half of the book
      const alone = box.spread && (index === 0 || index === pages.count - 1);
      const shift = index === 0 ? -box.width / 2 : box.width / 2;
      frame.style.transform = alone && (index === 0 || pages.count % 2 === 0) ? `translateX(${shift}px)` : "";
      for (const near of [index, index + 1, index + 2, index + 3, index - 1, index - 2]) {
        void draw(near);
      }
      report.current(index, box.spread);
    }

    const flip = new PageFlip(mount, {
      width: box.width,
      height: box.height,
      size: "fixed",
      startPage: Math.min(current.current, pages.count - 1),
      showCover: true,
      usePortrait: !box.spread,
      autoSize: false,
      drawShadow: !calm,
      maxShadowOpacity: 0.45,
      flippingTime: calm ? 1 : 650,
      mobileScrollSupport: false,
    });
    flip.loadFromHTML(holders);
    flip.on("flip", (event) => arrived(event.data));
    book.current = flip;
    arrived(flip.getCurrentPageIndex());

    return () => {
      closed = true;
      book.current = null;
      flip.destroy();
      element.replaceChildren();
    };
  }, [pages, size]);

  return <div className="stage" ref={stage} />;
}
