import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Settings } from "./api/types";
import { App } from "./App";
import { fakeServer, Refusal, type Call } from "./test/fakeServer";

const everyDay = { enabled: true, times: ["06:15"], days: [0, 1, 2, 3, 4, 5, 6] };
const settings: Settings = {
  plz: "9020",
  lidlStore: "",
  catalog: everyDay,
  offers: everyDay,
  leaflets: everyDay,
  disabledSources: [],
  parallel: 4,
  terms: [],
  marktguruApiKey: "",
  marktguruClientKey: "",
};
const source = {
  name: "billa",
  chain: "billa",
  chainName: "BILLA",
  kind: "catalog",
  experimental: false,
  description: "All articles",
  endpoint: "shop.billa.at",
  enabled: true,
  lastRun: null,
};
const leaflet = {
  source: "spar-flugblatt",
  id: "kw51",
  chain: "spar",
  chainName: "SPAR",
  title: "Flugblatt KW 51",
  validFrom: "2026-12-10",
  validTo: "2099-12-16",
  upcoming: false,
  isNew: true,
  region: null,
  pages: 24,
  offers: 0,
  cover: null,
  readable: true,
  url: null,
};
const milk = {
  chain: "billa",
  id: "00/1",
  chainName: "BILLA",
  name: "Vollmilch",
  brand: "Clever",
  sizeText: "1 l",
  price: 1.39,
  regularPrice: 1.59,
  loyaltyPrice: null,
  unitPrice: 1.39,
  unit: "l",
  onPromotion: true,
  promotionText: null,
  category: null,
  url: null,
  image: null,
  firstSeen: "2026-12-01",
  lastSeen: "2026-12-14",
};
const status = { version: "1", lastCollected: null, collecting: false, products: 3, offers: 2, leaflets: 1 };

const admin = {
  "GET /api/admin/session": { enabled: true, signedIn: true },
  "GET /api/admin/job": { job: null, nextRuns: [{ kind: "catalog", at: "2026-12-15T06:15:00+01:00" }] },
  "GET /api/admin/settings": settings,
  "GET /api/admin/sources": [source],
  "GET /api/status": status,
  "PUT /api/admin/settings": (call: Call) => call.body,
};

/** Opens the app at an address. */
function open(address: string) {
  history.replaceState(null, "", address);
  return render(<App />);
}

test("the start page shows offers, price changes and chains", async () => {
  const deal = {
    ...milk,
    source: "x",
    title: "Filterkaffee",
    description: null,
    brand: null,
    price: 3,
    regularPrice: 6,
    validFrom: null,
    validTo: "2099-12-16",
    conditions: null,
    requiresLoyalty: false,
    productId: "00/1",
    hasProduct: true,
  };
  fakeServer({
    "GET /api/status": status,
    "GET /api/leaflets": { today: "2026-12-14", leaflets: [leaflet] },
    "GET /api/dashboard": {
      chains: [{ chain: "billa", name: "BILLA", products: 3, offers: 2, leaflets: 0 }],
      deals: [deal],
      ending: [],
      cheaper: [{ ...milk, oldPrice: 2.78, changed: "2026-12-14" }],
      drops: 12,
      rises: 4,
    },
  });
  open("/");
  expect(await screen.findByText("Filterkaffee")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Preisverlauf" }).getAttribute("href")).toBe("/preise/billa/00%2F1");
  expect(screen.getByText(/sind 12 Preise gesunken und 4 gestiegen/)).toBeTruthy();
  expect(screen.getByText("Flugblatt KW 51")).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: "BILLA" }));
  expect(location.pathname + location.search).toBe("/aktionen?kette=billa");
});

test("the search on the start page leads to the prices", async () => {
  const calls = fakeServer({ "GET /api/products": { total: 0, chains: [], items: [] } });
  open("/");
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "Käse" } });
  fireEvent.click(screen.getByRole("button", { name: "Suchen" }));
  expect(await screen.findByText(/Kein Artikel für „Käse“/)).toBeTruthy();
  expect(calls.some((call) => call.url.startsWith("/api/products?q=K%C3%A4se"))).toBe(true);
});

test("without any data the start page says where to begin", async () => {
  fakeServer({
    "GET /api/status": status,
    "GET /api/leaflets": { today: "2026-12-14", leaflets: [] },
    "GET /api/dashboard": { chains: [], deals: [], ending: [], cheaper: [], drops: 0, rises: 0 },
  });
  open("/");
  expect(await screen.findByText(/noch nichts gesammelt/)).toBeTruthy();
});

