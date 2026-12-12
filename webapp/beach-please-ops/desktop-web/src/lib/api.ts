import { FESTIVAL_DATA } from "@/lib/data/festival";
import type { FestivalData } from "@/lib/types";

const API_URL =
  process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/**
 * Încarcă datele festivalului de pe backend-ul FastAPI local.
 * Dacă backend-ul nu răspunde, folosește datele incluse în aplicație,
 * astfel încât site-ul funcționează și fără el.
 */
export async function getFestivalData(): Promise<FestivalData> {
  try {
    const res = await fetch(`${API_URL}/api/festival`, {
      next: { revalidate: 30 },
      signal: AbortSignal.timeout(1500)
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as FestivalData;
  } catch {
    return FESTIVAL_DATA;
  }
}
