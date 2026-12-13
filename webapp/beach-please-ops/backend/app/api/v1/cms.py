from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException

from app.core.festival_time import effective_start
from app.db.repository import repository
from app.models.schemas import FestivalCmsData, ScheduleDelayRequest
from app.ws.manager import public_ws_manager, ws_manager

router = APIRouter(prefix="/cms", tags=["CMS Site Public"])


async def broadcast_cms(old: FestivalCmsData, saved: FestivalCmsData, note: Optional[str] = None) -> None:
    """Anunță /ops și, dacă programul s-a schimbat, site-ul public."""
    await ws_manager.broadcast("CMS_UPDATED", saved.model_dump())
    if old.schedule == saved.schedule:
        return

    await public_ws_manager.broadcast(
        "SCHEDULE_UPDATED", {"schedule": [item.model_dump() for item in saved.schedule]}
    )
    before = {item.id: item for item in old.schedule}
    for item in saved.schedule:
        previous = before.get(item.id)
        if previous is None:
            continue
        new_start = effective_start(item.time, item.delayMin)
        if new_start == effective_start(previous.time, previous.delayMin):
            continue
        await public_ws_manager.broadcast(
            "SCHEDULE_DELAY",
            {
                "itemId": item.id,
                "title": item.title,
                "place": item.place,
                "originalTime": previous.time,
                "newStart": new_start,
                "delayMin": item.delayMin,
                "note": note,
                "at": datetime.now(timezone.utc).isoformat(),
            },
        )


@router.get("", response_model=FestivalCmsData)
async def get_public_cms():
    """Returnează toate datele publice ale festivalului (Program, Repere, Zone, Ghid)."""
    return repository.get_cms()


@router.put("", response_model=FestivalCmsData)
async def publish_public_cms(payload: FestivalCmsData):
    """Salvează modificările în Supabase/Local DB și le propagă live prin WebSockets."""
    old = repository.get_cms()
    saved = repository.save_cms(payload)
    await broadcast_cms(old, saved)
    return saved


@router.post("/reset", response_model=FestivalCmsData)
async def reset_public_cms():
    """Revine la datele inițiale implicite ale festivalului."""
    old = repository.get_cms()
    reset_data = repository.reset_cms()
    await broadcast_cms(old, reset_data)
    return reset_data


@router.post("/schedule/{item_id}/delay", response_model=FestivalCmsData)
async def announce_delay(item_id: str, request: ScheduleDelayRequest):
    """Setează întârzierea unui moment și îi anunță imediat pe participanți."""
    old = repository.get_cms()
    updated = old.model_copy(deep=True)
    item = next((entry for entry in updated.schedule if entry.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Momentul '{item_id}' nu există în program.")

    item.delayMin = request.delayMin
    saved = repository.save_cms(updated)
    await broadcast_cms(old, saved, request.note)
    return saved