test("the leaflets can be filtered by chain", async () => {
  const billa = { ...leaflet, source: "billa-flugblatt", chain: "billa", chainName: "BILLA", title: "BILLA-Blatt" };
  fakeServer({ "GET /api/leaflets": { today: "2026-12-14", leaflets: [leaflet, billa] } });
  open("/flugblaetter");
  expect(await screen.findByText("BILLA-Blatt")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /^SPAR/ }));
  expect(screen.queryByText("BILLA-Blatt")).toBeNull();
  expect(location.search).toBe("?kette=spar");
});

test("an unreachable server is explained, with a way to try again", async () => {
  let up = false;
  fakeServer({
    "GET /api/leaflets": () => (up ? { today: "2026-12-14", leaflets: [leaflet] } : new Refusal(500, "x")),
  });
  open("/flugblaetter");
  const again = await screen.findByRole("button", { name: "Noch einmal versuchen" });
  up = true;
  fireEvent.click(again);
  expect(await screen.findByText("Flugblatt KW 51")).toBeTruthy();
});

test("a price search leads to the article with its history", async () => {
  const history_ = [
    { date: "2026-12-01", price: 1.59, regularPrice: null, loyaltyPrice: null, onPromotion: false },
    { date: "2026-12-10", price: 1.39, regularPrice: 1.59, loyaltyPrice: null, onPromotion: true },
  ];
  const calls = fakeServer({
    "GET /api/status": status,
    "GET /api/products": { total: 1, chains: [{ chain: "billa", name: "BILLA", count: 1 }], items: [milk] },
    "GET /api/products/billa/00%2F1": {
      product: milk,
      history: history_,
      elsewhere: [],
      compare: [{ ...milk, chain: "spar", chainName: "SPAR", id: "s1", name: "S-BUDGET Vollmilch", match: "similar" }],
    },
  });
  open("/preise");
  fireEvent.change(await screen.findByRole("searchbox"), { target: { value: "milch" } });
  await waitFor(() => expect(calls.some((call) => call.url.startsWith("/api/products?q=milch"))).toBe(true));
  fireEvent.click(await screen.findByRole("link", { name: "Clever Vollmilch" }));
  expect(await screen.findByRole("heading", { name: "Clever Vollmilch" })).toBeTruthy();
  expect(screen.getByText("Alle Preisänderungen (2)")).toBeTruthy();
  // the other chains, the article itself marked among them
  const others = screen.getByRole("heading", { name: "Bei allen Ketten" }).parentElement!;
  expect(within(others).getByRole("link", { name: /S-BUDGET Vollmilch.*vergleichbar/ })).toBeTruthy();
  expect(within(others).getByText(/dieser Artikel/)).toBeTruthy();

  // the list is there again at once, before the server has answered
  fireEvent.click(screen.getByRole("link", { name: "Zur Suche" }));
  expect(screen.getByRole("link", { name: "Clever Vollmilch" })).toBeTruthy();
});

test("the basket ranks the chains on what they all sell", async () => {
  const price = (chain: string, chainName: string, cost: number) => ({
    chain,
    product: { ...milk, chain, chainName, id: chain },
    cost,
    regularCost: cost,
  });
  fakeServer({
    "GET /api/basket": {
      lines: [
        { label: "Vollmilch", sizeText: "1 l", prices: [price("hofer", "HOFER", 1.09), price("billa", "BILLA", 1.15)] },
      ],
      chains: [
        { chain: "hofer", name: "HOFER", found: 1, total: 1.09, regularTotal: 1.09, sharedTotal: 1.09 },
        { chain: "billa", name: "BILLA", found: 1, total: 1.15, regularTotal: 1.15, sharedTotal: 1.15 },
      ],
      shared: 1,
    },
  });
  open("/warenkorb");
  expect(await screen.findByRole("heading", { name: "Wer ist am günstigsten?" })).toBeTruthy();
  expect(screen.getByText(/\+ € 0,06/)).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Vollmilch 1 l" })).toBeTruthy();
});

