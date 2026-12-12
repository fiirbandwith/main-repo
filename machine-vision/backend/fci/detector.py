"""Detecția persoanelor pe server cu YOLO (Ultralytics), opțional pe decupaje suprapuse (SAHI).

Cadrul poate avea orice rezoluție (browserul îl trimite la rezoluția aleasă în calibrare).
Casetele întoarse sunt în spațiul canvas 960x640, ca restul aplicației.
"""
import os
import re
import threading
from pathlib import Path

import numpy as np

from .geometry import CANVAS_H, CANVAS_W

MODELS_DIR = Path(os.getenv("FCI_MODELS_DIR", Path(__file__).resolve().parent.parent / "models"))
OFFICIAL_WEIGHTS = {
    "yolo11n.pt": "YOLO11 nano · cel mai rapid",
    "yolo11s.pt": "YOLO11 small · echilibrat",
    "yolo11m.pt": "YOLO11 medium · mult mai bun pe persoane mici",
    "yolo11l.pt": "YOLO11 large · precis, lent pe CPU",
    "yolo11x.pt": "YOLO11 x-large · cel mai precis, foarte lent pe CPU",
}
WEIGHTS_RE = re.compile(r"^[\w.\-]{1,80}\.(pt|onnx|engine|torchscript)$")

# Presetările vechi ale câmpului `model` -> grila de decupaje (coloane, rânduri). 0 = fără decupaje.
MODE_GRID = {"auto": (2, 2), "single_pass": (0, 0), "sahi_3x3": (3, 3), "sahi_4x4": (4, 4)}


class DetectorUnavailable(RuntimeError):
    pass


def available_weights():
    """Modelele oficiale (descărcate automat la prima folosire) + fișierele din backend/models/."""
    out = [{"name": k, "label": v, "local": (MODELS_DIR / k).exists()} for k, v in OFFICIAL_WEIGHTS.items()]
    env = os.getenv("FCI_YOLO_WEIGHTS")
    names = {w["name"] for w in out}
    extra = sorted(p.name for p in MODELS_DIR.glob("*") if p.is_file() and WEIGHTS_RE.match(p.name)) if MODELS_DIR.is_dir() else []
    if env and WEIGHTS_RE.match(Path(env).name):
        extra.append(Path(env).name)
    for name in extra:
        if name not in names:
            names.add(name)
            out.append({"name": name, "label": f"{name} · model propriu", "local": True})
    return out


def weights_allowed(name):
    return any(w["name"] == name for w in available_weights())


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter, 1e-6)


def is_duplicate(a, b):
    """Aceeași persoană: suprapunere mare sau o casetă aproape inclusă în cealaltă."""
    if iou(a, b) >= 0.5:
        return True
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return False
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h >= 0.85 * smaller


def merge_passes(*passes):
    """Prima trecere (cadrul complet) are prioritate; trecerile pe decupaje adaugă doar persoane noi."""
    kept = []
    for dets in passes:
        for d in sorted(dets, key=lambda d: -d["score"]):
            if not any(is_duplicate(k["bbox"], d["bbox"]) for k in kept):
                kept.append(d)
    return kept


def grid_tiles(x0, y0, w, h, cols, rows, overlap):
    """Decupaje (x, y, tw, th) care acoperă regiunea, cu suprapunerea `overlap` între vecini."""
    tw = w if cols <= 1 else int(np.ceil(w / cols * (1 + overlap)))
    th = h if rows <= 1 else int(np.ceil(h / rows * (1 + overlap)))
    tw, th = min(tw, w), min(th, h)
    sx = (w - tw) / (cols - 1) if cols > 1 else 0
    sy = (h - th) / (rows - 1) if rows > 1 else 0
    return [(x0 + int(round(c * sx)), y0 + int(round(r * sy)), tw, th) for r in range(rows) for c in range(cols)]


def tiles(w, h, n, overlap=None):
    """Compatibilitate: grilă n x n pe tot cadrul."""
    return grid_tiles(0, 0, w, h, n, n, (0.24 if n == 2 else 0.16) if overlap is None else overlap)


def roi_region(polygon, w, h):
    """Dreptunghiul (x, y, rw, rh) în pixeli de imagine care cuprinde conturul mulțimii (coordonate canvas).

    Sus se lasă loc pentru corpul persoanelor ale căror picioare sunt pe marginea de sus a conturului.
    """
    sx, sy = w / CANVAS_W, h / CANVAS_H
    xs = [p[0] * sx for p in polygon]
    ys = [p[1] * sy for p in polygon]
    pad_x, pad_top, pad_bottom = 0.03 * w, max(0.1 * h, 48 * sy), 0.02 * h
    x1, x2 = max(0, int(min(xs) - pad_x)), min(w, int(np.ceil(max(xs) + pad_x)))
    y1, y2 = max(0, int(min(ys) - pad_top)), min(h, int(np.ceil(max(ys) + pad_bottom)))
    if x2 - x1 < 32 or y2 - y1 < 32:
        return 0, 0, w, h
    return x1, y1, x2 - x1, y2 - y1


