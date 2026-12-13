"""Configurația camerelor și a festivalului, starea de rulare și salvarea pe disc."""
import json
import os
import time
from pathlib import Path
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field

from .geometry import Projector, align_errors, cam_params, reset_alignment, solve_alignment
from .map_contract import (
    CANONICAL_CAMERAS,
    MAP_HEIGHT_PX,
    MAP_WIDTH_PX,
    METERS_PER_MAP_PIXEL,
)
from .pipeline import aggregate, process_camera

Point = Annotated[list[float], Field(min_length=2, max_length=2)]
Polygon = list[Point]


class Zone(BaseModel):
    zone_id: str = Field(min_length=1, max_length=80)
    polygon: Polygon
    map_center: Optional[Point] = None


class Exclusion(BaseModel):
    id: str = Field(max_length=80)
    label: str = Field(max_length=80)
    polygon: Polygon


class Detector(BaseModel):
    """Setările detecției pentru o cameră. Toate se reglează din pagina de calibrare."""
    # Presetare de decupaje; "custom" folosește tile_cols x tile_rows.
    # yolo: casete pe persoane; p2pnet: un punct pe fiecare cap (mulțimi dense); combined: ambele, fără dubluri
    method: Literal["yolo", "p2pnet", "combined"] = "yolo"
    p2p_threshold: float = Field(0.5, ge=0.05, le=0.95)            # scorul minim al unui punct P2PNet
    p2p_scale: float = Field(1.0, ge=0.5, le=4.0)                  # mărirea zonei înainte de P2PNet (capete mici)
    p2p_max_side: int = Field(2560, ge=512, le=6144)               # limita de viteză/memorie după mărire
    model: Literal["auto", "single_pass", "sahi_3x3", "sahi_4x4", "custom"] = "auto"
    conf: float = Field(0.25, ge=0.01, le=0.99)
    weights: str = Field("yolo11n.pt", pattern=r"^[\w.\-]{1,80}\.(pt|onnx|engine|torchscript)$")
    imgsz: int = Field(640, ge=320, le=2560, multiple_of=32)       # rezoluția la care rulează YOLO (latura lungă)
    iou: float = Field(0.6, ge=0.1, le=0.95)                       # NMS: mai mare păstrează persoanele lipite
    max_det: int = Field(1000, ge=10, le=5000)                     # pe trecere / decupaj
    tile_cols: int = Field(3, ge=1, le=8)
    tile_rows: int = Field(3, ge=1, le=8)
    tile_overlap: float = Field(0.2, ge=0.0, le=0.5)
    tile_region: Literal["full", "roi"] = "full"                   # "roi": doar dreptunghiul limitelor mulțimii
    full_pass: bool = True                                         # trecere și pe toată regiunea (persoane apropiate)
    min_box_h: float = Field(0, ge=0, le=640)                      # înălțimea casetei în pixeli canvas (960x640)
    max_box_h: float = Field(640, ge=1, le=640)
    augment: bool = False                                          # TTA: mai lent, uneori prinde mai mult
    capture: Literal["canvas", "1280", "1920", "2560", "native"] = "1920"  # rezoluția cadrului trimis de browser


class Persp(BaseModel):
    mode: Literal["off", "manual"] = "off"
    tilt: float = Field(35, ge=3, le=90)
    height: float = Field(8, ge=1, le=500)
    range: float = Field(80, ge=10, le=3000)


class AlignPair(BaseModel):
    img: Point
    map: Point


