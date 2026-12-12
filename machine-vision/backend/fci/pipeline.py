"""Filtrarea detecțiilor, proiecția pe hartă și agregarea telemetriei globale."""
import math
import time

from .geometry import Projector, point_in_polygon
from .map_contract import GPS_BOUNDS, MAP_HEIGHT_PX, MAP_WIDTH_PX, METERS_PER_MAP_PIXEL


def is_fallen(det):
    x1, y1, x2, y2 = det["bbox"]
    bw, bh = x2 - x1, y2 - y1
    return bool(det.get("fallen")) or (bw > bh * 1.65 and 22 <= bw <= 85 and bh <= 45)


def process_camera(cam, run, detections, dt, mpp):
    """Aplică filtrele camerei pe detecții (coordonate canvas 960x640) și scrie rezultatul în `run`.

    `run` este starea de rulare a camerei: dwell, ultimele detecții brute și rezultatul.
    """
    proj = Projector(cam, mpp)
    tracks, points, anomalies, next_dwell = [], [], [], {}
    zone_counts = {z["zone_id"]: 0 for z in cam["zones"]}
    clipped = 0
    for idx, det in enumerate(detections):
        x1, y1, x2, y2 = det["bbox"]
        fx, fy = (x1 + x2) / 2, y2
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        point = det.get("kind") == "point"
        if point:
            fx, fy = cx, cy  # P2PNet marchează capul; din unghiurile înalte ale mulțimilor, piciorul e practic sub el
        tr = {"track_id": idx + 1, "bbox": [x1, y1, x2, y2], "foot_point": [fx, fy], "conf": det["score"],
              "kind": "point" if point else "box", "is_pose_fallen": (not point) and is_fallen(det), "is_valid_fov": False, "is_excluded_zone": False, "is_outside_video_section": False}
        tracks.append(tr)

        if cam["clip_to_video"] and len(cam["video_include_polygon"]) >= 3 and not point_in_polygon((fx, fy), cam["video_include_polygon"]):
            tr["is_outside_video_section"] = True
            clipped += 1
            continue
        if any(point_in_polygon((fx, fy), ez["polygon"]) or point_in_polygon((cx, cy), ez["polygon"]) for ez in cam["exclusion_zones"]):
            tr["is_excluded_zone"] = True
            clipped += 1
            continue
        if not proj.ready:
            continue
        mx, my, far = proj.to_map(fx, fy)
        tr["map_pt"] = [mx, my]
        if far or not (0 <= mx <= MAP_WIDTH_PX and 0 <= my <= MAP_HEIGHT_PX) or (
            cam["clip_to_fov"] and len(cam["fov_polygon_map"]) >= 3 and not point_in_polygon((mx, my), cam["fov_polygon_map"])
        ):
            clipped += 1
            continue
        tr["is_valid_fov"] = True

        prev = run["dwell"].get(tr["track_id"])
        dwell = 0.0
        if prev and math.hypot(mx - prev[0], my - prev[1]) * mpp < 0.7:
            dwell = prev[2] + dt
        next_dwell[tr["track_id"]] = (mx, my, dwell)

        for z in cam["zones"]:
            if point_in_polygon((fx, fy), z["polygon"]):
                zone_counts[z["zone_id"]] += 1
        points.append({"id": f"{cam['id']}-{tr['track_id']}", "camera_id": cam["id"],
                       "x": round(mx, 1), "y": round(my, 1), "dwell_sec": round(dwell, 1)})
        if tr["is_pose_fallen"]:
            anomalies.append({"camera_id": cam["id"], "camera_name": cam["name"], "track_id": tr["track_id"],
                              "x": round(mx, 1), "y": round(my, 1),
                              "reason": f"Posibilă postură orizontală la sol ({cam['name']})"})

    run["dwell"] = next_dwell
    run["result"] = {"tracks": tracks, "valid_points": points, "clipped": clipped,
                     "zone_counts": zone_counts, "anomalies": anomalies}


def zone_center(cam, zone, mpp):
    if zone.get("map_center"):
        return zone["map_center"]
    proj = Projector(cam, mpp)
    pts = [proj.to_map(x, y) for x, y in zone["polygon"]]
    return [
        min(MAP_WIDTH_PX, max(0, round(sum(p[0] for p in pts) / len(pts)))),
        min(MAP_HEIGHT_PX, max(0, round(sum(p[1] for p in pts) / len(pts)))),
    ]


