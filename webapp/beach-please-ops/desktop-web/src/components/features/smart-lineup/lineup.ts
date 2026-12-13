// Funcții pure, fără importuri de runtime, ca lineup.check.mjs să le poată rula direct în Node.
import type { ScheduleItem } from "@/lib/types";

type Timed = Pick<ScheduleItem, "time" | "durationMin" | "delayMin">;

const NIGHT_END_HOUR = 6;

/**
 * Un backend vechi nu trimite id, durată sau întârziere. Id-ul se calculează ca în
 * backend (schemas.py), ca favoritele să rămână valabile după actualizarea lui.
 */
export function withScheduleDefaults(item: ScheduleItem): ScheduleItem {
  const slug = `${item.time}-${item.title}`
    .normalize("NFKD")
    .replace(/[^\x00-\x7f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return {
    ...item,
    id: item.id || slug,
    durationMin: item.durationMin ?? 60,
    delayMin: item.delayMin ?? 0,
  };
}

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

export type Slot = Timed & Pick<ScheduleItem, "id" | "title" | "place">;

export const WALK_MIN = 5;

export type Suggestion =
  | { kind: "same-stage" }
  | { kind: "split"; segments: Array<{ item: Slot; from: number; to: number }> };

/**
 * Perechi care se suprapun: parcurge în ordinea orei de început și compară fiecare set
 * cu cel încă în desfășurare care se termină cel mai târziu.
 */
export function detectConflicts(favorites: Slot[]): Array<[Slot, Slot]> {
  const timed = favorites
    .flatMap((item) => {
      const window = effectiveWindow(item);
      return window ? [{ item, ...window }] : [];
    })
    .sort((a, b) => a.start - b.start || a.end - b.end);

  const pairs: Array<[Slot, Slot]> = [];
  let running: (typeof timed)[number] | undefined;
  for (const next of timed) {
    if (running && next.start < running.end) pairs.push([running.item, next.item]);
    if (!running || next.end > running.end) running = next;
  }
  return pairs;
}

/** Cum împarți timpul între două seturi; `null` dacă nu se suprapun. */
export function suggestSplit(a: Slot, b: Slot, walkMin = WALK_MIN): Suggestion | null {
  const wa = effectiveWindow(a);
  const wb = effectiveWindow(b);
  if (!wa || !wb) return null;

  const [first, second] = [
    { item: a, ...wa },
    { item: b, ...wb },
  ].sort((x, y) => x.start - y.start || y.end - x.end);
  const overlapStart = second.start;
  const overlapEnd = Math.min(first.end, second.end);
  if (overlapEnd <= overlapStart) return null;
  if (a.place.trim().toLowerCase() === b.place.trim().toLowerCase()) return { kind: "same-stage" };

  const firstLength = first.end - first.start;
  const secondLength = second.end - second.start;
  const contained = second.end <= first.end && secondLength < firstLength;
  const segments = contained
    ? [
        // Setul scurt integral, restul celui lung înainte și după.
        { item: first.item, from: first.start, to: second.start - walkMin },
        { item: second.item, from: second.start, to: second.end },
        { item: first.item, from: second.end + walkMin, to: first.end },
      ]
    : (() => {
        const middle = Math.floor((overlapStart + overlapEnd) / 2);
        return [
          { item: first.item, from: first.start, to: middle },
          { item: second.item, from: middle + walkMin, to: second.end },
        ];
      })();

  return { kind: "split", segments: segments.filter((segment) => segment.to > segment.from) };
}
