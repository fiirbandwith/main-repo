"""Geometrie: omografie, model fizic al camerei și calibrare prin repere imagine <-> hartă.

Coordonatele de imagine sunt în spațiul cadrului 960x640; coordonatele de hartă sunt în
spațiul canonic 1400x920 al hărții festivalului.
"""
import math

import numpy as np
from scipy.optimize import minimize

CANVAS_W, CANVAS_H = 960, 640
FRAME_CORNERS = [[0, 0], [CANVAS_W, 0], [CANVAS_W, CANVAS_H], [0, CANVAS_H]]


def compute_homography(src, dst):
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    try:
        h = np.linalg.solve(np.array(a, float), np.array(b, float))
    except np.linalg.LinAlgError:
        return np.eye(3)
    return np.append(h, 1.0).reshape(3, 3)


def apply_homography(h, x, y):
    w = h[2, 0] * x + h[2, 1] * y + h[2, 2]
    if abs(w) < 1e-8:
        return x, y
    return (h[0, 0] * x + h[0, 1] * y + h[0, 2]) / w, (h[1, 0] * x + h[1, 1] * y + h[1, 2]) / w


def point_in_polygon(pt, polygon):
    if not polygon or len(polygon) < 3:
        return True
    px, py = pt
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi + 1e-9) + xi:
            inside = not inside
        j = i
    return inside


def focal_y(source_size, fov_deg):
    """Focala verticală în pixeli de canvas (canvasul 960x640 poate deforma sursa)."""
    sw, sh = source_size
    fx = CANVAS_W / 2 / math.tan(math.radians(fov_deg) / 2)
    return fx * (CANVAS_H * sw) / (CANVAS_W * sh)


def ground_point(q, source_size, mpp, u, v):
    """Punctul de pe sol pentru parametrii q = {x, y, az, tilt, h, fov}; None deasupra orizontului."""
    t, a = math.radians(q["tilt"]), math.radians(q["az"])
    fx = CANVAS_W / 2 / math.tan(math.radians(q["fov"]) / 2)
    x = (u - CANVAS_W / 2) / fx
    y = (v - CANVAS_H / 2) / focal_y(source_size, q["fov"])
    den = math.sin(t) + y * math.cos(t)
    if den <= 1e-4:
        return None
    s = q["h"] / den
    fw, rt = s * (math.cos(t) - y * math.sin(t)), s * x
    return (q["x"] + (math.cos(a) * fw - math.sin(a) * rt) / mpp,
            q["y"] + (math.sin(a) * fw + math.cos(a) * rt) / mpp)


class Projector:
    """Imagine -> hartă pentru o cameră: omografie fără repere, model fizic după calibrare."""

    def __init__(self, cam, mpp):
        self.cam, self.mpp = cam, mpp
        target = cam.get("projection_target")
        src = cam.get("demo_calib_pts") if cam.get("source_mode") == "demo" else FRAME_CORNERS
        self.h = compute_homography(src, target) if target and src else None

    @property
    def ready(self):
        if not self.cam.get("map_position"):
            return False
        return self.cam["persp"]["mode"] != "off" or self.h is not None

    def to_map(self, u, v):
        """Întoarce (x, y, prea_departe)."""
        cam, p = self.cam, self.cam["persp"]
        if p["mode"] == "off":
            x, y = apply_homography(self.h, u, v)
            return x, y, False
        t, a = math.radians(p["tilt"]), math.radians(cam["direction_deg"])
        fx = CANVAS_W / 2 / math.tan(math.radians(cam["fov_angle_deg"]) / 2)
        x = (u - CANVAS_W / 2) / fx
        y = (v - CANVAS_H / 2) / focal_y(cam["source_size"], cam["fov_angle_deg"])
        den = math.sin(t) + y * math.cos(t)
        fwd = math.cos(t) - y * math.sin(t)
        hd = math.hypot(fwd, x)
        dist = p["height"] / den * hd if den > 1e-3 else math.inf
        far = dist > p["range"]
        dist = min(dist, p["range"])
        k = dist / hd if hd > 1e-9 else 0
        fw, rt = fwd * k, x * k
        mx, my = cam["map_position"]
        return (mx + (math.cos(a) * fw - math.sin(a) * rt) / self.mpp,
                my + (math.sin(a) * fw + math.cos(a) * rt) / self.mpp, far)

    def footprint(self):
        """Conturul solului văzut de cameră, pe hartă."""
        w, h, poly = CANVAS_W, CANVAS_H, []
        for (u0, v0, u1, v1, n) in [(0, h, w, h, 10), (w, h, w, 0, 8), (w, 0, 0, 0, 12), (0, 0, 0, h, 8)]:
            for i in range(n):
                x, y, _ = self.to_map(u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * i / n)
                poly.append([round(x), round(y)])
        return poly


