"""Canonical festival-map coordinate contract shared by FCI endpoints and presets."""
import json
from pathlib import Path

MAP_PROJECT_PATH = (
    Path(__file__).resolve().parents[3]
    / "webapp"
    / "beach-please-ops"
    / "festival_map_studio_project.json"
)

MAP_WIDTH_PX = 1400
MAP_HEIGHT_PX = 920
METERS_PER_MAP_PIXEL = 0.35
GPS_BOUNDS = {
    "top_left": [43.9438, 28.6322],
    "top_right": [43.9438, 28.6383],
    "bottom_right": [43.9409, 28.6383],
    "bottom_left": [43.9409, 28.6322],
}

CANONICAL_CAMERAS = [
    {
        "id": "CAM-01",
        "name": "CAM-01: Mainstage Aerian (FOH)",
        "location": "Turn Sunet / Main Arena",
        "x": 655,
        "y": 535,
        "direction_deg": 270,
        "fov_deg": 78,
        "fov_polygon_map": [[640, 525], [670, 525], [860, 255], [450, 255]],
    },
    {
        "id": "CAM-02",
        "name": "CAM-02: Bar Nord Close-Up",
        "location": "Sector Vest / Bar Nord",
        "x": 365,
        "y": 350,
        "direction_deg": 0,
        "fov_deg": 65,
        "fov_polygon_map": [[375, 335], [495, 295], [495, 415], [375, 365]],
    },
    {
        "id": "CAM-03",
        "name": "CAM-03: Poartă A & Flux Sud",
        "location": "Acces Principal Sud",
        "x": 450,
        "y": 785,
        "direction_deg": 35,
        "fov_deg": 72,
        "fov_polygon_map": [[455, 780], [585, 710], [615, 825], [465, 810]],
    },
]


def load_map_project():
    """Return the shared map project when present, with contract metadata as fallback."""
    if MAP_PROJECT_PATH.is_file():
        return json.loads(MAP_PROJECT_PATH.read_text(encoding="utf-8"))
    return {
        "meta": {
            "width_px": MAP_WIDTH_PX,
            "height_px": MAP_HEIGHT_PX,
            "meters_per_map_pixel": METERS_PER_MAP_PIXEL,
            "gps_bounds": GPS_BOUNDS,
        },
        "zones": [],
        "pois": [],
        "path_nodes": [],
        "path_edges": [],
        "cameras": [],
    }


def map_to_gps(x, y):
    """Convert canonical map pixels to GPS latitude/longitude using map bounds."""
    bounds = load_map_project()["meta"]["gps_bounds"]
    west = bounds["top_left"][1]
    east = bounds["top_right"][1]
    north = bounds["top_left"][0]
    south = bounds["bottom_left"][0]
    return north + (south - north) * (y / MAP_HEIGHT_PX), west + (east - west) * (x / MAP_WIDTH_PX)


def gps_to_map(latitude, longitude):
    """Convert GPS latitude/longitude to canonical map pixels."""
    bounds = load_map_project()["meta"]["gps_bounds"]
    west = bounds["top_left"][1]
    east = bounds["top_right"][1]
    north = bounds["top_left"][0]
    south = bounds["bottom_left"][0]
    return MAP_WIDTH_PX * (longitude - west) / (east - west), MAP_HEIGHT_PX * (latitude - north) / (south - north)
