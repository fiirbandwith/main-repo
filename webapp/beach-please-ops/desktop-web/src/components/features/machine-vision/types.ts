export type MapPoint = { x: number; y: number };

export interface FciCamera {
  id: string;
  name: string;
  location: string;
  enabled: boolean;
  source_mode: "demo" | "image" | "video";
  map_position: number[] | null;
  direction_deg: number;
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
  max_density_sqm: number;
  points_2d: Array<{ id: string; camera_id: string; x: number; y: number; dwell_sec: number }>;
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
}

export interface FciMapOverlay {
  telemetry: FciTelemetry | null;
  cameras: FciCamera[];
}
