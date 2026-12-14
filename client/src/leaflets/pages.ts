import { path } from "../api/client";
import type { LeafletDetail } from "../api/types";

/** The pages of a leaflet, wherever they come from. */
export interface LeafletPages {
  count: number;
  /** width divided by height of one page */
  aspect: number;
  /** Puts page `index` (from 0) into the holder, sharp enough for `width` CSS pixels. */
  draw: (index: number, holder: HTMLElement, width: number) => Promise<void>;
  /** Frees the memory a PDF needs. */
  close: () => void;
}

const A4 = 0.707;

/** Loads a picture and waits until it can be shown. */
async function loadPicture(address: string, label: string): Promise<HTMLImageElement> {
  const picture = new Image();
  picture.alt = label;
  picture.draggable = false;
  picture.referrerPolicy = "no-referrer";
  picture.src = address;
  await picture.decode();
  return picture;
}

/** Pages that are single pictures. A host that refuses other sites is asked again through our server. */
async function openPictures(leaflet: LeafletDetail): Promise<LeafletPages> {
  /** Page `index` from the chain's server, else through ours. */
  async function page(index: number): Promise<HTMLImageElement> {
    const label = `Seite ${index + 1}`;
    const relayed = path("page", leaflet.source, leaflet.id, index);
    try {
      return await loadPicture(leaflet.pageImages[index], label);
    } catch {
      return loadPicture(relayed, label);
    }
  }

  const first = await page(0);
  return {
    count: leaflet.pageImages.length,
    aspect: first.naturalWidth / first.naturalHeight || A4,
    draw: async (index, holder) => holder.replaceChildren(await page(index)),
    close: () => {},
  };
}

/** Pages drawn from a PDF. PDF.js is large, so it is only loaded for leaflets that need it. */
async function openPdf(address: string): Promise<LeafletPages> {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).href;
  const task = pdfjs.getDocument({
    url: address,
    disableAutoFetch: true,
    cMapUrl: "/pdfjs/cmaps/",
    standardFontDataUrl: "/pdfjs/standard_fonts/",
    wasmUrl: "/pdfjs/wasm/",
    iccUrl: "/pdfjs/iccs/",
  });
  const document_ = await task.promise;
  const first = (await document_.getPage(1)).getViewport({ scale: 1 });

  return {
    count: document_.numPages,
    aspect: first.width / first.height,
    draw: async (index, holder, width) => {
      const page = await document_.getPage(index + 1);
      const wanted = (width * (window.devicePixelRatio || 1)) / page.getViewport({ scale: 1 }).width;
      const viewport = page.getViewport({ scale: Math.min(4, wanted) });
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(viewport.width);
      canvas.height = Math.round(viewport.height);
      canvas.setAttribute("role", "img");
      canvas.setAttribute("aria-label", `Seite ${index + 1}`);
      await page.render({ canvas, viewport }).promise;
      holder.replaceChildren(canvas);
    },
    close: () => void task.destroy(),
  };
}

/** Opens a leaflet, or returns null when it has no pages that can be shown here. */
export async function openPages(leaflet: LeafletDetail): Promise<LeafletPages | null> {
  if (leaflet.pageImages.length > 0) {
    return openPictures(leaflet);
  }
  return leaflet.pdf ? openPdf(leaflet.pdf) : null;
}
