"""booth-translator-service entrypoint.

FastAPI app serving:
  - REST  /api/v1/booth/*        (DJ booth control)
  - WS    /ws/v1/live-lyrics     (live lyric stream)
  - GET   /                      (temporary hackathon UI from temp-ui/)
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import routes_booth, ws_lyrics  # noqa: F401 (ws_lyrics wires broadcast)
from app.config import API_PORT, TEMP_UI_DIR
from app.services.transcriber import transcriber
from app.services.vocal_separator import vocal_separator
from app.services.music_queue import music_queue

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
log = logging.getLogger("booth")


async def _warm_models() -> None:
    """Load heavy ML models in background threads so startup stays fast."""
    for name, fn in (("uvr", vocal_separator._ensure_loaded), ("whisper", transcriber._ensure_loaded)):
        try:
            await asyncio.to_thread(fn)
            log.info("%s warm-up complete", name)
        except Exception as exc:
            log.error("%s warm-up failed: %s", name, exc)


app = FastAPI(
    title="booth-translator-service",
    description=(
        "Festival Live DJ Booth Lyrics & Translation Microservice. "
        "Organizer music queue upload/control endpoints are unauthenticated "
        "and trusted-network-only; do not expose them publicly."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_booth.router, prefix="/api/v1")
app.include_router(ws_lyrics.router)


@app.on_event("startup")
async def on_startup() -> None:
    await music_queue.initialize()
    asyncio.create_task(_warm_models())


@app.get("/healthz", tags=["meta"])
async def healthz() -> dict:
    return {"status": "ok"}


# Serve the disposable hackathon UI at "/" (API routes take precedence).
app.mount("/", StaticFiles(directory=str(TEMP_UI_DIR), html=True), name="temp-ui")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=API_PORT, reload=False)