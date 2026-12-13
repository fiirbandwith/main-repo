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

    `run` păstrează track-urile efemere ale camerei, timpii de staționare și rezultatul curent.
    """
    proj = Projector(cam, mpp)
    tracks, candidates, anomalies, next_dwell = [], [], [], {}
    zone_counts = {z["zone_id"]: 0 for z in cam["zones"]}
    clipped = 0
    for idx, det in enumerate(detections):
        x1, y1, x2, y2 = det["bbox"]
        fx, fy = (x1 + x2) / 2, y2
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        point = det.get("kind") == "point"
        if point:
            fx, fy = cx, cy  # P2PNet marchează capul; din unghiurile înalte ale mulțimilor, piciorul e practic sub el
        tr = {"track_id": None, "bbox": [x1, y1, x2, y2], "foot_point": [fx, fy], "conf": det["score"],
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

        for z in cam["zones"]:
            if point_in_polygon((fx, fy), z["polygon"]):
                zone_counts[z["zone_id"]] += 1
        candidates.append({"track": tr, "x": mx, "y": my})

    active_tracks = run.setdefault("active_tracks", {})
    next_track_id = run.setdefault("next_track_id", 1)
    track_cells = {}
    bucket_size = max(1.0, 8.0 / mpp)
    for track_id, previous in active_tracks.items():
        key = (math.floor(previous["x"] / bucket_size), math.floor(previous["y"] / bucket_size))
        track_cells.setdefault(key, []).append((track_id, previous))

    possible_matches = []
    for candidate_idx, candidate in enumerate(candidates):
        cell_x, cell_y = math.floor(candidate["x"] / bucket_size), math.floor(candidate["y"] / bucket_size)
        for offset_x in (-1, 0, 1):
            for offset_y in (-1, 0, 1):
                for track_id, previous in track_cells.get((cell_x + offset_x, cell_y + offset_y), []):
                    elapsed = max(0.0, dt) * (previous.get("missed", 0) + 1)
                    max_distance = max(1.5, min(8.0, elapsed * 4.5))
                    distance = math.hypot(candidate["x"] - previous["x"], candidate["y"] - previous["y"]) * mpp
                    if distance <= max_distance:
                        possible_matches.append((distance, int(track_id), candidate_idx))
    possible_matches.sort()

    assigned_tracks, assigned_candidates = {}, {}
    for _, track_id, candidate_idx in possible_matches:
        if track_id not in assigned_tracks and candidate_idx not in assigned_candidates:
            assigned_tracks[track_id] = candidate_idx
            assigned_candidates[candidate_idx] = track_id

    next_active_tracks, points, trajectories = {}, [], []
    for candidate_idx, candidate in enumerate(candidates):
        tr, mx, my = candidate["track"], candidate["x"], candidate["y"]
        previous_id = assigned_candidates.get(candidate_idx)
        previous = active_tracks.get(str(previous_id)) if previous_id is not None else None
        if previous is None:
            track_id = next_track_id
            next_track_id += 1
            distance_m, speed, direction, dwell = 0.0, None, None, 0.0
            history = [[round(mx, 1), round(my, 1)]]
        else:
            track_id = previous_id
            distance_m = math.hypot(mx - previous["x"], my - previous["y"]) * mpp
            elapsed = dt * (previous.get("missed", 0) + 1)
            speed = round(distance_m / elapsed, 2) if elapsed > 0.05 else None
            direction = round(math.degrees(math.atan2(mx - previous["x"], previous["y"] - my)) % 360, 1) if distance_m > 0.1 else None
            dwell = previous["dwell"] + max(0.0, elapsed) if distance_m < 0.7 else 0.0
            history = list(previous["history"])
            if distance_m >= 0.15:
                history.append([round(mx, 1), round(my, 1)])
                history = history[-8:]

        tr["track_id"] = track_id
        tr["speed_mps"] = speed
        tr["direction_deg"] = direction
        next_dwell[track_id] = (mx, my, dwell)
        next_active_tracks[str(track_id)] = {
            "x": mx, "y": my, "dwell": dwell, "history": history, "missed": 0
        }
        points.append({
            "id": f"{cam['id']}-{track_id}", "track_id": track_id, "camera_id": cam["id"],
            "x": round(mx, 1), "y": round(my, 1), "dwell_sec": round(dwell, 1),
            "speed_mps": speed, "direction_deg": direction
        })
        if len(history) >= 2:
            trajectories.append({
                "id": f"{cam['id']}-{track_id}", "track_id": track_id, "camera_id": cam["id"],
                "points": history, "speed_mps": speed, "direction_deg": direction
            })

    for track_id, previous in active_tracks.items():
        if track_id not in next_active_tracks and previous.get("missed", 0) < 2:
            next_active_tracks[track_id] = {**previous, "missed": previous.get("missed", 0) + 1}
    for tr in tracks:
        if tr["track_id"] is None:
            tr["track_id"] = next_track_id
            next_track_id += 1

    for tr in tracks:
        if tr["is_pose_fallen"] and tr["is_valid_fov"]:
            anomalies.append({"camera_id": cam["id"], "camera_name": cam["name"], "track_id": tr["track_id"],
                              "x": round(tr["map_pt"][0]), "y": round(tr["map_pt"][1]),
                              "reason": f"Posibilă postură orizontală la sol ({cam['name']})"})

    run["active_tracks"] = next_active_tracks
    run["next_track_id"] = next_track_id
    run["dwell"] = next_dwell
    run["result"] = {"tracks": tracks, "valid_points": points, "clipped": clipped,
                     "trajectories": trajectories, "zone_counts": zone_counts, "anomalies": anomalies}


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
    all_points, all_trajectories, anomalies, summaries, merged = [], [], [], [], {}
    clipped = 0
    for cam in cameras:
        res = runs.get(cam["id"], {}).get("result")
        if not cam["enabled"] or not res or not Projector(cam, mpp).ready:
            continue
        all_points += res["valid_points"]
        all_trajectories += res.get("trajectories", [])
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
    total_speed, moving_count = 0.0, 0
    for pt in all_points:
        key = (math.floor(pt["x"] / cell_px), math.floor(pt["y"] / cell_px))
        cell = grid.setdefault(key, {"count": 0, "speed_total": 0.0, "motion_count": 0, "vx": 0.0, "vy": 0.0})
        cell["count"] += 1
        if pt["speed_mps"] is not None:
            speed = pt["speed_mps"]
            cell["speed_total"] += speed
            cell["motion_count"] += 1
            total_speed += speed
            moving_count += 1
            if pt["direction_deg"] is not None:
                angle = math.radians(pt["direction_deg"])
                cell["vx"] += speed * math.sin(angle)
                cell["vy"] -= speed * math.cos(angle)
        d = cell["count"] / (cell_m * cell_m)
        if d > max_density:
            max_density = d
            hotspot = (
                min(MAP_WIDTH_PX, (key[0] + 0.5) * cell_px),
                min(MAP_HEIGHT_PX, (key[1] + 0.5) * cell_px),
            )

    pressure_points = []
    for (cell_x, cell_y), cell in grid.items():
        density = cell["count"] / (cell_m * cell_m)
        if density < max(0.5, settings["density_threshold"] * 0.5) or cell["motion_count"] < min(3, cell["count"]):
            continue
        mean_speed = cell["speed_total"] / cell["motion_count"]
        coherence = math.hypot(cell["vx"], cell["vy"]) / cell["speed_total"] if cell["speed_total"] > 0 else 0.0
        slow_flow = mean_speed <= 0.6
        opposing_flow = mean_speed >= 0.4 and coherence <= 0.35
        if not slow_flow and not opposing_flow:
            continue
        direction = math.degrees(math.atan2(cell["vx"], -cell["vy"])) % 360 if math.hypot(cell["vx"], cell["vy"]) > 0.1 else None
        point = {
            "x": round(min(MAP_WIDTH_PX, (cell_x + 0.5) * cell_px)),
            "y": round(min(MAP_HEIGHT_PX, (cell_y + 0.5) * cell_px)),
            "density_sqm": round(density, 2),
            "mean_speed_mps": round(mean_speed, 2),
            "direction_deg": round(direction, 1) if direction is not None else None,
            "level": "HIGH" if density >= settings["density_threshold"] else "MODERATE",
            "reason": "flux lent" if slow_flow else "direcții de deplasare opuse sau convergente"
        }
        pressure_points.append(point)

    thresh = settings["density_threshold"]
    queues, alerts = [], []
    for z in merged.values():
        wait = round(z["count"] / settings["service_rate_per_min"], 1)
        status = "LOW" if wait < 3 else "MODERATE" if wait < 8 else "HIGH"
        queues.append({**z, "est_wait_min": wait, "status": status})
        if status == "HIGH":
            alerts.append({"type": "QUEUE_BOTTLENECK", "severity": "MEDIUM", "x": z["map_center"][0], "y": z["map_center"][1],
                           "message": f"Coadă critică la {z['zone_id']}: {z['count']} pers (~{wait} min).",
                           "action": f"Deschide casă suplimentară la {z['zone_id']} și trimite notificare push către zonele libere."})
    for point in pressure_points:
        if point["density_sqm"] >= thresh:
            alerts.append({
                "type": "CROWD_PRESSURE",
                "severity": "HIGH",
                "x": point["x"],
                "y": point["y"],
                "message": f"Punct de presiune estimat: {point['density_sqm']:.1f} pers/m², flux {point['reason']}.",
                "action": "Verifică zona și redirecționează fluxul pe culoarul alternativ; estimare vizuală, nu măsurare fizică a presiunii."
            })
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
            "tracked_people_count": moving_count,
            "mean_speed_mps": round(total_speed / moving_count, 2) if moving_count else None,
            "max_density_sqm": round(max_density, 2),
            "hotspot": {"x": round(hotspot[0]), "y": round(hotspot[1]), "density_sqm": round(max_density, 2)},
            "points_2d": all_points, "trajectories": all_trajectories,
            "pressure_points": pressure_points, "queues": queues, "alerts": alerts}
