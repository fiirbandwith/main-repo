"""Detecția persoanelor pe server cu YOLO (Ultralytics), opțional pe decupaje suprapuse (SAHI)."""
import os
import threading

import numpy as np


class DetectorUnavailable(RuntimeError):
    pass


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / max((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter, 1e-6)


def is_duplicate(a, b):
    """Aceeași persoană: suprapunere mare sau o casetă aproape inclusă în cealaltă."""
    if iou(a, b) >= 0.45:
        return True
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return False
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h >= 0.8 * smaller


def merge_passes(*passes):
    """Prima trecere (cadrul complet) are prioritate; trecerile pe decupaje adaugă doar persoane noi."""
    kept = []
    for dets in passes:
        for d in sorted(dets, key=lambda d: -d["score"]):
            if not any(is_duplicate(k["bbox"], d["bbox"]) for k in kept):
                kept.append(d)
    return kept


def tiles(w, h, n):
    overlap = 0.24 if n == 2 else 0.16
    tw, th = int(np.ceil(w / n * (1 + overlap))), int(np.ceil(h / n * (1 + overlap)))
    sx, sy = (w - tw) // (n - 1), (h - th) // (n - 1)
    return [(c * sx, r * sy, tw, th) for r in range(n) for c in range(n)]


class YoloDetector:
    """Modele: auto (cadru + 2x2), single_pass (cadru), sahi_3x3, sahi_4x4 (cadru + decupaje)."""

    MODES = {"auto": 2, "single_pass": 0, "sahi_3x3": 3, "sahi_4x4": 4}

    def __init__(self, weights=None):
        self.weights = weights or os.getenv("FCI_YOLO_WEIGHTS", "yolo11n.pt")
        self._model = None
        self._lock = threading.Lock()  # un singur model, folosit pe rând din threadpool

    def _load(self):
        if self._model is None:
            try:
                from ultralytics import YOLO
            except ImportError as e:
                raise DetectorUnavailable("Ultralytics nu este instalat: pip install ultralytics") from e
            self._model = YOLO(self.weights)
        return self._model

    def _predict(self, images, conf):
        model = self._load()
        out = []
        for r in model.predict(images, classes=[0], conf=conf, verbose=False):
            boxes = r.boxes
            out.append([{"bbox": [float(v) for v in xyxy], "score": float(s)}
                        for xyxy, s in zip(boxes.xyxy.cpu().numpy(), boxes.conf.cpu().numpy())])
        return out

    def detect(self, img, mode="auto", conf=0.25):
        """img: BGR uint8 (H, W, 3). Întoarce o listă de {bbox: [x1,y1,x2,y2], score}."""
        n = self.MODES.get(mode, 2)
        with self._lock:
            full = self._predict([img], conf)[0]
            if not n:
                return full
            h, w = img.shape[:2]
            boxes = tiles(w, h, n)
            per_tile = self._predict([img[y:y + th, x:x + tw] for x, y, tw, th in boxes], conf)
        tiled = []
        for (ox, oy, tw, th), dets in zip(boxes, per_tile):
            for d in dets:
                x1, y1, x2, y2 = d["bbox"]
                # Persoanele tăiate de marginea internă a unui decupaj vin din cadrul complet.
                if (ox > 0 and x1 <= 3) or (oy > 0 and y1 <= 3) or (ox + tw < w and x2 >= tw - 3) or (oy + th < h and y2 >= th - 3):
                    continue
                tiled.append({"bbox": [x1 + ox, y1 + oy, x2 + ox, y2 + oy], "score": d["score"]})
        return merge_passes(full, tiled)
