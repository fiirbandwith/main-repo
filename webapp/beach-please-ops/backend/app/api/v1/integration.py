from datetime import datetime, timezone
from typing import Any, Dict, List
from fastapi import APIRouter, Depends

from app.ai.crowd_advisor import crowd_advisor
from app.core.config import settings
from app.core.security import verify_module_key
from app.db.repository import repository
from app.models.schemas import ExternalEventIn
from app.ws.manager import ws_manager

router = APIRouter(prefix="/integration", tags=["Integrare Inter-Module (Proiect Final)"])


@router.get("/manifest")
async def get_module_manifest():
    """
    Endpoint de descoperire (Service Discovery) pentru combinarea acestui modul
    cu alte sub-proiecte în proiectul final.
    """
    return {
        "module": "beach-please-ops",
        "version": settings.APP_VERSION,
        "storageMode": repository.storage_mode,
        "capabilities": [
            "public-festival-cms",
            "realtime-crowd-heatmap",
            "opencv-yolo-cctv-analytics",
            "ai-security-advisor",
            "websocket-event-bus",
            "live-feedback-pulse",
        ],
        "endpoints": {
            "cms": "/api/v1/cms",
            "heatmap": "/api/v1/heatmap",
            "cctv": "/api/v1/cctv/cameras",
            "aiAlert": "/api/v1/ai/alert",
            "webhookIn": "/api/v1/integration/events",
            "snapshot": "/api/v1/integration/snapshot",
            "feedback": "/api/v1/feedback",
            "websocket": "/ws/ops",
        },
    }


@router.get("/snapshot")
async def get_full_system_snapshot():
    """Returnează întreaga stare curentă a modulului într-un singur apel JSON."""
    zones = repository.get_heatmap_zones()
    alert = repository.get_latest_alert() or await crowd_advisor.evaluate(zones)
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "storageMode": repository.storage_mode,
        "cms": repository.get_cms().model_dump(),
        "heatmap": [z.model_dump() for z in zones],
        "cameras": [c.model_dump() for c in repository.get_cameras()],
        "aiAlert": alert.model_dump(),
    }


@router.post("/events", dependencies=[Depends(verify_module_key)])
async def ingest_external_module_event(event: ExternalEventIn):
    """
    Primește evenimente de la alte proiecte din ecosistem (ex: scanări brățări NFC la porți,
    rapoarte de la aplicația participanților, alerte medicale) și actualizează automat
    heatmap-ul și clienții WebSocket.
    """
    record = {
        "sourceModule": event.sourceModule,
        "eventType": event.eventType,
        "payload": event.payload,
        "receivedAt": datetime.now(timezone.utc).isoformat(),
    }
    repository.record_external_event(record)

    # Dacă evenimentul extern conține actualizări de densitate (ex: {"densities": {"intrare-nord": 74}})
    densities = event.payload.get("densities")
    if isinstance(densities, dict):
        clean_updates = {k: int(v) for k, v in densities.items() if isinstance(v, (int, float))}
        if clean_updates:
            zones = repository.update_heatmap_densities(
                clean_updates, source=f"ext:{event.sourceModule}"
            )
            await ws_manager.broadcast("HEATMAP_UPDATED", [z.model_dump() for z in zones])
            alert = await crowd_advisor.evaluate(zones, trigger_source=f"ext:{event.sourceModule}")
            repository.set_latest_alert(alert)
            await ws_manager.broadcast("AI_ALERT_UPDATED", alert.model_dump())

    await ws_manager.broadcast("EXTERNAL_MODULE_EVENT", record)
    return {"status": "accepted", "event": record}


@router.get("/events", response_model=List[Dict[str, Any]])
async def list_external_events():
    """Listează ultimele evenimente primite de la modulele partenere."""
    return repository.get_recent_external_events()
