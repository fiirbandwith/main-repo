// Self-check pentru lineup.ts (Node >= 22.6):
//   node --experimental-strip-types src/components/features/smart-lineup/lineup.check.mjs
import assert from "node:assert/strict";
import { detectConflicts, displayStart, suggestSplit, toFestivalMinutes, withScheduleDefaults } from "./lineup.ts";

const slot = (id, time, durationMin, place, delayMin = 0) => ({ id, title: id, time, durationMin, place, delayMin });
const ranges = (result) => result.segments.map((s) => [s.item.id, s.from, s.to]);

// Suprapunere parțială: schimbarea la mijloc, plus 5 min de mers.
const a = slot("a", "20:00", 60, "Main");
const b = slot("b", "20:30", 60, "Beach");
assert.deepEqual(ranges(suggestSplit(a, b)), [["a", 1200, 1245], ["b", 1250, 1290]]);
assert.deepEqual(suggestSplit(b, a), suggestSplit(a, b));

// Conținere: setul scurt integral, restul celui lung.
const long = slot("long", "20:00", 180, "Main");
const short = slot("short", "21:00", 30, "Beach");
assert.deepEqual(ranges(suggestSplit(long, short)), [["long", 1200, 1255], ["short", 1260, 1290], ["long", 1295, 1380]]);

// După miezul nopții și întârzieri.
assert.equal(toFestivalMinutes("01:45"), 1545);
assert.equal(toFestivalMinutes("25:00"), null);
assert.equal(displayStart(slot("x", "23:50", 60, "Main", 20)), "00:10");
assert.equal(detectConflicts([slot("late", "00:00", 60, "Beach"), slot("early", "23:30", 60, "Main")]).length, 1);

// Aceeași scenă: semnalat, fără sugestie. Cap la cap: fără conflict.
assert.equal(suggestSplit(a, slot("c", "20:30", 60, "main ")).kind, "same-stage");
assert.equal(suggestSplit(a, slot("d", "21:00", 60, "Beach")), null);

// Trei seturi: cel lung se suprapune cu ambele următoare.
const pairs = detectConflicts([slot("C", "23:00", 30, "VIP"), slot("A", "20:00", 240, "Main"), slot("B", "21:00", 60, "Beach")]);
assert.deepEqual(pairs.map(([x, y]) => x.id + y.id), ["AB", "AC"]);

// Backend vechi: aceleași id-uri ca în backend-ul nou și fără NaN.
const old = withScheduleDefaults({ time: "17:30", title: "Deschiderea Porților & Warm-Up" });
assert.equal(old.id, "17-30-deschiderea-portilor-warm-up");
assert.equal(displayStart(old), "17:30");

console.log("lineup.ts OK");
