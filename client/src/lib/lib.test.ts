import { expect, test } from "vitest";
import { headline } from "../admin/headline";
import { fit, pageLabel } from "../leaflets/layout";
import { priceTicks, steps, timeTicks } from "../prices/chart";
import { discount, duration, euro, fullName, shortDate, validity } from "./format";
import { atHome } from "./network";
import { followOldLink, route } from "./router";
import { describe as describeSchedule, problem } from "./schedule";

const everyDay = [0, 1, 2, 3, 4, 5, 6];

test("prices and dates are written the Austrian way", () => {
  expect(euro(2.5)).toBe("€ 2,50");
  expect(euro(null)).toBe("");
  expect(shortDate("2026-12-14")).toBe("Mo 14.12.");
  expect(validity("2026-12-17", "2026-12-24", "2026-12-14")).toBe("ab Do 17.12.");
  expect(validity("2026-12-10", "2026-12-16", "2026-12-14")).toBe("bis Mi 16.12.");
  expect(validity(null, null, "2026-12-14")).toBe("solange der Vorrat reicht");
  expect(duration("2026-12-14T06:15:00Z", "2026-12-14T07:20:00Z")).toBe("1 h 5 min");
});

test("a discount needs a higher regular price", () => {
  expect(discount(1.5, 2)).toBe(25);
  expect(discount(2, 2)).toBe(0);
  expect(discount(null, 2)).toBe(0);
});

test("the brand is not written twice", () => {
  expect(fullName("Clever", "Vollmilch")).toBe("Clever Vollmilch");
  expect(fullName("Clever", "CLEVER Vollmilch")).toBe("CLEVER Vollmilch");
});

test("addresses survive slashes in an id, and old links still work", () => {
  expect(route("preise", "spar", "a/b")).toBe("/preise/spar/a%2Fb");
  history.replaceState(null, "", "/#spar-flugblatt%2Fkw%2051");
  followOldLink();
  expect(location.pathname).toBe("/flugblatt/spar-flugblatt/kw%2051");
});

test("schedules are described in words", () => {
  expect(describeSchedule({ enabled: true, times: ["18:00", "06:15"], days: everyDay })).toBe(
    "jeden Tag um 06:15 und 18:00",
  );
  expect(describeSchedule({ enabled: true, times: ["06:15"], days: [3, 0] })).toBe("Mo, Do um 06:15");
  expect(describeSchedule({ enabled: false, times: ["06:15"], days: everyDay })).toBe("ausgeschaltet");
  expect(problem({ enabled: true, times: [""], days: everyDay })).not.toBe("");
  expect(problem({ enabled: true, times: ["06:15"], days: [] })).not.toBe("");
});

test("a wide screen shows two pages, a phone one", () => {
  expect(fit(1200, 800, 0.75)).toEqual({ width: 600, height: 800, spread: true });
  expect(fit(390, 700, 0.75)).toEqual({ width: 390, height: 520, spread: false });
  expect(pageLabel(0, 24, true)).toBe("Seite 1 von 24");
  expect(pageLabel(1, 24, true)).toBe("Seiten 2–3 von 24");
  expect(pageLabel(23, 24, true)).toBe("Seite 24 von 24");
});

test("a price holds until the next one, the last until the article was last seen", () => {
  const point = (date: string, price: number | null) => ({
    date,
    price,
    regularPrice: null,
    loyaltyPrice: null,
    onPromotion: false,
  });
  const spans = steps([point("2026-12-01", 1), point("2026-12-03", null), point("2026-12-05", 2)], "2026-12-14");
  expect(spans.map((span) => (span.to - span.from) / 86_400_000)).toEqual([4, 9]);
  expect(steps([], "2026-12-14")).toEqual([]);
});

test("axis ticks enclose all prices with round values", () => {
  for (const [lowest, highest] of [
    [1.39, 1.59],
    [0.05, 0.05],
    [2, 2],
    [9.99, 249],
  ]) {
    const ticks = priceTicks(lowest, highest);
    expect(ticks[0]).toBeLessThanOrEqual(lowest);
    expect(ticks.at(-1)).toBeGreaterThanOrEqual(highest);
    expect(ticks.length).toBeLessThanOrEqual(7);
    expect(ticks.length).toBeGreaterThan(1);
  }
  expect(timeTicks(0, 86_400_000, 5)).toHaveLength(2);
});

test("the job's headline counts finished sources", () => {
  const result = { source: "a", kind: "offers" as const, records: 0, products: 0, offers: 0, leaflets: 0, requests: 0 };
  const job = {
    kind: "collect" as const,
    trigger: "manual",
    running: true,
    started: "",
    finished: null,
    error: null,
    message: null,
    results: [
      { ...result, status: "ok", error: null },
      { ...result, status: "running", error: null },
    ],
  };
  expect(headline(job)).toBe("Sammlung läuft: 1 von 2 Quellen fertig");
  expect(headline({ ...job, running: false, error: "cancelled" })).toBe("Sammlung abgebrochen");
});

test("atHome knows the addresses of a home network", () => {
  for (const host of ["10.0.0.10", "192.168.1.5", "localhost", "tower", "nas.local", "fritz.box", "[::1]"]) {
    expect(atHome(host), host).toBe(true);
  }
  for (const host of ["feschtgsport.tunefishservers.net", "8.8.8.8", "172.32.0.1", "example.org"]) {
    expect(atHome(host), host).toBe(false);
  }
});
