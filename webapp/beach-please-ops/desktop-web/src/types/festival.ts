export type MainTabId =
  | "win-program"
  | "win-repere"
  | "win-zone"
  | "win-ghid"
  | "win-cctv"
  | "win-ai"
  | "win-harta"
  | "win-live-music"
  | "win-machine-vision"
  | "win-feedback";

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

export type FeedbackCategory = "audio" | "toilets" | "climate" | "staff" | "suggestion";

export interface FeedbackSubmission {
  category: FeedbackCategory;
  rating: number;
  zone_id: string;
  zone_name: string;
  comment: string;
}

export interface FeedbackSummary {
  updated_at: string;
  window_minutes: number;
  total_reports: number;
  average_rating: number | null;
  categories: Array<{
    category: FeedbackCategory;
    label: string;
    count: number;
    average_rating: number | null;
  }>;
  locations: Array<{
    zone_id: string;
    zone_name: string;
    count: number;
    average_rating: number;
  }>;
  issues: Array<{
    category: FeedbackCategory;
    label: string;
    zone_id: string;
    zone_name: string;
    count: number;
    average_rating: number;
  }>;
  active_alerts: FeedbackAlert[];
}

export interface FeedbackAlert {
  id: string;
  category: FeedbackCategory;
  label: string;
  zone_id: string;
  zone_name: string;
  count: number;
  average_rating: number;
  target_team: string;
  created_at: string;
  message: string;
}
