import type { GuideData } from "@/lib/types";

const RULES: Array<{ key: string; terms: string[] }> = [
  { key: "intrare", terms: ["intrare", "acces", "bilet"] },
  { key: "bratara", terms: ["bratar", "bani", "plata", "top"] },
  { key: "plaja", terms: ["plaj", "mare", "nisip"] },
  { key: "transport", terms: ["tren", "bus", "transport", "parcare"] }
];

/** Alege răspunsul potrivit pentru o căutare liberă în Ghidul Rapid. */
export function resolveGuideAnswer(query: string, guide: GuideData): string {
  const q = query.trim().toLowerCase();
  const rule = RULES.find(({ terms }) => terms.some((term) => q.includes(term)));
  return (rule && guide.answers[rule.key]) || guide.defaultAnswer;
}
