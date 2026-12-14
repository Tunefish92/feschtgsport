import { useCallback, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

const CHANGED = "feschtgsport:navigate";

/** Tells React when the address changes, by us or by the browser's back button. */
function subscribe(listener: () => void): () => void {
  window.addEventListener("popstate", listener);
  window.addEventListener(CHANGED, listener);
  return () => {
    window.removeEventListener("popstate", listener);
    window.removeEventListener(CHANGED, listener);
  };
}

/** Changes the address without loading a page; `replace` leaves no step in the history. */
export function navigate(to: string, { replace = false } = {}): void {
  if (to === location.pathname + location.search) {
    return;
  }
  history[replace ? "replaceState" : "pushState"](null, "", to);
  window.dispatchEvent(new Event(CHANGED));
}

/** The first part of an address: which view it belongs to. The reader lies over the list of leaflets. */
function view(address: string): string {
  const first = address.split(/[/?#]/)[1] ?? "";
  return first === "flugblatt" ? "flugblaetter" : first;
}

/**
 * Follows a link: another page starts at its top, and another view fades in where the browser
 * can do that. Opening a leaflet leaves the list below it alone.
 */
export function follow(to: string): void {
  const [from, target] = [location.pathname, to.split(/[?#]/)[0]];
  if (view(from) === view(target)) {
    navigate(to);
    if (from !== target && view(target) !== "flugblaetter") {
      window.scrollTo(0, 0);
    }
    return;
  }
  /** The change itself, drawn at once so the fade has something to fade to. */
  const change = () => {
    flushSync(() => navigate(to));
    window.scrollTo(0, 0);
  };
  if (document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    document.startViewTransition(change);
  } else {
    change();
  }
}

/** The parts of the current path, decoded: "/preise/billa/1" gives ["preise", "billa", "1"]. */
export function usePath(): string[] {
  const pathname = useSyncExternalStore(subscribe, () => location.pathname);
  return pathname.split("/").filter(Boolean).map(decode);
}

/** One part of an address; a broken escape stays as it is. */
function decode(part: string): string {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

/** A value kept in the address (?name=…), so a filtered list can be linked and survives a reload. */
export function useQuery(name: string): [string, (value: string) => void] {
  const search = useSyncExternalStore(subscribe, () => location.search);
  const set = useCallback(
    (value: string) => {
      const params = new URLSearchParams(location.search);
      if (value) {
        params.set(name, value);
      } else {
        params.delete(name);
      }
      const text = params.toString();
      navigate(location.pathname + (text ? `?${text}` : ""), { replace: true });
    },
    [name],
  );
  return [new URLSearchParams(search).get(name) ?? "", set];
}

/** An address from parts that may hold any character. */
export function route(...parts: string[]): string {
  return `/${parts.map(encodeURIComponent).join("/")}`;
}

/** Links of the first version looked like /#source/id; they lead to the leaflet's own address now. */
export function followOldLink(): void {
  let target: string;
  try {
    target = decodeURIComponent(location.hash.slice(1));
  } catch {
    return;
  }
  const slash = target.indexOf("/");
  if (location.pathname === "/" && slash > 0) {
    history.replaceState(null, "", route("flugblatt", target.slice(0, slash), target.slice(slash + 1)));
  }
}
