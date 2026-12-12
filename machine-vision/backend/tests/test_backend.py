"""Rulare: python -m pytest tests  (sau: python tests/test_backend.py)"""
import sys, tempfile
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fci.api import create_router
from fci.geometry import Projector
from fci.store import Store


class FakeDetector:
    weights = "fake"
    def detect(self, img, cfg, conf=None, roi=None):
        assert img.ndim == 3 and isinstance(cfg, dict) and "imgsz" in cfg
        return [{"bbox": [400, 300, 420, 350], "score": 0.9}, {"bbox": [500, 400, 520, 450], "score": 0.8}]


def make_client(tmp):
    app = FastAPI()
    router = create_router(Store(Path(tmp) / "state.json"), FakeDetector())
    app.include_router(router)
    return TestClient(app), router.store


def test_alignment_recovers_known_camera():
    with tempfile.TemporaryDirectory() as tmp:
        client, store = make_client(tmp)
        cam = dict(store.cameras["CAM-01"])
        truth = {**cam, "persp": {"mode": "manual", "tilt": 38, "height": 22, "range": 300},
                 "direction_deg": 265, "map_position": [420, 600], "fov_angle_deg": 90}
        proj = Projector(truth, store.settings.meters_per_map_pixel)
        img = [[200, 300], [760, 320], [480, 600], [120, 560], [850, 520]]
        cam["align_pairs"] = [{"img": u, "map": list(proj.to_map(*u)[:2])} for u in img]
        r = client.put("/api/cameras/CAM-01", json=cam).json()
        assert r["align_solved"] and r["camera"]["persp"]["mode"] == "manual"
        assert max(r["align_errors"]) < 1.0, r["align_errors"]
        assert abs(r["camera"]["direction_deg"] - 265) < 3
        # ștergerea reperelor revine la omografie și restaurează acoperirea
        cam2 = {**r["camera"], "align_pairs": []}
        r2 = client.put("/api/cameras/CAM-01", json=cam2).json()
        assert r2["camera"]["persp"]["mode"] == "off"
        assert r2["camera"]["fov_polygon_map"] == store.cameras["CAM-01"]["fov_polygon_map"] == cam["fov_polygon_map"]


