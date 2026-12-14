import { useCallback, useSyncExternalStore } from "react";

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