test("a long list is read in parts", async () => {
  const offer = (id: number) => ({
    ...milk,
    source: "x",
    id: String(id),
    title: `Aktion ${id}`,
    description: null,
    brand: null,
    validFrom: null,
    validTo: null,
    conditions: null,
    requiresLoyalty: false,
    productId: null,
  });
  fakeServer({
    "GET /api/offers": (call: Call) => ({
      total: 2,
      chains: [],
      items: [offer(call.url.includes("offset=1") ? 2 : 1)],
    }),
  });
  open("/aktionen");
  fireEvent.click(await screen.findByRole("button", { name: "Mehr anzeigen" }));
  expect(await screen.findByText("Aktion 2")).toBeTruthy();
  expect(screen.getByText("Aktion 1")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Mehr anzeigen" })).toBeNull();
});

test("the admin area asks for the password and says when it is wrong", async () => {
  fakeServer({
    ...admin,
    "GET /api/admin/session": { enabled: true, signedIn: false },
    "POST /api/admin/login": (call: Call) =>
      (call.body as { password: string }).password === "richtig"
        ? { enabled: true, signedIn: true }
        : new Refusal(401, "wrong_password"),
  });
  open("/verwaltung");
  const field = await screen.findByLabelText("Passwort");
  fireEvent.change(field, { target: { value: "falsch" } });
  fireEvent.click(screen.getByRole("button", { name: "Anmelden" }));
  expect(await screen.findByText("Das Passwort stimmt nicht.")).toBeTruthy();
  fireEvent.change(field, { target: { value: "richtig" } });
  fireEvent.click(screen.getByRole("button", { name: "Anmelden" }));
  expect(await screen.findByRole("button", { name: "Abmelden" })).toBeTruthy();
});

test("without a password the admin area explains how to set one", async () => {
  fakeServer({ "GET /api/admin/session": { enabled: false, signedIn: false } });
  open("/verwaltung");
  expect(await screen.findByText("FESCHTGSPORT_ADMIN_PASSWORD")).toBeTruthy();
});

test("the schedule for all articles can be changed and is sent with the other settings", async () => {
  const calls = fakeServer(admin);
  open("/verwaltung/zeitplan");
  const articles = within(await screen.findByRole("group", { name: "Artikel und Preise" }));
  fireEvent.change(articles.getByLabelText("1. Uhrzeit für Artikel und Preise"), { target: { value: "03:30" } });
  fireEvent.click(articles.getByRole("button", { name: "Sonntag" }));
  fireEvent.click(screen.getByRole("button", { name: "Speichern" }));
  expect(await screen.findByText("Gespeichert.")).toBeTruthy();
  const sent = calls.find((call) => call.method === "PUT");
  expect(sent?.body).toEqual({ ...settings, catalog: { ...everyDay, times: ["03:30"], days: [0, 1, 2, 3, 4, 5] } });
  expect(sent?.headers["X-Feschtgsport"]).toBe("1");
});

test("a schedule without a weekday can't be saved", async () => {
  fakeServer({ ...admin, "GET /api/admin/settings": { ...settings, offers: { ...everyDay, days: [2] } } });
  open("/verwaltung/zeitplan");
  const offers = within(await screen.findByRole("group", { name: "Aktionen" }));
  fireEvent.click(offers.getByRole("button", { name: "Mittwoch" }));
  expect((screen.getByRole("button", { name: "Speichern" }) as HTMLButtonElement).disabled).toBe(true);
});

test("all products can be updated by hand", async () => {
  const running = {
    job: {
      kind: "collect",
      trigger: "manual",
      running: true,
      started: "2026-12-14T21:00:00+01:00",
      finished: null,
      error: null,
      message: null,
      results: [],
    },
    nextRuns: [],
  };
  const calls = fakeServer({ ...admin, "POST /api/admin/job/collect": running });
  open("/verwaltung");
  fireEvent.click(await screen.findByRole("button", { name: "Nur Artikel und Preise" }));
  expect(await screen.findByRole("button", { name: "Abbrechen" })).toBeTruthy();
  expect(calls.find((call) => call.method === "POST")?.body).toEqual({ kind: "catalog" });
});

test("a source can be taken out of the schedules", async () => {
  const calls = fakeServer(admin);
  open("/verwaltung/quellen");
  fireEvent.click(await screen.findByRole("switch", { name: /billa/ }));
  await waitFor(() => expect(calls.some((call) => call.method === "PUT")).toBe(true));
  expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ ...settings, disabledSources: ["billa"] });
});
