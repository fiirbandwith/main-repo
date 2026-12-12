from fastapi import APIRouter
from app.ai.crowd_advisor import crowd_advisor
from app.db.repository import repository
from app.models.schemas import AiCrowdAlert
from app.ws.manager import ws_manager

router = APIRouter(prefix="/ai", tags=["Analiză AI Aglomerație (LLM)"])


@router.get("/alert", response_model=AiCrowdAlert)
async def get_current_ai_alert():
    """Returnează starea curentă a zonei și recomandările de securitate (#llm-analysis-container)."""
    cached = repository.get_latest_alert()
    if cached:
        return cached
    zones = repository.get_heatmap_zones()
    alert = await crowd_advisor.evaluate(zones, trigger_source="initial-evaluation")
    repository.set_latest_alert(alert)
    return alert


@router.post("/analyze", response_model=AiCrowdAlert)
async def trigger_ai_analysis():
    """Forțează o nouă evaluare AI pe baza datelor curente și notifică clienții WebSocket."""
    zones = repository.get_heatmap_zones()
    alert = await crowd_advisor.evaluate(zones, trigger_source="manual-trigger")
    repository.set_latest_alert(alert)
    await ws_manager.broadcast("AI_ALERT_UPDATED", alert.model_dump())
    return alert
