"""API REST + WebSocket. `create_router()` se poate include în orice aplicație FastAPI."""
import asyncio
import time
from typing import Optional

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .detector import DetectorUnavailable, YoloDetector
from .geometry import CANVAS_H, CANVAS_W
from .store import Camera, Settings, Store

MAX_FRAME_BYTES = 15 * 1024 * 1024


class Detection(BaseModel):
    bbox: list[float] = Field(min_length=4, max_length=4)
    score: float = Field(1.0, ge=0, le=1)
    fallen: bool = False


class DetectionBatch(BaseModel):
    detections: list[Detection] = Field(max_length=10000)
    media_time: Optional[float] = None
    source_rev: int = 0


def create_router(store: Store = None, detector=None, prefix=""):
    store = store or Store()
    detector = detector or YoloDetector()
    clients: dict[WebSocket, bool] = {}  # socket -> vrea și detecțiile per cameră
    r = APIRouter(prefix=prefix)
    r.store = store

    def payload(tracks):
        t = dict(store.telemetry)
        if tracks:
            t["camera_results"] = store.camera_results()
        return t

    async def broadcast():
        for ws, tracks in list(clients.items()):
            try:
                await ws.send_json(payload(tracks))
            except Exception:
                clients.pop(ws, None)

    def get_cam(cam_id):
        if cam_id not in store.cameras:
            raise HTTPException(404, f"Camera {cam_id} nu există")
        return store.cameras[cam_id]

    @r.get("/api/health")
    async def health():
        import importlib.util
        return {"ok": True, "detector": "yolo", "weights": getattr(detector, "weights", None),
                "detector_installed": importlib.util.find_spec("ultralytics") is not None or not isinstance(detector, YoloDetector)}

    @r.get("/api/settings")
    async def get_settings():
        return store.settings.model_dump()

    @r.put("/api/settings")
    async def put_settings(s: Settings):
        store.update_settings(s)
        await broadcast()
        return store.settings.model_dump()

    @r.get("/api/cameras")
    async def list_cameras():
        return list(store.cameras.values())

    @r.get("/api/cameras/{cam_id}")
    async def get_camera(cam_id: str):
        return get_cam(cam_id)

    @r.put("/api/cameras/{cam_id}")
    async def put_camera(cam_id: str, cam: Camera):
        """Creează sau actualizează o cameră. Reperele noi (align_pairs) declanșează calibrarea."""
        if cam.id != cam_id:
            raise HTTPException(400, "id-ul din URL diferă de cel din corp")
        new, solved = store.upsert_camera(cam)
        await broadcast()
        return {"camera": new, "align_solved": solved, "align_errors": store.align_errors(new)}

    @r.delete("/api/cameras/{cam_id}")
    async def delete_camera(cam_id: str):
        get_cam(cam_id)
        store.delete_camera(cam_id)
        await broadcast()
        return {"ok": True}

    @r.post("/api/cameras/{cam_id}/frame")
    async def post_frame(cam_id: str, request: Request, media_time: Optional[float] = None, source_rev: int = 0):
        """Corp: imagine JPEG/PNG. Serverul detectează persoanele, apoi aplică filtrele camerei."""
        cam = get_cam(cam_id)
        body = await request.body()
        if not body or len(body) > MAX_FRAME_BYTES:
            raise HTTPException(413 if body else 400, "Cadru lipsă sau prea mare")
        img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise HTTPException(400, "Cadrul nu este o imagine validă")
        if img.shape[1] != CANVAS_W or img.shape[0] != CANVAS_H:
            img = cv2.resize(img, (CANVAS_W, CANVAS_H))
        t0 = time.perf_counter()
        try:
            dets = await run_in_threadpool(detector.detect, img, cam["detector"]["model"], cam["detector"]["conf"])
        except DetectorUnavailable as e:
            store.run(cam_id)["error"] = str(e)
            await broadcast()
            raise HTTPException(503, str(e))
        ms = round((time.perf_counter() - t0) * 1000, 1)
        if cam_id not in store.cameras:
            raise HTTPException(404, "Camera a fost ștearsă")
        accepted = store.ingest(cam_id, dets, media_time, source_rev, cam["detector"]["model"], ms)
        if accepted:
            await broadcast()
        return {"accepted": accepted, "detections": len(dets), "inference_ms": ms}

    @r.post("/api/cameras/{cam_id}/detections")
    async def post_detections(cam_id: str, batch: DetectionBatch):
        """Detecții calculate în altă parte (simularea demo sau un detector extern)."""
        get_cam(cam_id)
        dets = [d.model_dump() for d in batch.detections]
        accepted = store.ingest(cam_id, dets, batch.media_time, batch.source_rev, "extern")
        if accepted:
            await broadcast()
        return {"accepted": accepted, "detections": len(dets)}

    @r.get("/api/telemetry")
    async def telemetry(tracks: bool = False):
        return payload(tracks)

    @r.websocket("/ws/telemetry")
    async def ws_telemetry(ws: WebSocket, tracks: bool = Query(False)):
        await ws.accept()
        clients[ws] = tracks
        try:
            await ws.send_json(payload(tracks))
            while True:
                await ws.receive_text()  # ține conexiunea; clientul nu trimite comenzi
        except WebSocketDisconnect:
            pass
        finally:
            clients.pop(ws, None)

    return r
