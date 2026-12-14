import type { PricePoint } from "../api/types";
import { day } from "../lib/format";

/** A price and the time it was valid, in milliseconds. */
export interface Step {
  from: number;
  to: number;
  point: PricePoint;
}

/** Turns "from this day on" entries into spans; the last one lasts until the article was last seen. */
export function steps(history: PricePoint[], until: string): Step[] {
  const priced = history.filter((point) => point.price !== null);
  const last = priced.at(-1);
  if (!last) {
    return [];
  }
  const end = Math.max(day(until).getTime(), day(last.date).getTime() + 86_400_000);
  return priced.map((point, index) => ({
    from: day(point.date).getTime(),
    to: index + 1 < priced.length ? day(priced[index + 1].date).getTime() : end,
    point,
  }));
}

/** About `wanted` round values that enclose all prices, e.g. 1.00, 1.20, 1.40. */
export function priceTicks(lowest: number, highest: number, wanted = 4): number[] {
  const span = Math.max(highest - lowest, highest * 0.1, 0.1);
  const rough = span / wanted;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((factor) => factor * size).find((candidate) => candidate >= rough) ?? 10 * size;
  const first = Math.max(0, Math.floor((lowest - span * 0.05) / step));
  const ticks = [];
  for (let index = first; ticks.length === 0 || ticks[ticks.length - 1] < highest; index += 1) {
    ticks.push(Number((index * step).toFixed(4)));
  }
  return ticks;
}

/** Evenly spaced moments between start and end, at most `wanted`. */
export function timeTicks(start: number, end: number, wanted: number): number[] {
  const parts = Math.max(1, Math.min(wanted - 1, Math.floor((end - start) / 86_400_000)));
  return Array.from({ length: parts + 1 }, (_, index) => start + ((end - start) * index) / parts);
}
