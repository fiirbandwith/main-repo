from collections import defaultdict, deque
import json
import os
import cv2
import numpy as np
from model_adapters import PersonTrack, VLMAnomalyVerifier


class CrowdAnalyticsEngine:
    def __init__(
        self,
        calibration_path: str = "calibration.json",
        density_threshold_sqm: float = 3.5,
        grid_cell_meters: float = 2.0,
    ):
        self.density_threshold_sqm = density_threshold_sqm
        self.grid_cell_meters = grid_cell_meters
        self.calibration = self._load_calibration(calibration_path)

        self.H = np.array(self.calibration["homography_matrix"], dtype=np.float32)
        self.meters_per_px = float(self.calibration["meters_per_map_pixel"])
        self.map_w, self.map_h = self.calibration["map_resolution"]
        self.zones = self.calibration.get("zones", [])

        # Istoric in memorie per track_id (efemer, fara date biometrice)
        self.last_pos_2d: dict[int, tuple[float, float, float]] = {}  # id -> (x, y, timestamp)
        self.dwell_time: dict[int, float] = defaultdict(float)
        self.immobile_fall_time: dict[int, float] = defaultdict(float)

        # Istoric cozi (#1): track_id-uri active in zona si timestamp-uri de iesire (servire)
        self.active_in_zone: dict[str, set[int]] = defaultdict(set)
        self.service_completions: dict[str, deque[float]] = defaultdict(deque)

    def _load_calibration(self, path: str) -> dict:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

        # Fallback automat daca nu s-a rulat inca calibrate.py
        return {
            "video_resolution": [1280, 720],
            "map_resolution": [1200, 800],
            "homography_matrix": np.eye(3).tolist(),
            "meters_per_map_pixel": 0.04,
            "zones": [],
            "is_fallback": True,
        }

    @property
    def is_fallback_calibration(self) -> bool:
        return bool(self.calibration.get("is_fallback", False))

    def _project_to_map(self, foot_points: list[tuple[float, float]]) -> np.ndarray:
        if not foot_points:
            return np.empty((0, 2), dtype=np.float32)
        pts = np.array(foot_points, dtype=np.float32).reshape(-1, 1, 2)
        projected = cv2.perspectiveTransform(pts, self.H).reshape(-1, 2)
        return projected

    def _point_in_polygon(self, point: tuple[float, float], polygon: list[list[int]]) -> bool:
        poly_np = np.array(polygon, dtype=np.int32)
        return cv2.pointPolygonTest(poly_np, point, False) >= 0

    def process_frame(
        self,
        frame: np.ndarray,
        tracks: list[PersonTrack],
        timestamp_sec: float,
        frame_idx: int,
        inference_ms: float,
        vlm_verifier: VLMAnomalyVerifier,
    ) -> dict:
        projected_pts = self._project_to_map([t.foot_point for t in tracks])

        points_2d = []
        alerts = []
        zone_counts: dict[str, set[int]] = defaultdict(set)

        # Dimensiunea unei celule de grid in pixeli harta
        cell_px = max(self.grid_cell_meters / max(self.meters_per_px, 1e-5), 10.0)
        cell_area_sqm = self.grid_cell_meters ** 2
        grid_counts: dict[tuple[int, int], int] = defaultdict(int)
        grid_speeds: dict[tuple[int, int], list[float]] = defaultdict(list)

        for track, (mx, my) in zip(tracks, projected_pts):
            # 1. Viteza si Dwell Time
            speed_mps = 0.0
            dt = 0.2
            if track.track_id in self.last_pos_2d:
                px, py, prev_ts = self.last_pos_2d[track.track_id]
                dt = max(timestamp_sec - prev_ts, 1e-3)
                dist_meters = float(np.hypot(mx - px, my - py)) * self.meters_per_px
                speed_mps = min(dist_meters / dt, 6.0)  # filtrare outlieri

            self.last_pos_2d[track.track_id] = (float(mx), float(my), timestamp_sec)

            if speed_mps < 0.35:
                self.dwell_time[track.track_id] += dt
            else:
                self.dwell_time[track.track_id] = max(0.0, self.dwell_time[track.track_id] - dt * 0.5)

            points_2d.append({
                "track_id": track.track_id,
                "x": round(float(mx), 1),
                "y": round(float(my), 1),
                "speed_mps": round(speed_mps, 2),
                "dwell_sec": round(self.dwell_time[track.track_id], 1),
            })

            # 2. Acumulare pe grid-ul de densitate (#2 & #3)
            if 0 <= mx < self.map_w and 0 <= my < self.map_h:
                gx, gy = int(mx // cell_px), int(my // cell_px)
                grid_counts[(gx, gy)] += 1
                grid_speeds[(gx, gy)].append(speed_mps)

            # 3. Verificare apartenenta la zone ROI (Cozi #1 / Tranzit #2)
            person_zone_context = "zona deschisa"
            for z in self.zones:
                if self._point_in_polygon(track.foot_point, z["video_polygon"]):
                    zone_counts[z["zone_id"]].add(track.track_id)
                    person_zone_context = f"{z['zone_id']} ({z['zone_type']})"

            # 4. Detectie anomalii (#8 - Persoana cazuta / imobila)
            if track.is_pose_fallen and speed_mps < 0.25:
                self.immobile_fall_time[track.track_id] += dt
                if self.immobile_fall_time[track.track_id] >= 2.0:
                    verdict = vlm_verifier.verify(frame, track, zone_context=person_zone_context)
                    if verdict.is_emergency:
                        alerts.append({
                            "alert_id": f"anomaly_{track.track_id}",
                            "type": "ANOMALY",
                            "severity": "CRITICAL",
                            "x": round(float(mx), 1),
                            "y": round(float(my), 1),
                            "bbox": [round(v, 1) for v in track.bbox],
                            "message": f"[{verdict.source}] {verdict.category}: {verdict.reasoning}",
                            "recommended_action": "Trimite echipa medicala / securitate la coordonatele marcate.",
                        })
            else:
                self.immobile_fall_time[track.track_id] = 0.0

        # 5. Calcul Queue Intelligence (#1)
        queues_output = []
        for z in self.zones:
            if z.get("zone_type") != "queue":
                continue
            zid = z["zone_id"]
            current_ids = zone_counts[zid]
            prev_ids = self.active_in_zone[zid]

            # Persoanele care au parasit zona sunt considerate servite
            exited = prev_ids - current_ids
            for _ in exited:
                self.service_completions[zid].append(timestamp_sec)
            self.active_in_zone[zid] = current_ids

            # Fereastra mobila de 60 secunde pentru rata de servire
            while self.service_completions[zid] and (timestamp_sec - self.service_completions[zid][0] > 60.0):
                self.service_completions[zid].popleft()

            observed_rate = float(len(self.service_completions[zid]))
            # Rata de baza 4.0 pers/min pana se acumuleaza istoric suficient
            effective_rate = max(observed_rate, 4.0) if timestamp_sec < 30.0 else max(observed_rate, 1.5)
            count = len(current_ids)
            est_wait_min = round(count / effective_rate, 1)

            status = "LOW" if est_wait_min < 3 else ("MODERATE" if est_wait_min < 8 else "HIGH")
            queues_output.append({
                "zone_id": zid,
                "count": count,
                "service_rate_per_min": round(effective_rate, 1),
                "est_wait_min": est_wait_min,
                "status": status,
                "map_center": z.get("map_center", [self.map_w / 2, self.map_h / 2]),
            })

        # 6. Calcul Densitate Maxima & Alerte Bottleneck / Predictive Control (#2 & #4)
        max_density_sqm = 0.0
        for (gx, gy), cnt in grid_counts.items():
            density_sqm = cnt / cell_area_sqm
            if density_sqm > max_density_sqm:
                max_density_sqm = density_sqm

            avg_speed = float(np.mean(grid_speeds[(gx, gy)])) if grid_speeds[(gx, gy)] else 0.0
            if density_sqm >= self.density_threshold_sqm and avg_speed < 0.35:
                cx = (gx + 0.5) * cell_px
                cy = (gy + 0.5) * cell_px
                alerts.append({
                    "alert_id": f"bottleneck_{gx}_{gy}",
                    "type": "BOTTLENECK",
                    "severity": "HIGH",
                    "x": round(cx, 1),
                    "y": round(cy, 1),
                    "message": f"Imbulzeala detectata: {density_sqm:.1f} pers/mp (viteza {avg_speed:.2f} m/s).",
                    "recommended_action": "Nudging (#4): Trimite notificari cu ruta ocolitoare si oferta flash la barul liber.",
                })

        return {
            "frame_idx": frame_idx,
            "timestamp_sec": round(timestamp_sec, 2),
            "inference_ms": round(inference_ms, 1),
            "total_people": len(tracks),
            "max_density_sqm": round(max_density_sqm, 2),
            "points_2d": points_2d,
            "queues": queues_output,
            "alerts": alerts,
        }
