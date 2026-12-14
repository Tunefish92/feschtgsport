import type { AnchorHTMLAttributes, MouseEvent } from "react";
import { follow } from "../lib/router";

/** A link inside the app: no page load, but Ctrl-click and "open in new tab" still work. */
export function Link({ href, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) {
  /** Lets the browser handle every click that isn't a plain one. */
  function open(event: MouseEvent<HTMLAnchorElement>) {
    onClick?.(event);
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) {
      return;
    }
    event.preventDefault();
    follow(href);
  }
  return <a href={href} onClick={open} {...rest} />;
}
