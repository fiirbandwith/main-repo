"""Server de sine stătător: API + frontend-ul static. Pornire: uvicorn main:app --port 8001"""
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from fci.api import create_router

app = FastAPI(title="Festival Crowd Intelligence API")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("FCI_CORS_ORIGINS", "*").split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(create_router())

frontend = Path(__file__).resolve().parent.parent / "frontend"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=os.getenv("FCI_HOST", "0.0.0.0"),
        port=int(os.getenv("FCI_PORT", "8001")),
        reload=False,
    )