def cfg_get(cfg, key, default):
    v = cfg.get(key) if isinstance(cfg, dict) else None
    return default if v is None else v


class YoloDetector:
    """Detector configurabil per cameră (vezi `Detector` din store.py pentru câmpuri)."""

    MODES = {k: v[0] for k, v in MODE_GRID.items()}

    def __init__(self, weights=None):
        self.weights = weights or os.getenv("FCI_YOLO_WEIGHTS", "yolo11n.pt")
        self._models = {}
        self._lock = threading.Lock()  # modelele se folosesc pe rând din threadpool

    def _load(self, weights=None):
        name = weights or self.weights
        if name not in self._models:
            try:
                from ultralytics import YOLO
            except ImportError as e:
                raise DetectorUnavailable("Ultralytics nu este instalat: pip install ultralytics") from e
            local = MODELS_DIR / Path(name).name
            env = os.getenv("FCI_YOLO_WEIGHTS")
            path = str(local) if local.exists() else env if env and Path(env).name == name else name
            try:
                self._models[name] = YOLO(path)
            except Exception as e:
                raise DetectorUnavailable(f"Modelul {name} nu se poate încărca: {e}") from e
        return self._models[name]

    def _predict(self, images, conf, opts=None):
        opts = opts or {}
        model = self._load(opts.get("weights"))
        kw = {"classes": [0], "conf": conf, "verbose": False}
        for k in ("imgsz", "iou", "max_det", "augment"):
            if opts.get(k) is not None:
                kw[k] = opts[k]
        out = []
        for r in model.predict(images, **kw):
            boxes = r.boxes
            out.append([{"bbox": [float(v) for v in xyxy], "score": float(s)}
                        for xyxy, s in zip(boxes.xyxy.cpu().numpy(), boxes.conf.cpu().numpy())])
        return out

    def plan(self, w, h, cfg, roi=None):
        """Ce treceri se fac: (regiunea trecerii complete sau None, lista de decupaje), în pixeli de imagine."""
        mode = cfg_get(cfg, "model", "auto")
        if mode == "custom":
            cols, rows = int(cfg_get(cfg, "tile_cols", 3)), int(cfg_get(cfg, "tile_rows", 3))
        else:
            cols, rows = MODE_GRID.get(mode, (2, 2))
        region = (0, 0, w, h)
        if cfg_get(cfg, "tile_region", "full") == "roi" and roi and len(roi) >= 3:
            region = roi_region(roi, w, h)
        full = region if (cfg_get(cfg, "full_pass", True) or cols * rows <= 1) else None
        overlap = float(cfg_get(cfg, "tile_overlap", 0.2))
        boxes = grid_tiles(*region, cols, rows, overlap) if cols * rows > 1 else []
        return full, boxes, region

    def _counter(self):
        if getattr(self, "_p2p", None) is None:
            from .p2pnet import P2PNetCounter
            self._p2p = P2PNetCounter()
        return self._p2p

    def detect(self, img, cfg=None, conf=None, roi=None):
        method = cfg_get(cfg, "method", "yolo") if isinstance(cfg, dict) else "yolo"
        if method == "yolo":
            return self.detect_yolo(img, cfg, conf, roi)
        import time
        from .p2pnet import P2PNetUnavailable, points_to_detections
        h, w = img.shape[:2]
        t0 = time.perf_counter()
        boxes, stats = self.detect_yolo(img, cfg, conf, roi) if method == "combined" else ([], {"input_size": [w, h]})
        t1 = time.perf_counter()
        region = roi_region(roi, w, h) if roi and len(roi) >= 3 else (0, 0, w, h)
        try:
            pts = self._counter().count(img, region, float(cfg_get(cfg, "p2p_threshold", 0.5)),
                                        float(cfg_get(cfg, "p2p_scale", 1.0)), int(cfg_get(cfg, "p2p_max_side", 2560)))
        except P2PNetUnavailable as e:
            raise DetectorUnavailable(str(e)) from e
        points = points_to_detections(pts, w, h)
        # Combinat: un punct aflat în partea de sus a unei casete YOLO este capul aceleiași persoane.
        heads = [(b[0] - 0.1 * (b[2] - b[0]), b[1] - 0.1 * (b[3] - b[1]), b[2] + 0.1 * (b[2] - b[0]), b[1] + 0.6 * (b[3] - b[1]))
                 for b in (d["bbox"] for d in boxes)]
        kept = [p for p in points if not any(x1 <= (p["bbox"][0] + p["bbox"][2]) / 2 <= x2 and y1 <= (p["bbox"][1] + p["bbox"][3]) / 2 <= y2
                                             for x1, y1, x2, y2 in heads)]
        rx, ry, rw, rh = region
        k = min(float(cfg_get(cfg, "p2p_scale", 1.0)), int(cfg_get(cfg, "p2p_max_side", 2560)) / max(rw, rh))
        stats.update({"method": method, "p2p_points": len(points), "p2p_dup": len(points) - len(kept),
                      "p2p_region": [round(rx * CANVAS_W / w, 1), round(ry * CANVAS_H / h, 1),
                                     round((rx + rw) * CANVAS_W / w, 1), round((ry + rh) * CANVAS_H / h, 1)],
                      "p2p_scale_eff": round(k, 2), "p2p_ms": round((time.perf_counter() - t1) * 1000),
                      "yolo_ms": round((t1 - t0) * 1000) if method == "combined" else None,
                      "yolo_boxes": len(boxes)})
        return boxes + kept, stats

    def detect_yolo(self, img, cfg=None, conf=None, roi=None):
        """img: BGR uint8 (H, W, 3), orice rezoluție.

        Întoarce (detecții, statistici). Detecțiile sunt {bbox: [x1,y1,x2,y2], score} în spațiul canvas 960x640.
        Apelul vechi detect(img, "auto", 0.25) funcționează în continuare (întoarce doar lista).
        """
        legacy = isinstance(cfg, str) or cfg is None
        if legacy:
            cfg = {"model": cfg or "auto", "conf": 0.25 if conf is None else conf}
        conf = float(cfg_get(cfg, "conf", 0.25))
        h, w = img.shape[:2]
        opts = {"weights": cfg_get(cfg, "weights", None), "imgsz": cfg_get(cfg, "imgsz", None),
                "iou": cfg_get(cfg, "iou", None), "max_det": cfg_get(cfg, "max_det", None),
                "augment": bool(cfg_get(cfg, "augment", False))}
        if legacy:
            opts = {}
        full_region, boxes, region = self.plan(w, h, cfg, roi)

        with self._lock:
            full = []
            if full_region:
                fx, fy, fw, fh = full_region
                crop = img if (fw, fh) == (w, h) else img[fy:fy + fh, fx:fx + fw]
                full = [{"bbox": [d["bbox"][0] + fx, d["bbox"][1] + fy, d["bbox"][2] + fx, d["bbox"][3] + fy], "score": d["score"]}
                        for d in self._predict([crop], conf, opts)[0]]
            per_tile = self._predict([img[y:y + th, x:x + tw] for x, y, tw, th in boxes], conf, opts) if boxes else []

        rx, ry, rw, rh = region
        tiled = []
        for (ox, oy, tw, th), dets in zip(boxes, per_tile):
            for d in dets:
                x1, y1, x2, y2 = d["bbox"]
                # Persoanele tăiate de marginea internă a unui decupaj vin din trecerea completă sau din decupajul vecin.
                if ((ox > rx and x1 <= 3) or (oy > ry and y1 <= 3) or
                        (ox + tw < rx + rw and x2 >= tw - 3) or (oy + th < ry + rh and y2 >= th - 3)):
                    continue
                tiled.append({"bbox": [x1 + ox, y1 + oy, x2 + ox, y2 + oy], "score": d["score"]})
        merged = merge_passes(full, tiled)

        # Spațiul canvas 960x640
        sx, sy = CANVAS_W / w, CANVAS_H / h
        out = [{"bbox": [d["bbox"][0] * sx, d["bbox"][1] * sy, d["bbox"][2] * sx, d["bbox"][3] * sy], "score": d["score"]}
               for d in merged]
        if legacy:
            return out
        min_h, max_h = float(cfg_get(cfg, "min_box_h", 0)), float(cfg_get(cfg, "max_box_h", CANVAS_H))
        kept = [d for d in out if min_h <= d["bbox"][3] - d["bbox"][1] <= max_h]
        heights = sorted(d["bbox"][3] - d["bbox"][1] for d in kept)

        def canvas_rect(x, y, rw_, rh_):
            return [round(x * sx, 1), round(y * sy, 1), round((x + rw_) * sx, 1), round((y + rh_) * sy, 1)]

        tile_long = max((max(tw, th) for _, _, tw, th in boxes), default=0)
        imgsz = opts.get("imgsz") or 640
        stats = {
            "input_size": [w, h],
            "weights": opts.get("weights") or self.weights,
            "imgsz": imgsz,
            "full_pass": len(full) if full_region else None,
            "full_region": canvas_rect(*full_region) if full_region else None,
            "tiles": [canvas_rect(*b) for b in boxes],
            "tile_px": [boxes[0][2], boxes[0][3]] if boxes else None,
            "tile_zoom": round(imgsz / tile_long, 2) if tile_long else None,
            "full_zoom": round(imgsz / max(full_region[2], full_region[3]), 2) if full_region else None,
            "tile_new": len(merged) - len(full),
            "merged": len(merged),
            "size_filtered": len(out) - len(kept),
            "box_h_median": round(heights[len(heights) // 2], 1) if heights else None,
            "box_h_min": round(heights[0], 1) if heights else None,
        }
        return kept, stats
