from fastapi import Header, HTTPException, status
from app.core.config import settings


async def verify_module_key(
    x_module_key: str | None = Header(default=None, alias="X-Module-Key")
) -> str:
    """
    Verifică cheia X-Module-Key atunci când un alt sub-proiect (ex: Ticketing,
    Aplicație Participanți, Urgențe) trimite date către acest modul.
    """
    if not x_module_key or x_module_key != settings.MODULE_INTEGRATION_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Header X-Module-Key lipsă sau invalid pentru integrarea inter-module.",
        )
    return x_module_key
