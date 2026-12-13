import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.ai.crowd_advisor import crowd_advisor
from app.ai.vision_detector import vision_detector
from app.api.v1.feedback import build_feedback_summary
from app.api.v1.router import api_router
from app.core.config import settings
from app.db.repository import repository
from app.ws.manager import public_ws_manager, ws_manager

PUBLIC_ZONE_HEATMAP_IDS = {
    "ZONA 01": "main-stage",
    "ZONA 02": "beach-zone",
    "ZONA 03": "food-chill",
    "ZONA 04": "vip-deck",
}


async def background_cv_telemetry_loop() -> None:
    """
    Worker asincron care rulează periodic analiza OpenCV + YOLO pe camerele CCTV
    și transmite telemetria live prin WebSockets către clienții conectați.
    """
    while True:
        try:
            await asyncio.sleep(settings.CV_TICK_SECONDS)
            if not ws_manager.active_connections:
                continue

            cameras = repository.get_cameras()
            zones_map = {z.id: z.density for z in repository.get_heatmap_zones()}

            for cam in cameras:
                current_d = zones_map.get(cam.zoneId, 50)
                det_result, _ = vision_detector.analyze_camera(cam, current_zone_density=current_d)
                await ws_manager.broadcast("CCTV_DETECTION", det_result.model_dump())
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[CV Worker] Eroare ciclu telemetrie: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Evaluare AI inițială la pornire
    zones = repository.get_heatmap_zones()
    initial_alert = await crowd_advisor.evaluate(zones, trigger_source="startup-check")
    repository.set_latest_alert(initial_alert)

    worker_task = None
    if settings.ENABLE_BACKGROUND_CV_WORKER:
        worker_task = asyncio.create_task(background_cv_telemetry_loop())

    yield

    if worker_task:
        worker_task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="Backend modular FastAPI + OpenCV/YOLO + WebSockets + Supabase pentru BEACH, PLEASE!",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/api/festival", tags=["Site Public"])
    async def get_public_festival():
        cms = repository.get_cms()
        heatmap_zones = {zone.id: zone for zone in repository.get_heatmap_zones()}
        public_zones = []

        for zone in cms.zones:
            heatmap_id = PUBLIC_ZONE_HEATMAP_IDS.get(zone.code)
            heatmap_zone = heatmap_zones.get(heatmap_id) if heatmap_id else None
            if heatmap_zone is None:
                raise HTTPException(
                    status_code=500,
                    detail=f"Nu există coordonate de hartă configurate pentru {zone.code}.",
                )

            public_zone = zone.model_dump()
            public_zone["coords"] = [heatmap_zone.lng, heatmap_zone.lat]
            public_zones.append(public_zone)

        return {
            "highlights": [item.model_dump() for item in cms.highlights],
            "schedule": [item.model_dump() for item in cms.schedule],
            "zones": public_zones,
            "guide": {
                "answers": cms.guideAnswers,
                "defaultAnswer": cms.defaultGuideAnswer,
            },
        }

    @app.get("/health", tags=["Sistem"])
    async def health_check():
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "storageMode": repository.storage_mode,
            "visionBackend": vision_detector.backend_name,
            "activeWsClients": len(ws_manager.active_connections),
        }

    @app.websocket("/ws/ops")
    async def websocket_ops_endpoint(websocket: WebSocket):
        await ws_manager.connect(websocket)
        try:
            zones = repository.get_heatmap_zones()
            alert = repository.get_latest_alert() or await crowd_advisor.evaluate(zones)
            await ws_manager.send_personal(
                websocket,
                "INITIAL_STATE",
                {
                    "cms": repository.get_cms().model_dump(),
                    "heatmap": [z.model_dump() for z in zones],
                    "cameras": [c.model_dump() for c in repository.get_cameras()],
                    "aiAlert": alert.model_dump(),
                    "feedbackSummary": build_feedback_summary(repository.get_feedback_reports()),
                },
            )

            while True:
                raw = await websocket.receive_text()
                if raw.strip().upper() == "PING":
                    await ws_manager.send_personal(websocket, "PONG", {"ok": True})
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception:
            ws_manager.disconnect(websocket)

    @app.websocket("/ws/public")
    async def websocket_public_endpoint(websocket: WebSocket):
        await public_ws_manager.connect(websocket)
        try:
            # Programul curent la fiecare (re)conectare, ca să nu rămână ore vechi.
            await public_ws_manager.send_personal(
                websocket,
                "SCHEDULE_UPDATED",
                {"schedule": [item.model_dump() for item in repository.get_cms().schedule]},
            )
            while True:
                raw = await websocket.receive_text()
                if raw.strip().upper() == "PING":
                    await public_ws_manager.send_personal(websocket, "PONG", {"ok": True})
        except WebSocketDisconnect:
            public_ws_manager.disconnect(websocket)
        except Exception:
            public_ws_manager.disconnect(websocket)

    return app


app = create_app()
