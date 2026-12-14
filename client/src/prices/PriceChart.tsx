import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import type { PricePoint } from "../api/types";
import { amount, euro, longDate } from "../lib/format";
import { priceTicks, steps, timeTicks } from "./chart";

const HEIGHT = 240;
const MARGIN = { top: 16, right: 64, bottom: 28, left: 48 };
const shortMonth = new Intl.DateTimeFormat("de-AT", { month: "short", year: "2-digit" });
const dayMonth = new Intl.DateTimeFormat("de-AT", { day: "numeric", month: "numeric" });

/** The width of an element, kept up to date, so text in the chart never gets scaled. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const element = ref.current;
    if (!element) {
      return;
    }
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

/**
 * The price over time as a stepped line: a price holds until the next change. Pointer or arrow
 * keys show a single price; all of them are in the table below the chart.
 */
export function PriceChart({ history, until }: { history: PricePoint[]; until: string }) {
  const [ref, width] = useWidth();
  const [chosen, setChosen] = useState<number | null>(null);
  const spans = steps(history, until);
  if (spans.length === 0) {
    return null;
  }

  const start = spans[0].from;
  const end = spans[spans.length - 1].to;
  const prices = spans.map((span) => span.point.price!);
  const yTicks = priceTicks(Math.min(...prices), Math.max(...prices));
  const [bottom, top] = [yTicks[0], yTicks[yTicks.length - 1]];
  const inner = { width: width - MARGIN.left - MARGIN.right, height: HEIGHT - MARGIN.top - MARGIN.bottom };
  /** Horizontal position of a point in time. */
  const x = (time: number) => MARGIN.left + ((time - start) / (end - start)) * inner.width;
  /** Vertical position of a price. */
  const y = (price: number) => MARGIN.top + (1 - (price - bottom) / (top - bottom)) * inner.height;
  const line = spans
    .map((span, index) => {
      const level = y(span.point.price!).toFixed(1);
      return `${index ? `V${level}` : `M${x(span.from).toFixed(1)} ${level}`}H${x(span.to).toFixed(1)}`;
    })
    .join("");
  const last = spans[spans.length - 1];
  const active = chosen === null ? null : spans[Math.min(chosen, spans.length - 1)];
  const days = end - start < 120 * 86_400_000;
  const middle = active ? x((active.from + active.to) / 2) : 0;

  /** Chooses the price that was valid at the pointer. */
  function point(event: PointerEvent<SVGSVGElement>) {
    const left = event.clientX - event.currentTarget.getBoundingClientRect().left;
    const time = start + ((left - MARGIN.left) / inner.width) * (end - start);
    const index = spans.findIndex((span) => time < span.to);
    setChosen(index === -1 ? spans.length - 1 : index);
  }

  /** Left and right go from one price to the next. */
  function onKey(event: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step) {
      event.preventDefault();
      setChosen((old) => Math.min(spans.length - 1, Math.max(0, (old ?? spans.length) + step)));
    }
  }

  return (
    <div className="chart" ref={ref} style={{ height: HEIGHT }}>
      {width > 0 && (
        <svg
          width={width}
          height={HEIGHT}
          role="img"
          tabIndex={0}
          aria-label={`Preisverlauf von ${longDate(spans[0].point.date)} bis ${longDate(until)}, zuletzt ${euro(last.point.price)}. Pfeiltasten zeigen einzelne Preise.`}
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => setChosen(null)}
          onKeyDown={onKey}
          onBlur={() => setChosen(null)}
        >
          {yTicks.map((tick) => (
            <g key={tick}>
              <line className="chart-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              <text className="chart-text" x={MARGIN.left - 8} y={y(tick) + 4} textAnchor="end">
                {amount(tick)}
              </text>
            </g>
          ))}
          {timeTicks(start, end, width < 500 ? 3 : 5).map((time, index, all) => (
            <text
              key={time}
              className="chart-text"
              x={x(time)}
              y={HEIGHT - 6}
              textAnchor={index === 0 ? "start" : index === all.length - 1 ? "end" : "middle"}
            >
              {(days ? dayMonth : shortMonth).format(time)}
            </text>
          ))}
          {active && (
            <rect
              className="chart-chosen"
              x={x(active.from)}
              y={MARGIN.top}
              width={Math.max(2, x(active.to) - x(active.from))}
              height={inner.height}
            />
          )}
          <path className="chart-area" d={`${line}V${y(bottom)}H${MARGIN.left}Z`} />
          <path className="chart-line" d={line} />
          <circle className="chart-end" cx={x(last.to)} cy={y(last.point.price!)} r={5} />
          <text className="chart-value" x={x(last.to) + 10} y={y(last.point.price!) + 5}>
            {amount(last.point.price!)}
          </text>
        </svg>
      )}
      {active && (
        <div
          className="chart-tip"
          role="status"
          style={middle > width / 2 ? { right: width - middle + 8 } : { left: middle + 8 }}
        >
          <strong>{euro(active.point.price)}</strong>
          <span>ab {longDate(active.point.date)}</span>
          {active.point.regularPrice !== null && <span>statt {euro(active.point.regularPrice)}</span>}
          {active.point.onPromotion && <span>Aktion</span>}
        </div>
      )}
    </div>
  );
}
