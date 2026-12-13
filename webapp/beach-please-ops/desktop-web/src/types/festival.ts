export type MainTabId =
  | "win-program"
  | "win-repere"
  | "win-zone"
  | "win-ghid"
  | "win-cctv"
  | "win-ai"
  | "win-harta"
  | "win-live-music"
  | "win-machine-vision";

export interface HighlightItem {
  time: string;
  text: string;
}

export interface ScheduleItem {
  id: string;
  durationMin: number;
  delayMin: number;
  time: string;
  title: string;
  place: string;
  category: "main" | "beach" | "night";
  desc: string;
}

export interface ZoneDetail {
  code: string;
  tag: string;
  name: string;
  desc: string;
  items: string[];
}

export interface FestivalCmsData {
  highlights: HighlightItem[];
  schedule: ScheduleItem[];
  zones: ZoneDetail[];
  guideAnswers: Record<string, string>;
  defaultGuideAnswer: string;
  updatedAt?: string;
}

export interface HeatmapZone {
  id: string;
  name: string;
  x: number;
  y: number;
  lat: number;
  lng: number;
  density: number;
  capacity: number;
  exitNote: string;
  source?: string;
}

export interface CameraInfo {
  id: string;
  name: string;
  shortLabel: string;
  zoneId: string;
  source: string;
  maxCapacity: number;
}

export interface CameraDetectionResult {
  cameraId: string;
  cameraName: string;
  zoneId: string;
  personCount: number;
  estimatedDensity: number;
  detectorBackend: string;
  inferenceMs: number;
  timestamp: string;
}

export interface AiCrowdAlert {
  riskLevel: "SCĂZUT" | "MODERAT" | "RIDICAT" | "CRITIC";
  targetZone: string;
  targetZoneId: string;
  peakDensity: number;
  zoneStatus: string;
  securityAdvice: string;
  triggerSource: string;
  timestamp: string;
}
