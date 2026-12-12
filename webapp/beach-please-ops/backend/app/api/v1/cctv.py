from typing import List
from fastapi import APIRouter, HTTPException, Response
from app.ai.vision_detector import vision_detector
from app.db.repository import repository
from app.models.schemas import CameraDetectionResult, CameraInfo

router = APIRouter(prefix="/cctv", tags=["Camere Video (CCTV + OpenCV/YOLO)"])


@router.get("/cameras", response_model=List[CameraInfo])
async def list_cameras():
    """Listează cele 4 camere CCTV configurate în perimetrul festivalului."""
    return repository.get_cameras()


@router.get("/cameras/{camera_id}/detection", response_model=CameraDetectionResult)
async def get_camera_detection(camera_id: str):
    """Rulează sau returnează analiza OpenCV + YOLO pentru camera selectată."""
    cam = repository.get_camera(camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail="Camera nu a fost găsită.")

    zones = {z.id: z.density for z in repository.get_heatmap_zones()}
    current_density = zones.get(cam.zoneId, 50)
    result, _ = vision_detector.analyze_camera(cam, current_zone_density=current_density)
    return result


@router.get("/cameras/{camera_id}/frame.jpg")
async def get_camera_annotated_frame(camera_id: str):
    """Returnează imaginea JPEG adnotată cu bounding boxes YOLO pentru fluxul live."""
    cam = repository.get_camera(camera_id)
    if not cam:
        raise HTTPException(status_code=404, detail="Camera nu a fost găsită.")

    zones = {z.id: z.density for z in repository.get_heatmap_zones()}
    current_density = zones.get(cam.zoneId, 50)
    _, jpeg_bytes = vision_detector.analyze_camera(cam, current_zone_density=current_density)
    return Response(content=jpeg_bytes, media_type="image/jpeg")