class Camera(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    name: str = Field(max_length=120)
    location: str = Field("", max_length=120)
    accent_color: str = Field("#38bdf8", max_length=16)
    enabled: bool = True
    demo_preset: str = Field("gate_bar_est", max_length=40)
    source_mode: Literal["demo", "image", "video"] = "demo"
    source_size: Point = [960, 640]
    map_position: Optional[Point] = None
    direction_deg: float = 270
    fov_angle_deg: float = Field(75, ge=20, le=140)
    demo_calib_pts: Optional[Annotated[list[Point], Field(min_length=4, max_length=4)]] = None
    projection_target: Optional[Annotated[list[Point], Field(min_length=4, max_length=4)]] = None
    clip_to_fov: bool = True
    fov_polygon_map: Polygon = []
    clip_to_video: bool = True
    video_include_polygon: Polygon = []
    zones: list[Zone] = []
    exclusion_zones: list[Exclusion] = []
    detector: Detector = Detector()
    persp: Persp = Persp()
    align_pairs: list[AlignPair] = []
    align_estimate_extra: bool = True
    fov_before_align: Optional[Polygon] = None


class Settings(BaseModel):
    meters_per_map_pixel: float = Field(METERS_PER_MAP_PIXEL, gt=0, le=100)
    density_threshold: float = Field(3.5, gt=0, le=20)
    service_rate_per_min: float = Field(4.5, gt=0, le=1000)


PRESETS = [
    Camera(id="CAM-01", name=CANONICAL_CAMERAS[0]["name"], location=CANONICAL_CAMERAS[0]["location"], accent_color="#38bdf8",
           demo_preset="mainstage", map_position=[CANONICAL_CAMERAS[0]["x"], CANONICAL_CAMERAS[0]["y"]],
           direction_deg=CANONICAL_CAMERAS[0]["direction_deg"], fov_angle_deg=CANONICAL_CAMERAS[0]["fov_deg"],
           persp=Persp(tilt=41, height=19, range=130),
           demo_calib_pts=[[140, 145], [820, 145], [900, 565], [60, 565]],
           projection_target=[[450, 255], [860, 255], [670, 525], [640, 525]],
           fov_polygon_map=CANONICAL_CAMERAS[0]["fov_polygon_map"],
           exclusion_zones=[Exclusion(id="EX-1", label="Turn Sunet FOH", polygon=[[445, 320], [515, 320], [515, 382], [445, 382]])]),
    Camera(id="CAM-02", name=CANONICAL_CAMERAS[1]["name"], location=CANONICAL_CAMERAS[1]["location"], accent_color="#fb923c",
           demo_preset="bar_nord_closeup", map_position=[CANONICAL_CAMERAS[1]["x"], CANONICAL_CAMERAS[1]["y"]],
           direction_deg=CANONICAL_CAMERAS[1]["direction_deg"], fov_angle_deg=CANONICAL_CAMERAS[1]["fov_deg"],
           persp=Persp(tilt=25, height=5, range=60),
           demo_calib_pts=[[180, 145], [430, 145], [440, 540], [170, 540]],
           projection_target=CANONICAL_CAMERAS[1]["fov_polygon_map"],
           fov_polygon_map=CANONICAL_CAMERAS[1]["fov_polygon_map"],
           video_include_polygon=[[175, 145], [435, 145], [445, 540], [165, 540]],
           zones=[Zone(zone_id="Bar Nord", polygon=[[185, 150], [420, 150], [430, 530], [175, 530]], map_center=[425, 350])]),
    Camera(id="CAM-03", name=CANONICAL_CAMERAS[2]["name"], location=CANONICAL_CAMERAS[2]["location"], accent_color="#34d399",
           demo_preset="gate_bar_est", map_position=[CANONICAL_CAMERAS[2]["x"], CANONICAL_CAMERAS[2]["y"]],
           direction_deg=CANONICAL_CAMERAS[2]["direction_deg"], fov_angle_deg=CANONICAL_CAMERAS[2]["fov_deg"],
           persp=Persp(tilt=28, height=6, range=90),
           demo_calib_pts=[[210, 180], [740, 180], [760, 570], [190, 570]],
           projection_target=CANONICAL_CAMERAS[2]["fov_polygon_map"],
           fov_polygon_map=CANONICAL_CAMERAS[2]["fov_polygon_map"],
           zones=[Zone(zone_id="Bar Est", polygon=[[600, 175], [735, 175], [745, 450], [600, 450]], map_center=[915, 380])]),
]


class Store:
    """Starea în memorie. Configurația (camere + setări) se salvează în fișierul JSON `path`."""

    def __init__(self, path=None):
        self.path = Path(path or os.getenv("FCI_DATA_FILE", Path(__file__).resolve().parent.parent / "data" / "state.json"))
        self.cameras, self.settings = {}, Settings()
        self.runs = {}  # id -> {dwell, raw, result, last_media_time, rev, analyzed_media_time, detector_mode, inference_ms, detector_stats, error}
        self.frame_idx = 0
        self.telemetry = None
        migrated = False
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            coordinate_version = data.get("map_coordinate_version", 1)
            migrated = coordinate_version < 2
            settings_data = data.get("settings", {})
            if coordinate_version < 2 and settings_data.get("meters_per_map_pixel", 0.307) == 0.307:
                settings_data["meters_per_map_pixel"] = METERS_PER_MAP_PIXEL
            self.settings = Settings(**settings_data)
            for c in data.get("cameras", []):
                if coordinate_version < 2:
                    self._migrate_legacy_map_coordinates(c)
                self.cameras[c["id"]] = Camera(**c).model_dump()
        else:
            for c in PRESETS:
                self.cameras[c.id] = c.model_dump()
        self.refresh()
        if migrated:
            self.save()

    @staticmethod
    def _migrate_legacy_map_coordinates(camera):
        scale_x, scale_y = MAP_WIDTH_PX / 960, MAP_HEIGHT_PX / 640

        def scale(point):
            return [point[0] * scale_x, point[1] * scale_y]

        for field in ("map_position", "fov_polygon_map", "projection_target", "fov_before_align"):
            if camera.get(field):
                if field == "map_position":
                    camera[field] = scale(camera[field])
                else:
                    camera[field] = [scale(point) for point in camera[field]]
        for pair in camera.get("align_pairs", []):
            pair["map"] = scale(pair["map"])
        for zone in camera.get("zones", []):
            if zone.get("map_center"):
                zone["map_center"] = scale(zone["map_center"])

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"map_coordinate_version": 2, "settings": self.settings.model_dump(), "cameras": list(self.cameras.values())},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)  # scriere atomică: un crash nu lasă fișierul pe jumătate

    def run(self, cam_id):
        return self.runs.setdefault(cam_id, {"dwell": {}, "active_tracks": {}, "next_track_id": 1,
                                             "raw": None, "result": None, "last_media_time": None, "last_received_at": None, "rev": -1,
                                             "analyzed_media_time": None, "detector_mode": None, "inference_ms": None,
                                             "detector_stats": None, "error": None})

    def upsert_camera(self, cam: Camera):
        new = cam.model_dump()
        old = self.cameras.get(new["id"])
        solved = False
        if old:
            new["fov_before_align"] = old.get("fov_before_align")  # câmp administrat de server
            changed = new["align_pairs"] != old["align_pairs"] or new["align_estimate_extra"] != old["align_estimate_extra"]
            if changed and not new["align_pairs"]:
                reset_alignment(new)
                solved = True
            elif changed and len(new["align_pairs"]) >= 2:
                solved = solve_alignment(new, self.settings.meters_per_map_pixel, new["align_estimate_extra"])
        self.cameras[new["id"]] = new
        self.save()
        self.reprocess(new["id"])
        return new, solved

    def align_errors(self, cam):
        if cam["persp"]["mode"] == "off" or not cam.get("map_position"):
            return []
        return [e if e != float("inf") else None for e in align_errors(cam, cam_params(cam), self.settings.meters_per_map_pixel)]

    def delete_camera(self, cam_id):
        self.cameras.pop(cam_id, None)
        self.runs.pop(cam_id, None)
        self.save()
        self.refresh()

    def update_settings(self, s: Settings):
        scale_changed = s.meters_per_map_pixel != self.settings.meters_per_map_pixel
        self.settings = s
        if scale_changed:
            # The camera model (height, range) is solved in metres, so a new map
            # scale needs the landmark calibration solved again.
            for cam in self.cameras.values():
                if len(cam.get("align_pairs") or []) >= 2:
                    solve_alignment(cam, s.meters_per_map_pixel, cam.get("align_estimate_extra", True))
        self.save()
        for cam_id in self.cameras:
            self.reprocess(cam_id, refresh=False)
        self.refresh()

    def ingest(self, cam_id, detections, media_time=None, rev=0, detector_mode=None, inference_ms=None, detector_stats=None):
        """Detecții noi pentru o cameră (coordonate canvas 960x640). Întoarce False dacă sunt dintr-o sursă veche."""
        run = self.run(cam_id)
        if rev < run["rev"]:
            return False
        if rev > run["rev"]:
            run.update(dwell={}, active_tracks={}, next_track_id=1, last_media_time=None, last_received_at=None, rev=rev)
        prev = run["last_media_time"]
        if prev is not None and media_time is not None and media_time < prev:
            run.update(dwell={}, active_tracks={}, next_track_id=1)  # videoclipul a reluat de la început
        received_at = time.monotonic()
        if prev is not None and media_time is not None and media_time > prev:
            dt = media_time - prev
        elif run["last_received_at"] is not None:
            dt = received_at - run["last_received_at"]
        else:
            dt = 0.0
        run.update(raw=detections, last_media_time=media_time, analyzed_media_time=media_time,
                   last_received_at=received_at, detector_mode=detector_mode, inference_ms=inference_ms,
                   detector_stats=detector_stats, error=None)
        process_camera(self.cameras[cam_id], run, detections, dt, self.settings.meters_per_map_pixel)
        self.refresh()
        return True

    def reprocess(self, cam_id, refresh=True):
        """Recalculează ultimele detecții după o schimbare de configurație (fără detecție nouă)."""
        run = self.run(cam_id)
        if run["raw"] is not None:
            process_camera(self.cameras[cam_id], run, run["raw"], 0.0, self.settings.meters_per_map_pixel)
        if refresh:
            self.refresh()

    def refresh(self):
        self.frame_idx += 1
        self.telemetry = aggregate(list(self.cameras.values()), self.runs, self.settings.model_dump(), self.frame_idx)

    def camera_results(self):
        out = {}
        for cam_id in self.cameras:
            run = self.run(cam_id)
            res = run["result"] or {"tracks": [], "valid_points": [], "clipped": 0}
            out[cam_id] = {"tracks": res["tracks"], "valid_count": len(res["valid_points"]), "clipped": res["clipped"],
                           "valid_points": res["valid_points"], "analyzed_media_time": run["analyzed_media_time"],
                           "detector_mode": run["detector_mode"], "inference_ms": run["inference_ms"],
                           "detector_stats": run["detector_stats"], "error": run["error"]}
        return out
