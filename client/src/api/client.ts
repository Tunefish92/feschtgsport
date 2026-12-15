import type {
  Basket,
  CollectRequest,
  Dashboard,
  Database,
  JobState,
  LeafletDetail,
  LeafletList,
  Offer,
  Product,
  ProductDetail,
  Run,
  Session,
  Settings,
  SourceInfo,
  Status,
  TryResult,
} from "./types";

/** An API error; `code` is the server's short name for it (e.g. "wrong_password"). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  /** Wraps a failed request's status and error code. */
  constructor(code: string, status: number) {
    super(code);
    this.code = code;
    this.status = status;
  }
}

const MESSAGES: Record<string, string> = {
  offline: "Der Server antwortet nicht. Läuft Feschtgsport?",
  wrong_password: "Das Passwort stimmt nicht.",
  too_many_attempts: "Zu viele falsche Passwörter. In 15 Minuten geht es wieder.",
  sign_in_required: "Die Anmeldung ist abgelaufen. Bitte neu anmelden.",
  admin_disabled: "Die Verwaltung ist ausgeschaltet, weil kein Passwort gesetzt ist.",
  job_running: "Es läuft schon ein Vorgang. Danach geht es weiter.",
  no_source_selected: "Alle passenden Quellen sind ausgeschaltet.",
  leaflet_not_found: "Dieses Flugblatt gibt es nicht mehr.",
  product_not_found: "Diesen Artikel gibt es nicht.",
  invalid: "Eine Eingabe ist ungültig.",
};

/** What went wrong, in a sentence for the page. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code.startsWith("chain_error: ")) {
      return `Die Kette hat nicht geantwortet: ${error.code.slice("chain_error: ".length)}`;
    }
    return MESSAGES[error.code] ?? `Das hat nicht geklappt (Fehler ${error.status}).`;
  }
  return "Das hat nicht geklappt.";
}

/** Reads the error code from FastAPI's answer: a string, or a list when the input was refused. */
async function errorCode(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : "invalid";
  } catch {
    return "unknown";
  }
}

/** Sends a request and decodes the answer. Throws ApiError, with "offline" when the server can't be reached. */
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      credentials: "same-origin",
      // the server only accepts changes that carry this header: other sites can't send it
      headers: { "X-Feschtgsport": "1", ...(init.body ? { "Content-Type": "application/json" } : {}) },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("offline", 0);
  }
  if (!response.ok) {
    throw new ApiError(await errorCode(response), response.status);
  }
  return (await response.json()) as T;
}

/** Sends a change, with a JSON body when there is one. */
function send<T>(method: "POST" | "PUT", path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
}

/** A path from parts that may hold any character. */
export function path(...parts: (string | number)[]): string {
  return `/api/${parts.map((part) => encodeURIComponent(part)).join("/")}`;
}

/** A query string without the empty values. */
export function query(values: Record<string, string | number | boolean | null | undefined>): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== null && value !== undefined && value !== "" && value !== false) {
      params.set(name, String(value));
    }
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** The addresses of everything that can be read, typed by what comes back (see useApi). */
export const urls = {
  status: "/api/status" as Url<Status>,
  dashboard: "/api/dashboard" as Url<Dashboard>,
  leaflets: "/api/leaflets" as Url<LeafletList>,
  leaflet: (source: string, id: string) => path("leaflets", source, id) as Url<LeafletDetail>,
  leafletOffers: (source: string, id: string) => `${path("leaflets", source, id)}/offers` as Url<Offer[]>,
  product: (chain: string, id: string) => path("products", chain, id) as Url<ProductDetail>,
  basket: "/api/basket" as Url<Basket>,
  session: "/api/admin/session" as Url<Session>,
  sources: "/api/admin/sources" as Url<SourceInfo[]>,
  runs: (source: string) => `/api/admin/runs${query({ source, limit: 100 })}` as Url<Run[]>,
  job: "/api/admin/job" as Url<JobState>,
  settings: "/api/admin/settings" as Url<Settings>,
  database: "/api/admin/database" as Url<Database>,
};

/** An address that remembers the type of its answer; it is a plain string at run time. */
export type Url<T> = string & { readonly answer?: T };

/** Everything that changes something or asks a chain directly. */
export const api = {
  login: (password: string) => send<Session>("POST", "/api/admin/login", { password }),
  logout: () => send<Session>("POST", "/api/admin/logout"),
  collect: (body: CollectRequest) => send<JobState>("POST", "/api/admin/job/collect", body),
  importHistory: () => send<JobState>("POST", "/api/admin/job/import"),
  stop: () => send<JobState>("POST", "/api/admin/job/stop"),
  saveSettings: (settings: Settings) => send<Settings>("PUT", "/api/admin/settings", settings),
  trySource: (source: string, limit: number, raw: boolean) =>
    send<TryResult>("POST", "/api/admin/try", { source, limit, raw }),
  live: (source: string, q: string) => request<Product[]>(`/api/admin/live${query({ source, q })}`),
};
