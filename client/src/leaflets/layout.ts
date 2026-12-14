const NARROWEST_SPREAD = 700;

/** The largest page that fits, and whether two fit next to each other. */
export function fit(width: number, height: number, aspect: number): { width: number; height: number; spread: boolean } {
  const spread = width >= NARROWEST_SPREAD && width > height;
  const pageWidth = Math.min(height * aspect, spread ? width / 2 : width);
  return { width: Math.floor(pageWidth), height: Math.floor(pageWidth / aspect), spread };
}

/** "Seiten 2–3 von 24" */
export function pageLabel(page: number, total: number, spread: boolean): string {
  return spread && page > 0 && page + 1 < total
    ? `Seiten ${page + 1}–${page + 2} von ${total}`
    : `Seite ${page + 1} von ${total}`;
}