def aggregate(cameras, runs, settings, frame_idx):
    """Telemetria globală (contractul JSON documentat în festival_crowd_intelligence.md)."""
    mpp = settings["meters_per_map_pixel"]
    all_points, anomalies, summaries, merged = [], [], [], {}
    clipped = 0
    for cam in cameras:
        res = runs.get(cam["id"], {}).get("result")
        if not cam["enabled"] or not res or not Projector(cam, mpp).ready:
            continue
        all_points += res["valid_points"]
        clipped += res["clipped"]
        anomalies += res["anomalies"]
        summaries.append({"camera_id": cam["id"], "name": cam["name"], "location": cam["location"],
                          "valid_people": len(res["valid_points"]), "clipped_out_of_fov": res["clipped"],
                          "map_position": cam["map_position"], "fov_polygon_map": cam["fov_polygon_map"],
                          "direction_deg": cam["direction_deg"], "fov_angle_deg": cam["fov_angle_deg"]})
        for z in cam["zones"]:
            m = merged.setdefault(z["zone_id"], {"zone_id": z["zone_id"], "count": 0, "map_center": zone_center(cam, z, mpp)})
            m["count"] += res["zone_counts"].get(z["zone_id"], 0)

    cell_m = 5.0
    cell_px = max(cell_m / mpp, 15.0)
    grid, max_density, hotspot = {}, 0.0, (MAP_WIDTH_PX / 2, MAP_HEIGHT_PX / 2)
    for pt in all_points:
        key = (math.floor(pt["x"] / cell_px), math.floor(pt["y"] / cell_px))
        grid[key] = grid.get(key, 0) + 1
        d = grid[key] / (cell_m * cell_m)
        if d > max_density:
            max_density = d
            hotspot = (
                min(MAP_WIDTH_PX, (key[0] + 0.5) * cell_px),
                min(MAP_HEIGHT_PX, (key[1] + 0.5) * cell_px),
            )

    queues, alerts = [], []
    for z in merged.values():
        wait = round(z["count"] / settings["service_rate_per_min"], 1)
        status = "LOW" if wait < 3 else "MODERATE" if wait < 8 else "HIGH"
        queues.append({**z, "est_wait_min": wait, "status": status})
        if status == "HIGH":
            alerts.append({"type": "QUEUE_BOTTLENECK", "severity": "MEDIUM", "x": z["map_center"][0], "y": z["map_center"][1],
                           "message": f"Coadă critică la {z['zone_id']}: {z['count']} pers (~{wait} min).",
                           "action": f"Deschide casă suplimentară la {z['zone_id']} și trimite notificare push către zonele libere."})
    thresh = settings["density_threshold"]
    if max_density >= thresh:
        alerts.append({"type": "CROWD_SURGE", "severity": "HIGH", "x": round(hotspot[0]), "y": round(hotspot[1]),
                       "message": f"Densitate critică globală ({max_density:.1f} pers/m² >= prag {thresh} pers/m²).",
                       "action": "Activează culoarele de defluire și redirecționează fluxul dinspre Poarta B."})
    for a in anomalies:
        alerts.append({"type": "ANOMALY_VLM", "severity": "CRITICAL", "x": a["x"], "y": a["y"],
                       "message": f"[{a['camera_id']}] {a['reason']}",
                       "action": f"Dispecerat Medical / Securitate la ({round(a['x'])}, {round(a['y'])})."})

    cameras_map = [
        {"camera_id": cam["id"], "map_position": cam["map_position"],
         "fov_polygon_map": cam["fov_polygon_map"], "direction_deg": cam["direction_deg"],
         "fov_angle_deg": cam["fov_angle_deg"]}
        for cam in cameras
    ]
    return {"timestamp_sec": round(time.time(), 2), "frame_idx": frame_idx,
            "map": {"width_px": MAP_WIDTH_PX, "height_px": MAP_HEIGHT_PX,
                    "meters_per_map_pixel": settings.get("meters_per_map_pixel", METERS_PER_MAP_PIXEL),
                    "coordinate_system": "canonical_map_pixel", "origin": "top_left",
                    "gps_bounds": GPS_BOUNDS},
            "cameras_map": cameras_map,
            "active_cameras_count": len(summaries), "cameras_summary": summaries,
            "total_people_in_bounds": len(all_points), "excluded_out_of_fov": clipped,
            "max_density_sqm": round(max_density, 2),
            "hotspot": {"x": round(hotspot[0]), "y": round(hotspot[1]), "density_sqm": round(max_density, 2)},
            "points_2d": all_points, "queues": queues, "alerts": alerts}
