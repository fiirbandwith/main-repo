// Funcții pure, fără importuri de runtime, ca lineup.check.mjs să le poată rula direct în Node.
import type { ScheduleItem } from "@/lib/types";

type Timed = Pick<ScheduleItem, "time" | "durationMin" | "delayMin">;

const NIGHT_END_HOUR = 6;

/** Minute de la miezul nopții zilei de festival: 01:45 → 25:45. `null` dacă nu e HH:MM. */
export function toFestivalMinutes(hhmm: string): number | null {
  const match = /^([01]?\d|2[0-3]):([0-5]\d)$/.exec(hhmm.trim());
  if (!match) return null;
  const hour = Number(match[1]);
  return (hour < NIGHT_END_HOUR ? hour + 24 : hour) * 60 + Number(match[2]);
}

export function formatClock(minutes: number): string {
  const inDay = ((minutes % 1440) + 1440) % 1440;
  return `${String(Math.floor(inDay / 60)).padStart(2, "0")}:${String(inDay % 60).padStart(2, "0")}`;
}

/** Intervalul real al unui set, cu întârzierea inclusă. */
export function effectiveWindow(item: Timed): { start: number; end: number } | null {
  const base = toFestivalMinutes(item.time);
  if (base === null) return null;
  const start = base + item.delayMin;
  return { start, end: start + item.durationMin };
}

/** Ora de început afișată; un text care nu e HH:MM rămâne neschimbat. */
export function displayStart(item: Timed): string {
  const window = effectiveWindow(item);
  return window ? formatClock(window.start) : item.time;
}
