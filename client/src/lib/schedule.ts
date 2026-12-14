import type { Kind, Schedule } from "../api/types";

export const DAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];
export const DAY_NAMES = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];

/** How the three kinds of sources are called on the page. */
export const KIND_NAMES: Record<Kind, string> = {
  catalog: "Artikel und Preise",
  offers: "Aktionen",
  leaflets: "Flugblätter",
};

/** "jeden Tag um 06:15 und 18:00" */
export function describe(schedule: Schedule): string {
  if (!schedule.enabled) {
    return "ausgeschaltet";
  }
  const days = [...schedule.days].sort((first, second) => first - second);
  const names = days.map((day) => DAYS[day]).join(", ");
  const times = [...schedule.times].sort();
  const last = times.at(-1) ?? "";
  const list = times.length > 1 ? `${times.slice(0, -1).join(", ")} und ${last}` : last;
  return `${days.length === 7 ? "jeden Tag" : names} um ${list}`;
}

/** What has to be fixed before the schedule can be saved, or nothing. */
export function problem(schedule: Schedule): string {
  if (schedule.days.length === 0) {
    return "Mindestens einen Wochentag wählen.";
  }
  return schedule.times.some((time) => !/^\d\d:\d\d$/.test(time)) ? "Bitte jede Uhrzeit ausfüllen." : "";
}
