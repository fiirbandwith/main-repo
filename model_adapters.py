from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
import os
import time
from typing import Optional
import cv2
import numpy as np
from PIL import Image
from ultralytics import YOLO, RTDETR

try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False


@dataclass
class PersonTrack:
    track_id: int
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2
    foot_point: tuple[float, float]          # punct contact cu solul (x_center, y_bottom)
    confidence: float
    aspect_ratio: float                      # width / height (util pentru cadere)
    is_pose_fallen: bool = False             # flag din modelul Pose


@dataclass
class AnomalyVerdict:
    is_emergency: bool
    category: str
    confidence: float
    reasoning: str
    source: str


class BaseCrowdDetector(ABC):
    @abstractmethod
    def detect_and_track(self, frame: np.ndarray, conf: float = 0.35) -> list[PersonTrack]:
        pass


class UltralyticsTrackerAdapter(BaseCrowdDetector):
    """Adaptor unificat pentru YOLO11, YOLOv8 si RT-DETR + ByteTrack."""

    def __init__(self, weights_name: str = "yolo11s.pt"):
        self.weights_name = weights_name
        if "rtdetr" in weights_name.lower():
            self.model = RTDETR(weights_name)
        else:
            self.model = YOLO(weights_name)

    def detect_and_track(self, frame: np.ndarray, conf: float = 0.35) -> list[PersonTrack]:
        results = self.model.track(
            frame,
            persist=True,
            classes=[0],  # clasa 0 = person in COCO
            tracker="bytetrack.yaml",
            conf=conf,
            verbose=False,
        )
        tracks: list[PersonTrack] = []
        if not results or results[0].boxes is None:
            return tracks

        boxes = results[0].boxes
        xyxy_list = boxes.xyxy.cpu().numpy()
        conf_list = boxes.conf.cpu().numpy()
        id_list = boxes.id.int().cpu().numpy() if boxes.id is not None else list(range(len(xyxy_list)))

        for xyxy, score, tid in zip(xyxy_list, conf_list, id_list):
            x1, y1, x2, y2 = map(float, xyxy)
            w = max(x2 - x1, 1.0)
            h = max(y2 - y1, 1.0)
            foot_x = (x1 + x2) / 2.0
            foot_y = y2
            tracks.append(
                PersonTrack(
                    track_id=int(tid),
                    bbox=(x1, y1, x2, y2),
                    foot_point=(foot_x, foot_y),
                    confidence=float(score),
                    aspect_ratio=w / h,
                    is_pose_fallen=(w / h) > 1.35,
                )
            )
        return tracks


class UltralyticsPoseAdapter(BaseCrowdDetector):
    """Adaptor bazat pe schelet (Keypoints) pentru detectie precisa a caderilor (#8)."""

    def __init__(self, weights_name: str = "yolo11s-pose.pt"):
        self.model = YOLO(weights_name)

    def detect_and_track(self, frame: np.ndarray, conf: float = 0.35) -> list[PersonTrack]:
        results = self.model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=conf,
            verbose=False,
        )
        tracks: list[PersonTrack] = []
        if not results or results[0].boxes is None:
            return tracks

        boxes = results[0].boxes
        xyxy_list = boxes.xyxy.cpu().numpy()
        conf_list = boxes.conf.cpu().numpy()
        id_list = boxes.id.int().cpu().numpy() if boxes.id is not None else list(range(len(xyxy_list)))
        kpts_list = results[0].keypoints.xy.cpu().numpy() if results[0].keypoints is not None else [None] * len(xyxy_list)

        for xyxy, score, tid, kpts in zip(xyxy_list, conf_list, id_list, kpts_list):
            x1, y1, x2, y2 = map(float, xyxy)
            w = max(x2 - x1, 1.0)
            h = max(y2 - y1, 1.0)

            pose_fallen = (w / h) > 1.35
            if kpts is not None and len(kpts) >= 13:
                # COCO keypoints: 5,6 = umeri; 11,12 = solduri
                shoulders_y = [kpts[i][1] for i in (5, 6) if kpts[i][1] > 0]
                hips_y = [kpts[i][1] for i in (11, 12) if kpts[i][1] > 0]
                if shoulders_y and hips_y:
                    dy = abs(np.mean(hips_y) - np.mean(shoulders_y))
                    # Daca umerii si soldurile sunt aproape pe aceeasi linie orizontala
                    if dy < 0.25 * h:
                        pose_fallen = True

            tracks.append(
                PersonTrack(
                    track_id=int(tid),
                    bbox=(x1, y1, x2, y2),
                    foot_point=((x1 + x2) / 2.0, y2),
                    confidence=float(score),
                    aspect_ratio=w / h,
                    is_pose_fallen=pose_fallen,
                )
            )
        return tracks


