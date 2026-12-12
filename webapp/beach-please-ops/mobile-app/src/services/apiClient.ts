export const MOBILE_API_BASE =
  process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000";

export const MOBILE_WS_URL =
  process.env.EXPO_PUBLIC_WS_URL || "ws://localhost:8000/ws/ops";

export async function fetchMobileSnapshot() {
  const res = await fetch(`${MOBILE_API_BASE}/api/v1/integration/snapshot`);
  if (!res.ok) throw new Error("Nu s-a putut încărca starea festivalului.");
  return res.json();
}

export async function patchZoneDensityMobile(zoneId: string, density: number) {
  const res = await fetch(`${MOBILE_API_BASE}/api/v1/heatmap`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      updates: { [zoneId]: density },
      source: "mobile-field-team",
    }),
  });
  if (!res.ok) throw new Error("Eroare actualizare densitate.");
  return res.json();
}
