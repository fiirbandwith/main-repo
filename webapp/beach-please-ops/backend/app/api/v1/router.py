from fastapi import APIRouter
from app.api.v1 import ai_alerts, cctv, cms, feedback, heatmap, integration

api_router = APIRouter()
api_router.include_router(cms.router)
api_router.include_router(heatmap.router)
api_router.include_router(cctv.router)
api_router.include_router(ai_alerts.router)
api_router.include_router(integration.router)
api_router.include_router(feedback.router)
