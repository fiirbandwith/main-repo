import re
import unicodedata
from typing import Dict, List, Literal, Optional, Any
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-") or uuid4().hex


# ==============================================================================
# 1. CMS SITE PUBLIC (Ferestrele 1 - 4 din index.html)
# ==============================================================================
class HighlightItem(BaseModel):
    time: str = Field(..., examples=["20:45"])
    text: str = Field(..., examples=["Apusul pe scena principală, chiar lângă mare"])


class ScheduleItem(BaseModel):
    id: str = ""
    time: str = Field(..., examples=["23:00"])
    title: str = Field(..., examples=["Headliner Show"])
    place: str = Field(..., examples=["Main Stage"])
    category: Literal["main", "beach", "night"] = "main"
    desc: str = ""
    durationMin: int = Field(60, ge=5, le=600)
    delayMin: int = Field(0, ge=0, le=240)

    @model_validator(mode="after")
    def _fill_id(self) -> "ScheduleItem":
        # Derived from content so old data gets the same id on every load.
        self.id = self.id or _slug(f"{self.time}-{self.title}")
        return self


class ScheduleDelayRequest(BaseModel):
    delayMin: int = Field(..., ge=0, le=240)
    note: Optional[str] = Field(None, max_length=200)


class ZoneDetail(BaseModel):
    code: str = Field(..., examples=["ZONA 01"])
    tag: str = Field(..., examples=["ENERGIE MAXIMĂ"])
    name: str = Field(..., examples=["Scena Principală"])
    desc: str = ""
    items: List[str] = Field(default_factory=list)


class FestivalCmsData(BaseModel):
    highlights: List[HighlightItem]
    schedule: List[ScheduleItem]
    zones: List[ZoneDetail]
    guideAnswers: Dict[str, str]
    defaultGuideAnswer: str
    updatedAt: Optional[str] = None

    @model_validator(mode="after")
    def _unique_schedule_ids(self) -> "FestivalCmsData":
        seen: set = set()
        for item in self.schedule:
            base, n = item.id, 2
            while item.id in seen:
                item.id, n = f"{base}-{n}", n + 1
            seen.add(item.id)
        return self


# ==============================================================================
# 2. HARTĂ & HEATMAP (Fereastra 7 din index.html)
# ==============================================================================
class HeatmapZone(BaseModel):
    id: str
    name: str
    x: float = Field(..., ge=0.0, le=1.0)
    y: float = Field(..., ge=0.0, le=1.0)
    lat: float = 43.9475
    lng: float = 28.6368
    density: int = Field(..., ge=0, le=100)
    capacity: int = 5000
    exitNote: str = ""
    source: str = "manual"


class HeatmapUpdatePayload(BaseModel):
    updates: Dict[str, int] = Field(
        ...,
        description="Dicționar {zone_id: density_0_100}",
        examples=[{"main-stage": 88, "food-chill": 62}],
    )
    source: str = "manual"


class HeatmapPresetRequest(BaseModel):
    preset: Literal["concert", "apus", "pauza"]


# ==============================================================================
# 3. CAMERE VIDEO CCTV + OPENCV & YOLO (Fereastra 5)
# ==============================================================================
class BoundingBox(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    label: str = "person"


class CameraInfo(BaseModel):
    id: str
    name: str
    shortLabel: str
    zoneId: str
    source: str
    maxCapacity: int


class CameraDetectionResult(BaseModel):
    cameraId: str
    cameraName: str
    zoneId: str
    personCount: int
    estimatedDensity: int
    detectorBackend: str
    inferenceMs: float
    boxes: List[BoundingBox] = Field(default_factory=list)
    timestamp: str


# ==============================================================================
# 4. ANALIZĂ AI AGLOMERAȚIE / LLM (Fereastra 6)
# ==============================================================================
class AiCrowdAlert(BaseModel):
    riskLevel: Literal["SCĂZUT", "MODERAT", "RIDICAT", "CRITIC"]
    targetZone: str
    targetZoneId: str
    peakDensity: int
    zoneStatus: str
    securityAdvice: str
    triggerSource: str = "opencv-yolo-advisor"
    timestamp: str


# ==============================================================================
# 5. INTEGRARE CU ALTE PROIECTE (FEDERATION / EVENT BUS)
# ==============================================================================
class ExternalEventIn(BaseModel):
    sourceModule: str = Field(..., examples=["ticketing-nfc", "attendee-mobile", "emergency-dispatch"])
    eventType: str = Field(..., examples=["GATE_CHECKIN_BURST", "ZONE_DENSITY_REPORT", "MEDICAL_INCIDENT"])
    payload: Dict[str, Any] = Field(default_factory=dict)


FeedbackCategory = Literal["audio", "toilets", "climate", "staff", "suggestion"]


class FeedbackSubmission(BaseModel):
    category: FeedbackCategory
    rating: int = Field(..., ge=1, le=5)
    zone_id: str = Field(..., min_length=1, max_length=80)
    zone_name: str = Field(..., min_length=1, max_length=120)
    comment: str = Field("", max_length=300)

    @field_validator("zone_id", "zone_name", "comment", mode="before")
    @classmethod
    def trim_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value
