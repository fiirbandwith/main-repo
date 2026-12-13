import { withScheduleDefaults } from "@/components/features/smart-lineup/lineup";
import { FESTIVAL_DATA } from "@/lib/data/festival";
import type { FestivalData } from "@/lib/types";
import type {
  AiCrowdAlert,
  CameraDetectionResult,
  CameraInfo,
  FeedbackSubmission,
  FeedbackSummary,
  FestivalCmsData,
  HeatmapZone,
} from "@/types/festival";

const API_URL =
  process.env.API_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
const OPS_API_URL = `${API_URL.replace(/\/+$/, "")}/api/v1`;

type HeatmapPreset = "concert" | "apus" | "pauza";

async function requestOpsApi<T>(
  path: string,
  method: "GET" | "POST" | "PUT" | "PATCH" = "GET",
  body?: unknown
): Promise<T> {
  const response = await fetch(`${OPS_API_URL}${path}`, {
    method,
    cache: "no-store",
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });

  if (!response.ok) {
    const details = await response.text();
    throw new Error(
      `Ops API ${method} ${path} failed (${response.status} ${response.statusText})${
        details ? `: ${details}` : ""
      }`
    );
  }

  return (await response.json()) as T;
}

export const opsApi = {
  getCms: () => requestOpsApi<FestivalCmsData>("/cms"),

  saveCms: (cms: FestivalCmsData) =>
    requestOpsApi<FestivalCmsData>("/cms", "PUT", cms),

  delaySchedule: (itemId: string, delayMin: number) =>
    requestOpsApi<FestivalCmsData>(
      `/cms/schedule/${encodeURIComponent(itemId)}/delay`,
      "POST",
      { delayMin }
    ),

  resetCms: () => requestOpsApi<FestivalCmsData>("/cms/reset", "POST"),

  getHeatmap: () => requestOpsApi<HeatmapZone[]>("/heatmap"),

  updateHeatmap: (updates: Record<string, number>, source: string) =>
    requestOpsApi<HeatmapZone[]>("/heatmap", "PATCH", { updates, source }),

  applyPreset: (preset: HeatmapPreset) =>
    requestOpsApi<HeatmapZone[]>("/heatmap/preset", "POST", { preset }),

  getCameras: () => requestOpsApi<CameraInfo[]>("/cctv/cameras"),

  getAiAlert: () => requestOpsApi<AiCrowdAlert>("/ai/alert"),

  getFeedbackSummary: () => requestOpsApi<FeedbackSummary>("/feedback/summary"),

  submitFeedback: (feedback: FeedbackSubmission) =>
    requestOpsApi<{ report_id: string; summary: FeedbackSummary }>("/feedback", "POST", feedback),

  triggerAiAnalyze: () =>
    requestOpsApi<AiCrowdAlert>("/ai/analyze", "POST"),

  getCameraDetection: (cameraId: string) =>
    requestOpsApi<CameraDetectionResult>(
      `/cctv/cameras/${encodeURIComponent(cameraId)}/detection`
    ),

  getCameraFrameUrl: (cameraId: string, frameTick: number) =>
    `${OPS_API_URL}/cctv/cameras/${encodeURIComponent(cameraId)}/frame.jpg?t=${frameTick}`,
};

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
    const data = (await res.json()) as FestivalData;
    return { ...data, schedule: data.schedule.map(withScheduleDefaults) };
  } catch {
    return FESTIVAL_DATA;
  }
}