class VLMAnomalyVerifier:
    """
    Etapa 2 pentru detectia anomaliilor (#8):
    Valideaza semantic un crop suspect folosind Gemini VLM sau un mod Mock pentru testare.
    """

    def __init__(self, mode: str = "Heuristic Only", model_name: str = "gemini-2.5-flash", cooldown_sec: float = 15.0):
        self.mode = mode
        self.model_name = model_name
        self.cooldown_sec = cooldown_sec
        self._cache: dict[int, tuple[float, AnomalyVerdict]] = {}
        self.client = None

        if self.mode == "Gemini VLM (API)" and HAS_GENAI and os.getenv("GEMINI_API_KEY"):
            self.client = genai.Client()

    def verify(self, frame: np.ndarray, track: PersonTrack, zone_context: str = "zona tranzit") -> AnomalyVerdict:
        now = time.time()
        if track.track_id in self._cache:
            ts, cached_verdict = self._cache[track.track_id]
            if now - ts < self.cooldown_sec:
                return cached_verdict

        if self.mode == "Heuristic Only":
            verdict = AnomalyVerdict(
                is_emergency=True,
                category="fallen_person_heuristic",
                confidence=0.72,
                reasoning=f"Raport geometrie {track.aspect_ratio:.2f} si imobilitate in {zone_context}.",
                source="CV Heuristic",
            )
        elif self.mode == "Mock VLM (Demo)" or self.client is None:
            # Simuleaza filtrarea alarmelor false: daca e zona de iarba/relaxare respinge, in tranzit confirma
            is_transit = "tranzit" in zone_context.lower() or "poarta" in zone_context.lower()
            verdict = AnomalyVerdict(
                is_emergency=is_transit,
                category="fallen_person" if is_transit else "false_positive_sitting",
                confidence=0.91,
                reasoning=(
                    "VLM Mock: Persoana intinsa in zona de flux pietonal activ, necesita verificare medicala."
                    if is_transit
                    else "VLM Mock: Participanti asezati relaxat in afara culoarului de tranzit."
                ),
                source="Mock VLM",
            )
        else:
            verdict = self._call_gemini_vlm(frame, track, zone_context)

        self._cache[track.track_id] = (now, verdict)
        return verdict

    def _call_gemini_vlm(self, frame: np.ndarray, track: PersonTrack, zone_context: str) -> AnomalyVerdict:
        h, w, _ = frame.shape
        x1, y1, x2, y2 = track.bbox
        pad_x = (x2 - x1) * 0.6
        pad_y = (y2 - y1) * 0.6
        cx1, cy1 = max(0, int(x1 - pad_x)), max(0, int(y1 - pad_y))
        cx2, cy2 = min(w, int(x2 + pad_x)), min(h, int(y2 + pad_y))

        crop_rgb = cv2.cvtColor(frame[cy1:cy2, cx1:cx2], cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(crop_rgb)

        prompt = (
            f"Esti un sistem AI de siguranta la un festival. Analizeaza imaginea decupata din '{zone_context}'. "
            "Determina daca exista o urgenta reala (persoana cazuta/lesinata, altercatie sau presiune periculoasa la gard) "
            "sau este o alarma falsa (oameni care stau jos intentionat pe iarba, leaga sireturile sau danseaza). "
            "Raspunde STRICT in format JSON cu cheile: "
            '{"is_emergency": bool, "category": "fallen_person|altercation|fence_crush|false_positive", '
            '"confidence": float, "reasoning": "explicatie scurta in romana"}.'
        )

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=[pil_img, prompt],
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1),
            )
            data = json.loads(response.text)
            return AnomalyVerdict(
                is_emergency=bool(data.get("is_emergency", False)),
                category=str(data.get("category", "unknown")),
                confidence=float(data.get("confidence", 0.5)),
                reasoning=str(data.get("reasoning", "")),
                source=f"Gemini ({self.model_name})",
            )
        except Exception as exc:
            return AnomalyVerdict(
                is_emergency=True,
                category="vlm_fallback",
                confidence=0.6,
                reasoning=f"Fallback CV (eroare API VLM: {exc})",
                source="CV Fallback",
            )


DETECTOR_REGISTRY = {
    "YOLO11 Nano (Rapid - Testare)": lambda: UltralyticsTrackerAdapter("yolo11n.pt"),
    "YOLO11 Small (Echilibrat)": lambda: UltralyticsTrackerAdapter("yolo11s.pt"),
    "YOLO11 Medium (Acuratete Ridicata)": lambda: UltralyticsTrackerAdapter("yolo11m.pt"),
    "RT-DETR Large (Transformer)": lambda: UltralyticsTrackerAdapter("rtdetr-l.pt"),
    "YOLO11 Pose (Detectie Caderi)": lambda: UltralyticsPoseAdapter("yolo11s-pose.pt"),
}
