from fastapi import APIRouter
from app.db.repository import repository
from app.models.schemas import FestivalCmsData
from app.ws.manager import ws_manager

router = APIRouter(prefix="/cms", tags=["CMS Site Public"])


@router.get("", response_model=FestivalCmsData)
async def get_public_cms():
    """Returnează toate datele publice ale festivalului (Program, Repere, Zone, Ghid)."""
    return repository.get_cms()


@router.put("", response_model=FestivalCmsData)
async def publish_public_cms(payload: FestivalCmsData):
    """Salvează modificările în Supabase/Local DB și le propagă live prin WebSockets."""
    saved = repository.save_cms(payload)
    await ws_manager.broadcast("CMS_UPDATED", saved.model_dump())
    return saved


@router.post("/reset", response_model=FestivalCmsData)
async def reset_public_cms():
    """Revine la datele inițiale implicite ale festivalului."""
    reset_data = repository.reset_cms()
    await ws_manager.broadcast("CMS_UPDATED", reset_data.model_dump())
    return reset_data
