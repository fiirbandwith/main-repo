from typing import List
from fastapi import APIRouter
from app.ai.crowd_advisor import crowd_advisor
from app.db.repository import repository
from app.models.schemas import (
    HeatmapPresetRequest,
    HeatmapUpdatePayload,
    HeatmapZone,
)
from app.ws.manager import ws_manager

router = APIRouter(prefix="/heatmap", tags=["Hartă & Heatmap"])

PRESETS = {
    "concert": {"main-stage": 92, "food-chill": 68, "beach-zone": 54, "intrare-nord": 38, "vip-deck": 44},
    "apus": {"main-stage": 52, "food-chill": 61, "beach-zone": 90, "intrare-nord": 46, "vip-deck": 58},
    "pauza": {"main-stage": 34, "food-chill": 89, "beach-zone": 62, "intrare-nord": 31, "vip-deck": 40},
}


@router.get("", response_model=List[HeatmapZone])
async def get_heatmap_zones():
    """Returnează zonele festivalului din Costinești și densitățile curente."""
    return repository.get_heatmap_zones()


@router.patch("", response_model=List[HeatmapZone])
async def update_heatmap(payload: HeatmapUpdatePayload):
    """Actualizează densitatea uneia sau mai multor zone și recalculează alerta AI."""
    zones = repository.update_heatmap_densities(payload.updates, source=payload.source)
    zones_dump = [z.model_dump() for z in zones]
    await ws_manager.broadcast("HEATMAP_UPDATED", zones_dump)

    alert = await crowd_advisor.evaluate(zones, trigger_source=f"heatmap-{payload.source}")
    repository.set_latest_alert(alert)
    await ws_manager.broadcast("AI_ALERT_UPDATED", alert.model_dump())
    return zones


@router.post("/preset", response_model=List[HeatmapZone])
async def apply_heatmap_preset(req: HeatmapPresetRequest):
    """Aplică un scenariu predefinit (concert, apus, pauza)."""
    values = PRESETS[req.preset]
    return await update_heatmap(HeatmapUpdatePayload(updates=values, source=f"preset:{req.preset}"))
