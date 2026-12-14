// Numbers, prices and dates the Austrian way.

const weekday = new Intl.DateTimeFormat("de-AT", { weekday: "short" });
const number = new Intl.NumberFormat("de-AT");
const collator = new Intl.Collator("de", { sensitivity: "base" });

/** "2,49" */
export function amount(value: number): string {
  return value.toFixed(2).replace(".", ",");
}

/** "€ 2,49", or nothing without a price. */
export function euro(value: number | null): string {
  return value === null ? "" : `€ ${amount(value)}`;
}

/** "4,98 €/kg" */
export function unitPrice(value: number | null, unit: string | null): string {
  return value !== null && unit ? `${amount(value)} €/${unit}` : "";
}

/** "12.340" */
export function count(value: number): string {
  return number.format(value);
}

/** A day of the server ("2026-12-14") as a local date; noon, so no time zone moves it. */
export function day(iso: string): Date {
  return new Date(`${iso}T12:00:00`);
}

/** A number with at least two digits, for dates and times. */
const two = (value: number) => String(value).padStart(2, "0");

/** "Mo 14.12." */
export function shortDate(iso: string): string {
  const date = day(iso);
  return `${weekday.format(date).replace(".", "")} ${two(date.getDate())}.${two(date.getMonth() + 1)}.`;
}

/** "14.12.2026" */
export function longDate(iso: string): string {
  const date = day(iso);
  return `${two(date.getDate())}.${two(date.getMonth() + 1)}.${date.getFullYear()}`;
}

/** A moment of the server as "Mo 14.12., 06:15". */
export function moment(iso: string): string {
  const date = new Date(iso);
  const iso8601 = `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
  return `${shortDate(iso8601)}, ${two(date.getHours())}:${two(date.getMinutes())}`;
}

/** How long something took: "45 s", "12 min", "1 h 5 min". */
export function duration(from: string, to: string): string {
  const seconds = Math.max(0, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000));
  if (seconds < 60) {
    return `${seconds} s`;
  }
  const minutes = Math.round(seconds / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** "148 MB" */
export function fileSize(bytes: number): string {
  return bytes < 1_000_000 ? `${Math.ceil(bytes / 1000)} kB` : `${count(Math.round(bytes / 1_000_000))} MB`;
}

/** Until when something is valid, seen from `today`. */
export function validity(from: string | null, to: string | null, today: string): string {
  if (from && from > today) {
    return `ab ${shortDate(from)}`;
  }
  return to ? `bis ${shortDate(to)}` : "solange der Vorrat reicht";
}

/** How much cheaper in percent, rounded; 0 when there is nothing to compare. */
export function discount(price: number | null, regular: number | null): number {
  return price !== null && regular !== null && regular > price ? Math.round((1 - price / regular) * 100) : 0;
}

/** Alphabetical order in German, umlauts included. */
export function compare(first: string, second: string): number {
  return collator.compare(first, second);
}

/** Today as the server writes days. */
export function todayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

/** Brand and name in one line, without the brand standing there twice. */
export function fullName(brand: string | null, name: string): string {
  return brand && !name.toLowerCase().includes(brand.toLowerCase()) ? `${brand} ${name}` : name;
}
