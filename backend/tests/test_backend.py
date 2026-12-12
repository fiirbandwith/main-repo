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
    def detect(self, img, mode, conf):
        assert img.shape == (640, 960, 3)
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
        def _predict(self, images, conf):
            # aceeași persoană în fiecare imagine, la (100,100) în coordonatele imaginii primite
            return [[{"bbox": [100, 100, 120, 150], "score": 0.9}] for _ in images]

    dets = Stub().detect(np.zeros((640, 960, 3), np.uint8), "auto", 0.25)
    boxes = sorted(tuple(round(v) for v in d["bbox"]) for d in dets)
    assert (100, 100, 120, 150) in boxes          # din cadrul complet
    assert len(boxes) == len(set(boxes)) == 4     # decupajul 0 e dublura cadrului; celelalte 3 sunt mutate corect
    assert all(b[0] >= 100 and b[1] >= 100 for b in boxes)
    assert len(Stub().detect(np.zeros((640, 960, 3), np.uint8), "single_pass", 0.25)) == 1


if __name__ == "__main__":
    test_alignment_recovers_known_camera(); test_ingest_ws_and_persistence(); test_sahi_tiles_offsets_and_dedup(); print("OK")
