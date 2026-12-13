export type MapPoint = { x: number; y: number };

export interface FciCamera {
  id: string;
  name: string;
  location: string;
  enabled: boolean;
  source_mode: "demo" | "image" | "video";
  map_position: number[] | null;
  direction_deg: number;
  fov_angle_deg?: number;
  /** Physical camera model; "manual" once landmark calibration has been solved. */
  persp?: { mode: "off" | "manual"; tilt: number; height: number; range: number };
  /** Also estimate camera position + FOV from 3+ landmarks. */
  align_estimate_extra?: boolean;
  fov_polygon_map: number[][];
  align_pairs: Array<{ img: number[]; map: number[] }>;
  detector: {
    method: "yolo" | "p2pnet" | "combined";
    model: "auto" | "single_pass" | "sahi_3x3" | "sahi_4x4" | "custom";
    conf: number;
    weights: string;
  };
}

export interface FciTelemetry {
  timestamp_sec?: number;
  active_cameras_count: number;
  total_people_in_bounds: number;
  excluded_out_of_fov: number;
  tracked_people_count?: number;
  mean_speed_mps?: number | null;
  max_density_sqm: number;
  points_2d: Array<{
    id: string;
    track_id: number;
    camera_id: string;
    x: number;
    y: number;
    dwell_sec: number;
    speed_mps: number | null;
    direction_deg: number | null;
  }>;
  trajectories?: Array<{
    id: string;
    track_id: number;
    camera_id: string;
    points: Array<[number, number]>;
    speed_mps: number | null;
    direction_deg: number | null;
  }>;
  pressure_points?: Array<{
    x: number;
    y: number;
    density_sqm: number;
    mean_speed_mps: number;
    direction_deg: number | null;
    level: "MODERATE" | "HIGH";
    reason: string;
  }>;
  cameras_summary: Array<{
    camera_id: string;
    name: string;
    valid_people: number;
    map_position: [number, number];
    direction_deg: number;
  }>;
  queues: Array<{
    zone_id: string;
    count: number;
    est_wait_min: number;
    status: string;
    map_center: [number, number] | null;
  }>;
  alerts: Array<{ type: string; severity: string; message: string; action: string; x: number; y: number }>;
  /** Only present when telemetry is requested with `tracks=true`. */
  camera_results?: Record<string, FciCameraResult>;
}

/** One detection in the FCI 960×640 frame space, with the reason it was kept or excluded. */
export interface FciTrack {
  track_id: number;
  bbox: [number, number, number, number];
  kind: "box" | "point";
  conf: number;
  is_valid_fov: boolean;
  is_excluded_zone: boolean;
  is_outside_video_section: boolean;
  is_pose_fallen: boolean;
}

export interface FciCameraResult {
  tracks: FciTrack[];
  valid_count: number;
  clipped: number;
  analyzed_media_time: number | null;
  detector_mode: string | null;
  inference_ms: number | null;
  error: string | null;
}

/** Global FCI settings (GET/PUT /api/settings). */
export interface FciSettings {
  meters_per_map_pixel: number;
  /** Persons per m² (over 5×5 m cells) from which FCI raises a critical density alert. */
  density_threshold: number;
  service_rate_per_min: number;
}

/** PUT /api/cameras/{id} response. `align_errors` are metres per landmark (null = above the horizon). */
export interface FciCameraSaveResult {
  camera: FciCamera;
  align_solved: boolean;
  align_errors: Array<number | null>;
}

export interface FciMapOverlay {
  telemetry: FciTelemetry | null;
  cameras: FciCamera[];
  /** Numbered landmark markers of the camera being calibrated (map pixels). */
  alignPoints?: Array<MapPoint & { label: string }>;
  /** Coverage (FOV) polygon being drawn, shown live until it is saved. */
  pendingPolygon?: MapPoint[];
  /** Persons/m² shown as the hottest heatmap colour (the FCI alert threshold). */
  densityThreshold?: number;
  /** FCI map scale (metres per canonical map pixel), used for the 5×5 m density cells. */
  metersPerMapPixel?: number;
  /** Visual heatmap multiplier (1 = red exactly at the threshold). */
  heatmapSensitivity?: number;
}
