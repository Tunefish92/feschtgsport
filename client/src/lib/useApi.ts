import { useCallback, useEffect, useState } from "react";
import { request, type Url } from "../api/client";
import type { Page } from "../api/types";

const KEPT = 40;
const answers = new Map<string, unknown>();

/**
 * Remembers an answer, so going back to a page shows it at once and at the old place; it is read
 * again all the same. Nothing of the admin area is kept, and the oldest answer makes room.
 */
function keep(url: string, data: unknown): void {
  if (url.startsWith("/api/admin")) {
    return;
  }
  answers.delete(url);
  answers.set(url, data);
  if (answers.size > KEPT) {
    answers.delete(answers.keys().next().value!);
  }
}

/** Forgets every remembered answer. */
export function forgetAnswers(): void {
  answers.clear();
}

/** The answer of an address, with what the page needs to show while waiting or after an error. */
interface Loaded<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  reload: () => void;
  set: (data: T) => void;
}

/**
 * Reads an address and reads it again when it changes; null reads nothing. The old answer stays
 * until the new one is there, so lists don't flash. `refreshMs` repeats it while the page is visible.
 */
export function useApi<T>(url: Url<T> | null, refreshMs = 0): Loaded<T> {
  const [state, setState] = useState<{ key: string; data: T | null; error: unknown }>(() => ({
    key: "",
    data: url === null ? null : ((answers.get(url) as T | undefined) ?? null),
    error: null,
  }));
  const [round, setRound] = useState(0);
  const key = url === null ? "" : `${round} ${url}`;

  useEffect(() => {
    if (url === null) {
      return;
    }
    const abort = new AbortController();
    let timer = 0;

    /** One request; the next one starts only after this one has ended. */
    async function load(address: string) {
      if (!document.hidden || !refreshMs) {
        try {
          const data = await request<T>(address, { signal: abort.signal });
          keep(address, data);
          setState({ key, data, error: null });
        } catch (error) {
          if (!abort.signal.aborted) {
            setState((old) => ({ key, data: old.data, error }));
          }
        }
      }
      if (refreshMs && !abort.signal.aborted) {
        timer = window.setTimeout(() => void load(address), refreshMs);
      }
    }

    void load(url);
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, [url, key, refreshMs]);

  const reload = useCallback(() => setRound((value) => value + 1), []);
  const set = useCallback((data: T) => setState((old) => ({ ...old, data, error: null })), []);
  return { data: state.data, error: state.error, loading: key !== state.key, reload, set };
}

const PAGE = 40;

/** A long list read page by page. */
interface PagedList<T> extends Pick<Loaded<T>, "error" | "loading"> {
  page: Page<T> | null;
  more: (() => void) | null;
  loadingMore: boolean;
}

/** Reads the first page of `url` and further ones on demand; a new address starts over. */
export function usePaged<T>(url: string): PagedList<T> {
  const join = url.includes("?") ? "&" : "?";
  const first = useApi<Page<T>>(`${url}${join}limit=${PAGE}`);
  const [rest, setRest] = useState<{ url: string; items: T[]; busy: boolean; error: unknown }>(() => ({
    url,
    items: (answers.get(`${url} rest`) as T[] | undefined) ?? [],
    busy: false,
    error: null,
  }));
  const own = rest.url === url ? rest : { url, items: [], busy: false, error: null };
  const items = first.data ? [...first.data.items, ...own.items] : [];

  /** Reads the page after the last one and adds it, unless the search has changed meanwhile. */
  async function readNext() {
    setRest({ ...own, busy: true, error: null });
    try {
      const next = await request<Page<T>>(`${url}${join}limit=${PAGE}&offset=${items.length}`);
      const all = [...own.items, ...next.items];
      keep(`${url} rest`, all);
      setRest((now) => (now.url === url ? { ...now, items: all, busy: false } : now));
    } catch (error) {
      setRest((now) => (now.url === url ? { ...now, busy: false, error } : now));
    }
  }

  const hasMore = first.data !== null && !first.loading && items.length < first.data.total;
  return {
    page: first.data ? { ...first.data, items } : null,
    error: first.error ?? own.error,
    loading: first.loading,
    more: hasMore && !own.busy ? () => void readNext() : null,
    loadingMore: own.busy,
  };
}
