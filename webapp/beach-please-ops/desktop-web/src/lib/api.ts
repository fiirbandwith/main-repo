import { FESTIVAL_DATA } from "@/lib/data/festival";
import type {
  AiCrowdAlert,
  CameraDetectionResult,
  CameraInfo,
  FestivalCmsData,
  HeatmapZone,
} from "@/types/festival";
import type { FestivalData } from "@/lib/types";
import type {
  AiCrowdAlert,
  CameraDetectionResult,
  CameraInfo,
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

  resetCms: () => requestOpsApi<FestivalCmsData>("/cms/reset", "POST"),

  getHeatmap: () => requestOpsApi<HeatmapZone[]>("/heatmap"),

  updateHeatmap: (updates: Record<string, number>, source: string) =>
    requestOpsApi<HeatmapZone[]>("/heatmap", "PATCH", { updates, source }),

  applyPreset: (preset: HeatmapPreset) =>
    requestOpsApi<HeatmapZone[]>("/heatmap/preset", "POST", { preset }),

  getCameras: () => requestOpsApi<CameraInfo[]>("/cctv/cameras"),

  getAiAlert: () => requestOpsApi<AiCrowdAlert>("/ai/alert"),

  triggerAiAnalyze: () =>
    requestOpsApi<AiCrowdAlert>("/ai/analyze", "POST"),

  getCameraDetection: (cameraId: string) =>
    requestOpsApi<CameraDetectionResult>(
      `/cctv/cameras/${encodeURIComponent(cameraId)}/detection`
    ),

  getCameraFrameUrl: (cameraId: string, frameTick: number) =>
    `${OPS_API_URL}/cctv/cameras/${encodeURIComponent(cameraId)}/frame.jpg?t=${frameTick}`,
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });

  if (!res.ok) {
    throw new Error(`Backend request failed: ${res.status} ${res.statusText}`);
  }

  return (await res.json()) as T;
}

export const opsApi = {
  getCms: () => request<FestivalCmsData>("/api/v1/cms"),
  saveCms: (cms: FestivalCmsData) =>
    request<FestivalCmsData>("/api/v1/cms", {
      method: "PUT",
      body: JSON.stringify(cms),
    }),
  resetCms: () =>
    request<FestivalCmsData>("/api/v1/cms/reset", { method: "POST" }),
  getHeatmap: () => request<HeatmapZone[]>("/api/v1/heatmap"),
  updateHeatmap: (updates: Record<string, number>, source: string) =>
    request<HeatmapZone[]>("/api/v1/heatmap", {
      method: "PATCH",
      body: JSON.stringify({ updates, source }),
    }),
  applyPreset: (preset: "concert" | "apus" | "pauza") =>
    request<HeatmapZone[]>("/api/v1/heatmap/preset", {
      method: "POST",
      body: JSON.stringify({ preset }),
    }),
  getCameras: () => request<CameraInfo[]>("/api/v1/cctv/cameras"),
  getCameraDetection: (cameraId: string) =>
    request<CameraDetectionResult>(
      `/api/v1/cctv/cameras/${encodeURIComponent(cameraId)}/detection`,
    ),
  getCameraFrameUrl: (cameraId: string, frameTick: number) =>
    `${API_URL}/api/v1/cctv/cameras/${encodeURIComponent(cameraId)}/frame.jpg?t=${frameTick}`,
  getAiAlert: () => request<AiCrowdAlert>("/api/v1/ai/alert"),
  triggerAiAnalyze: () =>
    request<AiCrowdAlert>("/api/v1/ai/analyze", { method: "POST" }),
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
    return (await res.json()) as FestivalData;
  } catch {
    return FESTIVAL_DATA;
  }
}