def cam_params(cam):
    x, y = cam["map_position"]
    p = cam["persp"]
    return {"x": x, "y": y, "az": cam["direction_deg"], "tilt": p["tilt"], "h": p["height"], "fov": cam["fov_angle_deg"]}


def align_errors(cam, q, mpp):
    errs = []
    for pr in cam["align_pairs"]:
        g = ground_point(q, cam["source_size"], mpp, *pr["img"])
        errs.append(math.hypot(g[0] - pr["map"][0], g[1] - pr["map"][1]) * mpp if g else math.inf)
    return errs


def solve_alignment(cam, mpp, estimate_extra=True):
    """Găsește azimutul, înclinarea, înălțimea (și opțional poziția + FOV) din reperele cam['align_pairs'].

    Modifică `cam` pe loc. Necesită cel puțin 2 repere și o poziție inițială a camerei.
    """
    pairs = cam["align_pairs"]
    if len(pairs) < 2 or not cam.get("map_position"):
        return False
    extra = estimate_extra and len(pairs) >= 3
    base = cam_params(cam)

    def mk(v):
        if extra:
            return {"az": v[0], "tilt": v[1], "h": v[2], "x": v[3], "y": v[4], "fov": v[5]}
        return {**base, "az": v[0], "tilt": v[1], "h": v[2]}

    def cost(v):
        q = mk(v)
        if not (3 <= q["tilt"] <= 90 and 1 <= q["h"] <= 500 and 20 <= q["fov"] <= 140):
            return 1e12
        s = sum(e * e if math.isfinite(e) else 1e6 for e in align_errors(cam, q, mpp))
        # prior slab: când reperele nu decid, rămâne aproape de valorile curente
        s += 0.002 * (q["tilt"] - base["tilt"]) ** 2 + 0.0005 * (q["h"] - base["h"]) ** 2
        if extra:
            s += 0.004 * ((q["x"] - base["x"]) ** 2 + (q["y"] - base["y"]) ** 2) * mpp * mpp + 0.05 * (q["fov"] - base["fov"]) ** 2
        return s

    best = None
    for d_az in (0, -40, 40, 90, -90, 180):
        for tilt in (20, 40, 60, 80):
            az = base["az"] + d_az
            x0 = [az, tilt, max(base["h"], 3)]
            step = [15, 10, max(base["h"] * 0.3, 2)]
            if extra:
                r = math.radians(az)
                x0 += [base["x"] - math.cos(r) * 60, base["y"] - math.sin(r) * 60, base["fov"]]
                step += [40, 40, 10]
            simplex = [x0] + [[x0[j] + (step[j] if j == i else 0) for j in range(len(x0))] for i in range(len(x0))]
            res = minimize(cost, x0, method="Nelder-Mead",
                           options={"initial_simplex": simplex, "maxiter": 500 if extra else 260, "xatol": 1e-3, "fatol": 1e-6})
            if best is None or res.fun < best.fun:
                best = res

    q = mk(best.x)
    cam["direction_deg"] = round(q["az"] % 360, 1)
    cam["persp"]["tilt"] = round(q["tilt"], 1)
    cam["persp"]["height"] = round(q["h"], 1)
    if extra:
        cam["map_position"] = [round(q["x"]), round(q["y"])]
        cam["fov_angle_deg"] = round(q["fov"])
    if cam["persp"]["mode"] == "off":
        cam["fov_before_align"] = cam.get("fov_polygon_map")
    cam["persp"]["mode"] = "manual"
    # Dincolo de cel mai îndepărtat reper proiecția e extrapolare.
    if len(pairs) >= 3:
        mx, my = cam["map_position"]
        far = max(math.hypot(pr["map"][0] - mx, pr["map"][1] - my) * mpp for pr in pairs)
        cam["persp"]["range"] = max(30, min(3000, round(far * 1.12)))
    cam["fov_polygon_map"] = Projector(cam, mpp).footprint()
    cam["clip_to_fov"] = True
    return True


def reset_alignment(cam):
    cam["align_pairs"] = []
    if cam["persp"]["mode"] != "off":
        cam["persp"]["mode"] = "off"
        if cam.get("fov_before_align"):
            cam["fov_polygon_map"] = cam["fov_before_align"]
        cam["fov_before_align"] = None
