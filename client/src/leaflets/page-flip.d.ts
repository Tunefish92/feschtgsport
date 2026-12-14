/** The part of StPageFlip that the reader uses; the package brings no types. */
declare module "page-flip" {
  export interface FlipSettings {
    width: number;
    height: number;
    size?: "fixed" | "stretch";
    startPage?: number;
    showCover?: boolean;
    usePortrait?: boolean;
    autoSize?: boolean;
    drawShadow?: boolean;
    maxShadowOpacity?: number;
    flippingTime?: number;
    mobileScrollSupport?: boolean;
  }

  export class PageFlip {
    constructor(element: HTMLElement, settings: FlipSettings);
    loadFromHTML(pages: HTMLElement[]): void;
    on(event: "flip", listener: (event: { data: number }) => void): PageFlip;
    flipNext(): void;
    flipPrev(): void;
    getCurrentPageIndex(): number;
    destroy(): void;
  }
}