def test_ingest_ws_and_persistence():
    with tempfile.TemporaryDirectory() as tmp:
        client, store = make_client(tmp)
        with client.websocket_connect("/ws/telemetry?tracks=true") as ws:
            first = ws.receive_json()
            assert first["total_people_in_bounds"] == 0 and "camera_results" in first
            # 40 de persoane la Bar Nord: peste 8 minute de așteptare (4,5 pers/min) => HIGH
            dets = [{"bbox": [200 + (i % 4) * 50, 160 + (i // 4) * 35, 215 + (i % 4) * 50, 190 + (i // 4) * 35], "score": 1} for i in range(40)]
            r = client.post("/api/cameras/CAM-02/detections", json={"detections": dets, "media_time": 1.0}).json()
            assert r["accepted"]
            t = ws.receive_json()
            q = {x["zone_id"]: x for x in t["queues"]}["Bar Nord"]
            assert q["count"] > 30 and q["status"] == "HIGH", q
            assert any(a["type"] == "QUEUE_BOTTLENECK" for a in t["alerts"])
            assert t["camera_results"]["CAM-02"]["valid_count"] == q["count"]
            # cadru JPEG -> detector (simulat) -> telemetrie
            ok, jpg = cv2.imencode(".jpg", np.zeros((360, 640, 3), np.uint8))
            r = client.post("/api/cameras/CAM-01/frame?media_time=0.65&source_rev=1", content=jpg.tobytes(),
                            headers={"content-type": "image/jpeg"}).json()
            assert r["accepted"] and r["detections"] == 2
            t = ws.receive_json()
            assert t["camera_results"]["CAM-01"]["analyzed_media_time"] == 0.65
            # o sursă veche (rev mai mic) este ignorată
            r = client.post("/api/cameras/CAM-01/frame?source_rev=0", content=jpg.tobytes()).json()
            assert r["accepted"] is False
        assert client.post("/api/cameras/CAM-01/frame", content=b"nu e imagine").status_code == 400
        # schimbarea ROI recalculează fără cadru nou; configurația se salvează
        cam = dict(store.cameras["CAM-02"]); cam["video_include_polygon"] = [[0, 0], [10, 0], [10, 10]]
        client.put("/api/cameras/CAM-02", json=cam)
        assert client.get("/api/telemetry?tracks=true").json()["camera_results"]["CAM-02"]["valid_count"] == 0
        assert Store(Path(tmp) / "state.json").cameras["CAM-02"]["video_include_polygon"] == [[0, 0], [10, 0], [10, 10]]
        assert client.put("/api/cameras/CAM-02", json={**cam, "id": "rău id!"}).status_code in (400, 422)


def test_sahi_tiles_offsets_and_dedup():
    from fci.detector import YoloDetector

    class Stub(YoloDetector):
        def _predict(self, images, conf, opts=None):
            # aceeași persoană în fiecare imagine, la (100,100) în coordonatele imaginii primite
            return [[{"bbox": [100, 100, 120, 150], "score": 0.9}] for _ in images]

    dets = Stub().detect(np.zeros((640, 960, 3), np.uint8), "auto", 0.25)
    boxes = sorted(tuple(round(v) for v in d["bbox"]) for d in dets)
    assert (100, 100, 120, 150) in boxes          # din cadrul complet
    assert len(boxes) == len(set(boxes)) == 4     # decupajul 0 e dublura cadrului; celelalte 3 sunt mutate corect
    assert all(b[0] >= 100 and b[1] >= 100 for b in boxes)
    assert len(Stub().detect(np.zeros((640, 960, 3), np.uint8), "single_pass", 0.25)) == 1



def test_detector_config_resolution_roi_and_size_filter():
    from fci.detector import YoloDetector, roi_region

    calls = []

    class Stub(YoloDetector):
        def _predict(self, images, conf, opts=None):
            calls.append(([im.shape[:2] for im in images], dict(opts or {})))
            # o persoană mică (20x40 px) în fiecare imagine primită
            return [[{"bbox": [60, 60, 80, 100], "score": 0.8}] for _ in images]

    img = np.zeros((1080, 1920, 3), np.uint8)   # cadru Full HD, nu 960x640
    cfg = {"model": "custom", "tile_cols": 4, "tile_rows": 2, "tile_overlap": 0.2, "conf": 0.2, "imgsz": 1280,
           "iou": 0.7, "max_det": 2000, "weights": "yolo11s.pt", "full_pass": True, "min_box_h": 0, "max_box_h": 640}
    dets, st = Stub().detect(img, cfg)
    assert len(st["tiles"]) == 8 and st["input_size"] == [1920, 1080]
    assert calls[0][1]["imgsz"] == 1280 and calls[0][1]["iou"] == 0.7 and calls[0][1]["weights"] == "yolo11s.pt"
    assert all(0 <= v <= 960 for d in dets for v in d["bbox"][::2]) and all(0 <= v <= 640 for d in dets for v in d["bbox"][1::2])
    # caseta de 40 px înălțime în imaginea 1080p are ~23.7 px în canvas; filtrul de mărime o elimină
    dets2, st2 = Stub().detect(img, {**cfg, "min_box_h": 30})
    assert dets2 == [] and st2["size_filtered"] == len(dets)

    # ROI: decupajele acoperă doar zona mulțimii (+ marginile), nu tot cadrul
    calls.clear()
    roi = [[300, 200], [700, 200], [700, 400], [300, 400]]
    x, y, w, h = roi_region(roi, 1920, 1080)
    assert x > 0 and y > 0 and x + w < 1920 and y + h < 1080
    _, st3 = Stub().detect(img, {**cfg, "tile_region": "roi", "full_pass": False}, roi=roi)
    assert st3["full_pass"] is None and len(calls) == 1 and len(calls[0][0]) == 8
    assert all(t[0] >= 300 * 0.9 and t[2] <= 700 * 1.1 for t in st3["tiles"])
    assert st3["tile_zoom"] > st["tile_zoom"]       # aceeași grilă pe o zonă mai mică => persoanele apar mai mari

    # Fără decupaje => o singură trecere
    _, st4 = Stub().detect(img, {**cfg, "model": "single_pass"})
    assert st4["tiles"] == [] and st4["full_pass"] == 1


def test_camera_rejects_unknown_weights():
    with tempfile.TemporaryDirectory() as tmp:
        client, store = make_client(tmp)
        cam = dict(store.cameras["CAM-01"])
        cam["detector"] = {**cam["detector"], "weights": "yolo11m.pt", "imgsz": 1280, "model": "custom", "tile_cols": 5}
        assert client.put("/api/cameras/CAM-01", json=cam).status_code == 200
        assert store.cameras["CAM-01"]["detector"]["tile_cols"] == 5
        cam["detector"] = {**cam["detector"], "weights": "nu_exista.pt"}
        assert client.put("/api/cameras/CAM-01", json=cam).status_code == 400
        cam["detector"] = {**cam["detector"], "weights": "../../etc/passwd.pt"}
        assert client.put("/api/cameras/CAM-01", json=cam).status_code == 422
        assert any(w["name"] == "yolo11x.pt" for w in client.get("/api/detector/weights").json())



def test_p2pnet_helpers_and_combined_mode():
    from fci.detector import YoloDetector
    from fci.p2pnet import anchor_points, tile_cores

    # ancorele: 4 pe fiecare celulă de 8 px, în ordinea (rând, coloană, ancoră)
    a = anchor_points(16, 24)
    assert a.shape == (2 * 3 * 4, 2) and tuple(a[0]) == (2.0, 2.0) and tuple(a[3]) == (6.0, 6.0) and tuple(a[4]) == (10.0, 2.0)
    # miezurile decupajelor acoperă fiecare pixel exact o dată
    for length in (500, 1024, 1500, 3333):
        cores = tile_cores(length, 1024, 96)
        assert cores[0][2] == 0 and cores[-1][3] == length
        assert all(c[3] == n[2] for c, n in zip(cores, cores[1:])) and all(c[1] - c[0] <= 1024 for c in cores)

    class Counter:
        def count(self, img, region, thr, scale, max_side):
            self.region = region
            # un cap în caseta YOLO (dublură) și unul în mulțime
            # numpy, ca în modelul real: telemetria trebuie să rămână serializabilă
            return [(np.float32(220), np.float32(210), np.float32(0.9)), (np.float32(1000), np.float32(600), np.float32(0.8))]

    class Stub(YoloDetector):
        def _predict(self, images, conf, opts=None):
            return [[{"bbox": [200, 200, 240, 300], "score": 0.9}] if im.shape[1] == 1920 else [] for im in images]

    d = Stub(); d._p2p = Counter()
    img = np.zeros((1280, 1920, 3), np.uint8)
    cfg = {"method": "combined", "model": "single_pass", "conf": 0.25, "imgsz": 640, "min_box_h": 0, "max_box_h": 640}
    dets, st = d.detect(img, cfg, roi=[[100, 100], [900, 100], [900, 600], [100, 600]])
    kinds = sorted(x.get("kind", "box") for x in dets)
    assert kinds == ["box", "point"] and st["p2p_points"] == 2 and st["p2p_dup"] == 1
    assert d._p2p.region[0] > 0                    # P2PNet rulează doar în zona mulțimii
    import json
    json.dumps(dets)
    dets, st = d.detect(img, {**cfg, "method": "p2pnet"})
    assert len(dets) == 2 and st["yolo_boxes"] == 0
    # punctele trec prin pipeline ca persoane, fără alertă de cădere
    with tempfile.TemporaryDirectory() as tmp:
        client, store = make_client(tmp)
        r = client.post("/api/cameras/CAM-02/detections", json={"detections": [{"bbox": [300, 300, 306, 306], "score": 0.9}]})
        assert r.status_code == 200
        store.ingest("CAM-02", [{"bbox": [300, 300, 306, 306], "score": 0.9, "kind": "point"}], None, 1)
        tr = store.camera_results()["CAM-02"]["tracks"][0]
        assert tr["kind"] == "point" and tr["foot_point"] == [303, 303] and not tr["is_pose_fallen"]


if __name__ == "__main__":
    test_alignment_recovers_known_camera(); test_ingest_ws_and_persistence(); test_sahi_tiles_offsets_and_dedup()
    test_detector_config_resolution_roi_and_size_filter(); test_camera_rejects_unknown_weights()
    test_p2pnet_helpers_and_combined_mode(); print("OK")
