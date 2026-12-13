"use client";

import { useEffect, useRef } from "react";
import type { Feature, FeatureCollection, LineString, Point, Polygon } from "geojson";
import type { ExpressionSpecification, GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";
import mapProject from "../../../../festival_map_studio_project.json";
import type { FciMapOverlay } from "@/components/features/machine-vision/types";

type MapPoint = { x: number; y: number };
type Position = [number, number];

const gpsBounds = mapProject.meta.gps_bounds;
const topLeft = gpsBounds.top_left;
const topRight = gpsBounds.top_right;
const bottomLeft = gpsBounds.bottom_left;
const projectBounds: [[number, number], [number, number]] = [
  [bottomLeft[1], bottomLeft[0]],
  [topRight[1], topLeft[0]]
];
const imageCoordinates: [Position, Position, Position, Position] = [
  [topLeft[1], topLeft[0]],
  [topRight[1], topRight[0]],
  [gpsBounds.bottom_right[1], gpsBounds.bottom_right[0]],
  [bottomLeft[1], bottomLeft[0]]
];
const mapImageUrl = process.env.NEXT_PUBLIC_FESTIVAL_MAP_IMAGE_URL?.trim();
const backgroundSource = mapImageUrl
  ? { type: "image" as const, url: mapImageUrl, coordinates: imageCoordinates }
  : {
      type: "raster" as const,
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      maxzoom: 19,
      attribution: "© OpenStreetMap contributors"
    };
const backgroundPaint = mapImageUrl
  ? {}
  : {
      "raster-saturation": -0.75,
      "raster-brightness-min": 0.05,
      "raster-brightness-max": 0.45
    };

function toCoordinates(point: MapPoint): Position {
  const longitude = topLeft[1] + (point.x / mapProject.meta.width_px) * (topRight[1] - topLeft[1]);
  const latitude = topLeft[0] + (point.y / mapProject.meta.height_px) * (bottomLeft[0] - topLeft[0]);
  return [longitude, latitude];
}

/**
 * Official festival map ("HARTA OFICIALĂ 2026", 1008×756) placed on the canonical
 * 1400×920 map exactly like the standalone Machine Vision UI draws it: full
 * height, centred horizontally, with the rest filled in grass green. Camera
 * calibration landmarks picked on it therefore match the FCI service 1:1.
 */
const OFFICIAL_MAP_URL = "/maps/harta-oficiala-2026.jpg";
const OFFICIAL_MAP_FILL = "#dcebc8";
const officialImageWidth = 1008 * (mapProject.meta.height_px / 756);
const officialImageLeft = (mapProject.meta.width_px - officialImageWidth) / 2;
const officialImageCoordinates: [Position, Position, Position, Position] = [
  toCoordinates({ x: officialImageLeft, y: 0 }),
  toCoordinates({ x: officialImageLeft + officialImageWidth, y: 0 }),
  toCoordinates({ x: officialImageLeft + officialImageWidth, y: mapProject.meta.height_px }),
  toCoordinates({ x: officialImageLeft, y: mapProject.meta.height_px })
];

export type FestivalBaseMap = "street" | "official";

// On the official map the camera may pan/zoom out well past the image, so the
// whole map always fits whatever the panel's aspect ratio is.
const lngSpan = projectBounds[1][0] - projectBounds[0][0];
const latSpan = projectBounds[1][1] - projectBounds[0][1];
const officialMaxBounds: [[number, number], [number, number]] = [
  [projectBounds[0][0] - lngSpan, projectBounds[0][1] - latSpan],
  [projectBounds[1][0] + lngSpan, projectBounds[1][1] + latSpan]
];

function fciFeatureCollections(overlay?: FciMapOverlay) {
  const telemetry = overlay?.telemetry;
  const people: FeatureCollection<Point, { weight: number; kind: string }> = {
    type: "FeatureCollection",
    features: (telemetry?.points_2d ?? []).map((point) => ({
      type: "Feature",
      properties: { weight: 1, kind: "person" },
      geometry: { type: "Point", coordinates: toCoordinates(point) }
    }))
  };
  const trajectories: FeatureCollection<LineString, { speed_mps: number | null }> = {
    type: "FeatureCollection",
    features: (telemetry?.trajectories ?? []).flatMap((trajectory) => trajectory.points.length >= 2
      ? [{
          type: "Feature" as const,
          properties: { speed_mps: trajectory.speed_mps },
          geometry: { type: "LineString" as const, coordinates: trajectory.points.map(([x, y]) => toCoordinates({ x, y })) }
        }]
      : [])
  };
  const directions: FeatureCollection<Point, { bearing: number }> = {
    type: "FeatureCollection",
    features: (telemetry?.points_2d ?? []).flatMap((point) =>
      point.direction_deg == null || point.speed_mps == null || point.speed_mps <= 0.05
        ? []
        : [{
            type: "Feature" as const,
            properties: { bearing: point.direction_deg },
            geometry: { type: "Point" as const, coordinates: toCoordinates(point) }
          }]
    )
  };
  const pressure: FeatureCollection<Point, { level: string; label: string }> = {
    type: "FeatureCollection",
    features: (telemetry?.pressure_points ?? []).map((point) => ({
      type: "Feature",
      properties: { level: point.level, label: `Presiune · ${point.density_sqm.toFixed(1)} pers/m²` },
      geometry: { type: "Point", coordinates: toCoordinates(point) }
    }))
  };
  const cameras: FeatureCollection<Point, { weight: number; kind: string; label: string }> = {
    type: "FeatureCollection",
    features: (overlay?.cameras ?? []).flatMap((camera) => camera.map_position
      ? [{
          type: "Feature" as const,
          properties: { weight: 1, kind: "camera", label: camera.name },
          geometry: { type: "Point" as const, coordinates: toCoordinates({ x: camera.map_position[0], y: camera.map_position[1] }) }
        }]
      : [])
  };
  const fov: FeatureCollection<Polygon, { label: string }> = {
    type: "FeatureCollection",
    features: (overlay?.cameras ?? []).flatMap((camera) => {
      if (camera.fov_polygon_map.length < 3) return [];
      const ring = camera.fov_polygon_map.map(([x, y]) => toCoordinates({ x, y }));
      ring.push(ring[0]);
      return [{
        type: "Feature" as const,
        properties: { label: camera.name },
        geometry: { type: "Polygon" as const, coordinates: [ring] }
      }];
    })
  };
  const queues: FeatureCollection<Point, { weight: number; kind: string; label: string }> = {
    type: "FeatureCollection",
    features: (telemetry?.queues ?? []).flatMap((queue) => queue.map_center
      ? [{
          type: "Feature" as const,
          properties: { weight: Math.max(1, queue.count), kind: "queue", label: queue.zone_id },
          geometry: { type: "Point" as const, coordinates: toCoordinates({ x: queue.map_center[0], y: queue.map_center[1] }) }
        }]
      : [])
  };
  const align: FeatureCollection<Point, { label: string }> = {
    type: "FeatureCollection",
    features: (overlay?.alignPoints ?? []).map((point) => ({
      type: "Feature" as const,
      properties: { label: point.label },
      geometry: { type: "Point" as const, coordinates: toCoordinates(point) }
    }))
  };
  // Coverage polygon being drawn: vertices, the outline so far and, from 3 points, the area.
  const pendingPoints = overlay?.pendingPolygon ?? [];
  const pendingRing = pendingPoints.map(toCoordinates);
  const pendingFeatures: Array<Feature<Point | LineString | Polygon, { label: string }>> =
    pendingPoints.map((point, index) => ({
      type: "Feature",
      properties: { label: String(index + 1) },
      geometry: { type: "Point", coordinates: toCoordinates(point) }
    }));
  if (pendingRing.length >= 2) {
    pendingFeatures.push({
      type: "Feature",
      properties: { label: "" },
      geometry: { type: "LineString", coordinates: pendingRing.length >= 3 ? [...pendingRing, pendingRing[0]] : pendingRing }
    });
  }
  if (pendingRing.length >= 3) {
    pendingFeatures.push({
      type: "Feature",
      properties: { label: "" },
      geometry: { type: "Polygon", coordinates: [[...pendingRing, pendingRing[0]]] }
    });
  }
  const pending: FeatureCollection<Point | LineString | Polygon, { label: string }> = {
    type: "FeatureCollection",
    features: pendingFeatures
  };
  return { people, trajectories, directions, pressure, cameras, fov, queues, align, pending };
}

const zoneFeatures: FeatureCollection<
  Polygon,
  { name: string; color: string; type: string; capacity: number }
> = {
  type: "FeatureCollection",
  features: mapProject.zones.map((zone) => {
    const ring = zone.polygon.map(toCoordinates);
    ring.push(ring[0]);
    return {
      type: "Feature",
      properties: {
        name: zone.name,
        color: zone.color,
        type: zone.type,
        capacity: zone.max_capacity
      },
      geometry: { type: "Polygon", coordinates: [ring] }
    };
  })
};

const pathNodes = new Map(mapProject.path_nodes.map((node) => [node.id, node]));
const pathFeatures: FeatureCollection<LineString, { id: string }> = {
  type: "FeatureCollection",
  features: mapProject.path_edges.flatMap(([startId, endId]) => {
    const start = pathNodes.get(startId);
    const end = pathNodes.get(endId);
    if (!start || !end) return [];
    return [{
      type: "Feature" as const,
      properties: { id: `${startId}-${endId}` },
      geometry: { type: "LineString" as const, coordinates: [toCoordinates(start), toCoordinates(end)] }
    }];
  })
};

const cameraFeatures: FeatureCollection<Polygon, { name: string }> = {
  type: "FeatureCollection",
  features: mapProject.cameras.map((camera) => {
    const ring = camera.fovPolygonMap.map(toCoordinates);
    ring.push(ring[0]);
    return {
      type: "Feature",
      properties: { name: camera.name },
      geometry: { type: "Polygon", coordinates: [ring] }
    };
  })
};

const poiStyles: Record<string, { label: string; color: string }> = {
  stage: { label: "ST", color: "#fb7185" },
  bar: { label: "BA", color: "#f59e0b" },
  food: { label: "FD", color: "#fbbf24" },
  gate: { label: "IN", color: "#38bdf8" },
  medical: { label: "MD", color: "#f87171" },
  wc: { label: "WC", color: "#a3e635" },
  vip: { label: "VIP", color: "#c084fc" }
};

/** Zones, paths and camera fields from the Festival Map Studio export (street map only). */
function addStudioLayers(map: MapLibreMap) {
  map.addSource("festival-zones", { type: "geojson", data: zoneFeatures });
  map.addLayer({
    id: "festival-zone-fills",
    type: "fill",
    source: "festival-zones",
    paint: { "fill-color": ["get", "color"], "fill-opacity": 0.3 }
  });
  map.addLayer({
    id: "festival-zone-outlines",
    type: "line",
    source: "festival-zones",
    paint: {
      "line-color": ["get", "color"],
      "line-width": 2.5,
      "line-opacity": 0.95
    }
  });

  map.addSource("festival-camera-fields", { type: "geojson", data: cameraFeatures });
  map.addLayer({
    id: "festival-camera-fills",
    type: "fill",
    source: "festival-camera-fields",
    paint: { "fill-color": "#38bdf8", "fill-opacity": 0.12 }
  });
  map.addLayer({
    id: "festival-camera-outlines",
    type: "line",
    source: "festival-camera-fields",
    paint: { "line-color": "#38bdf8", "line-width": 1.5, "line-dasharray": [2, 2] }
  });

  map.addSource("festival-paths", { type: "geojson", data: pathFeatures });
  map.addLayer({
    id: "festival-path-lines",
    type: "line",
    source: "festival-paths",
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": "#f8e7ae", "line-width": 3, "line-opacity": 0.9 }
  });

  map.addLayer({
    id: "festival-zone-labels",
    type: "symbol",
    source: "festival-zones",
    layout: {
      "text-field": ["get", "name"],
      "text-size": 11,
      "text-anchor": "center",
      "text-allow-overlap": true
    },
    paint: {
      "text-color": "#ffffff",
      "text-halo-color": "#161614",
      "text-halo-width": 1.5
    }
  });
}

/**
 * Density heatmap in persons/m², computed like FCI does it: people are counted
 * in 5×5 m cells (at the FCI map scale) and each cell becomes one heatmap
 * point weighted sqrt(density / threshold). With the colour ramp below, a cell at
 * the alert threshold is red, half of it yellow, a quarter green, at any zoom.
 */
const DENSITY_CELL_M = 5;
// Kernel radius in density cells: wide enough to blend neighbouring cells into
// a local average instead of isolated dots.
const DENSITY_RADIUS_CELLS = 2.5;
// MapLibre's kernel is 0.399·exp(-4.5·(d/r)²); summed over a uniform grid of
// cells it gives 0.399·π·r²/4.5 per unit weight, so this intensity makes a
// uniform crowd with weight w read as heatmap-density ≈ w.
const DENSITY_HEATMAP_INTENSITY = 1 / (0.399 * Math.PI * DENSITY_RADIUS_CELLS ** 2 / 4.5);
const DENSITY_HEATMAP_COLOR: ExpressionSpecification = [
  "interpolate", ["linear"], ["heatmap-density"],
  0, "rgba(56,189,248,0)",
  0.03, "rgba(56,189,248,0.45)",
  0.15, "#38bdf8",
  0.35, "#34d399",
  0.6, "#fbbf24",
  0.85, "#f43f5e"
];

function densityCellPx(metersPerMapPixel?: number) {
  const mpp = metersPerMapPixel && metersPerMapPixel > 0 ? metersPerMapPixel : 0.35;
  return Math.max(DENSITY_CELL_M / mpp, 15);
}

function densityCells(overlay?: FciMapOverlay): FeatureCollection<Point, { weight: number; density: number }> {
  const points = overlay?.telemetry?.points_2d ?? [];
  const threshold = overlay?.densityThreshold && overlay.densityThreshold > 0 ? overlay.densityThreshold : 3.5;
  const sensitivity = overlay?.heatmapSensitivity && overlay.heatmapSensitivity > 0 ? overlay.heatmapSensitivity : 1;
  const cellPx = densityCellPx(overlay?.metersPerMapPixel);
  const cellArea = (cellPx * (overlay?.metersPerMapPixel || 0.35)) ** 2;
  const cells = new Map<string, { cx: number; cy: number; count: number }>();
  for (const point of points) {
    const cx = Math.floor(point.x / cellPx);
    const cy = Math.floor(point.y / cellPx);
    const key = `${cx}:${cy}`;
    const cell = cells.get(key);
    if (cell) cell.count += 1;
    else cells.set(key, { cx, cy, count: 1 });
  }
  return {
    type: "FeatureCollection",
    features: [...cells.values()].map(({ cx, cy, count }) => {
      const density = count / cellArea;
      return {
        type: "Feature",
        // Square root makes lower densities visible; the sensitivity multiplier
        // (visual only) shifts red below the alert threshold.
        properties: { weight: Math.min(sensitivity * Math.sqrt(density / threshold), 1.5), density },
        geometry: { type: "Point", coordinates: toCoordinates({ x: (cx + 0.5) * cellPx, y: (cy + 0.5) * cellPx }) }
      };
    })
  };
}

/** Heatmap radius: DENSITY_RADIUS_CELLS density cells, in screen pixels at the current zoom. */
function densityRadius(map: MapLibreMap, metersPerMapPixel?: number) {
  const cellPx = densityCellPx(metersPerMapPixel);
  const a = map.project(toCoordinates({ x: 0, y: 0 }) as [number, number]);
  const b = map.project(toCoordinates({ x: cellPx, y: 0 }) as [number, number]);
  return Math.max(4, Math.hypot(b.x - a.x, b.y - a.y) * DENSITY_RADIUS_CELLS);
}

/** Interactive public map rendered from the Festival Map Studio export. */
export default function FestivalMap({
  machineVision,
  onMapPointPick,
  baseMap = "street",
  heatmapOnly = false
}: {
  machineVision?: FciMapOverlay;
  onMapPointPick?: (point: MapPoint) => void;
  /** "official": the official PNG festival map with only the Machine Vision overlays, as in the FCI UI. */
  baseMap?: FestivalBaseMap;
  /** true: only the density heatmap, without person dots, cameras, coverage polygons or queues. */
  heatmapOnly?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const machineVisionRef = useRef(machineVision);
  machineVisionRef.current = machineVision;
  const mapPointPickRef = useRef(onMapPointPick);
  mapPointPickRef.current = onMapPointPick;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    let disposed = false;
    let cleanup: (() => void) | undefined;

    void (async () => {
      const maplibregl = await import("maplibre-gl");
      if (disposed) return;

      maplibregl.setWorkerUrl(new URL("/maplibre-gl-worker.mjs", window.location.href).href);

      const official = baseMap === "official";
      const map = new maplibregl.Map({
        container,
        bounds: projectBounds,
        maxBounds: official ? officialMaxBounds : projectBounds,
        fitBoundsOptions: official ? { padding: 12 } : { padding: 48, maxZoom: 16.5 },
        attributionControl: official ? false : { compact: true },
        style: official
          ? {
              version: 8,
              sources: {
                background: { type: "image", url: OFFICIAL_MAP_URL, coordinates: officialImageCoordinates }
              },
              layers: [
                { id: "map-fill", type: "background", paint: { "background-color": OFFICIAL_MAP_FILL } },
                { id: "map-background", type: "raster", source: "background", paint: { "raster-fade-duration": 0 } }
              ]
            }
          : {
              version: 8,
              sources: { background: backgroundSource },
              layers: [{
                id: "map-background",
                type: "raster",
                source: "background",
                paint: backgroundPaint
              }]
            }
      });
      mapRef.current = map;

      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      if (official) {
        // One click back to the whole official map in frame.
        map.addControl({
          onAdd: () => {
            const group = document.createElement("div");
            group.className = "maplibregl-ctrl maplibregl-ctrl-group";
            const button = document.createElement("button");
            button.type = "button";
            button.className = "map-fit-button";
            button.title = "Toată harta în cadru";
            button.setAttribute("aria-label", "Toată harta în cadru");
            button.textContent = "⤢";
            button.addEventListener("click", () => {
              userMoved = false;
              map.fitBounds(projectBounds, { padding: 12 });
            });
            group.append(button);
            return group;
          },
          onRemove: () => undefined
        }, "top-right");
      }
      map.addControl(new maplibregl.ScaleControl({ maxWidth: 100, unit: "metric" }));
      // Official map: keep the whole map framed when the panel is resized or a
      // hidden tab is shown again, until the user pans/zooms it themselves.
      let userMoved = false;
      let resizeObserver: ResizeObserver | null = null;
      if (official) {
        map.on("movestart", (event) => {
          if ((event as { originalEvent?: Event }).originalEvent) userMoved = true;
        });
        let lastSize = "";
        resizeObserver = new ResizeObserver(() => {
          const size = `${container.clientWidth}x${container.clientHeight}`;
          if (size === lastSize || !container.clientWidth || !container.clientHeight) return;
          lastSize = size;
          map.resize();
          if (!userMoved) map.fitBounds(projectBounds, { padding: 12, animate: false });
        });
        resizeObserver.observe(container);
      }

      map.on("click", (event) => {
        const pick = mapPointPickRef.current;
        if (!pick) return;
        const x = ((event.lngLat.lng - topLeft[1]) / (topRight[1] - topLeft[1])) * mapProject.meta.width_px;
        const y = ((event.lngLat.lat - topLeft[0]) / (bottomLeft[0] - topLeft[0])) * mapProject.meta.height_px;
        pick({ x, y });
      });

      map.on("load", () => {
        if (!official) addStudioLayers(map);

        const fci = fciFeatureCollections(machineVisionRef.current);
        map.addSource("fci-people", { type: "geojson", data: fci.people });
        map.addSource("fci-density", { type: "geojson", data: densityCells(machineVisionRef.current) });
        map.addLayer({
          id: "fci-heatmap",
          type: "heatmap",
          source: "fci-density",
          paint: {
            "heatmap-weight": ["get", "weight"],
            "heatmap-intensity": DENSITY_HEATMAP_INTENSITY,
            "heatmap-radius": densityRadius(map, machineVisionRef.current?.metersPerMapPixel),
            "heatmap-opacity": 0.7,
            "heatmap-color": DENSITY_HEATMAP_COLOR
          }
        });
        map.on("zoom", () => {
          map.setPaintProperty("fci-heatmap", "heatmap-radius", densityRadius(map, machineVisionRef.current?.metersPerMapPixel));
        });
        map.addLayer({
          id: "fci-person-points",
          type: "circle",
          source: "fci-people",
          paint: {
            "circle-radius": 3,
            "circle-color": "#f8fafc",
            "circle-stroke-color": "#0f172a",
            "circle-stroke-width": 1,
            "circle-opacity": 0.8
          }
        });
        map.addSource("fci-trajectories", { type: "geojson", data: fci.trajectories });
        map.addLayer({
          id: "fci-trajectory-lines",
          type: "line",
          source: "fci-trajectories",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: { "line-color": "#22d3ee", "line-width": 2.5, "line-opacity": 0.85 }
        });
        map.addSource("fci-directions", { type: "geojson", data: fci.directions });
        map.addLayer({
          id: "fci-direction-arrows",
          type: "symbol",
          source: "fci-directions",
          layout: {
            "text-field": "▲",
            "text-size": 12,
            "text-rotate": ["get", "bearing"],
            "text-rotation-alignment": "map",
            "text-allow-overlap": true
          },
          paint: { "text-color": "#22d3ee", "text-halo-color": "#0f172a", "text-halo-width": 1.5 }
        });
        map.addSource("fci-fov", { type: "geojson", data: fci.fov });
        map.addLayer({
          id: "fci-fov-fill",
          type: "fill",
          source: "fci-fov",
          paint: { "fill-color": "#38bdf8", "fill-opacity": 0.08 }
        });
        map.addLayer({
          id: "fci-fov-line",
          type: "line",
          source: "fci-fov",
          paint: { "line-color": "#38bdf8", "line-width": 2, "line-dasharray": [2, 1] }
        });
        map.addSource("fci-cameras", { type: "geojson", data: fci.cameras });
        map.addLayer({
          id: "fci-camera-points",
          type: "circle",
          source: "fci-cameras",
          paint: {
            "circle-radius": 7,
            "circle-color": "#38bdf8",
            "circle-stroke-color": "#0f172a",
            "circle-stroke-width": 2
          }
        });
        map.addLayer({
          id: "fci-camera-labels",
          type: "symbol",
          source: "fci-cameras",
          layout: { "text-field": ["get", "label"], "text-size": 10, "text-offset": [0, 1.2] },
          paint: { "text-color": "#e0f2fe", "text-halo-color": "#161614", "text-halo-width": 1 }
        });
        map.addSource("fci-queues", { type: "geojson", data: fci.queues });
        map.addLayer({
          id: "fci-queue-points",
          type: "circle",
          source: "fci-queues",
          paint: {
            "circle-radius": 8,
            "circle-color": "#f59e0b",
            "circle-stroke-color": "#fff7ed",
            "circle-stroke-width": 2
          }
        });
        map.addLayer({
          id: "fci-queue-labels",
          type: "symbol",
          source: "fci-queues",
          layout: { "text-field": ["get", "label"], "text-size": 10, "text-offset": [0, 1.4] },
          paint: { "text-color": "#fff7ed", "text-halo-color": "#161614", "text-halo-width": 1 }
        });
        map.addSource("fci-pressure", { type: "geojson", data: fci.pressure });
        map.addLayer({
          id: "fci-pressure-points",
          type: "circle",
          source: "fci-pressure",
          paint: {
            "circle-radius": 9,
            "circle-color": ["match", ["get", "level"], "HIGH", "#f43f5e", "#fbbf24"],
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 2
          }
        });
        map.addLayer({
          id: "fci-pressure-labels",
          type: "symbol",
          source: "fci-pressure",
          layout: { "text-field": ["get", "label"], "text-size": 10, "text-offset": [0, 1.5] },
          paint: { "text-color": "#fff", "text-halo-color": "#161614", "text-halo-width": 1.5 }
        });
        // Coverage polygon while it is being drawn (before "Salvează FOV").
        map.addSource("fci-pending", { type: "geojson", data: fci.pending });
        map.addLayer({
          id: "fci-pending-fill",
          type: "fill",
          source: "fci-pending",
          filter: ["==", ["geometry-type"], "Polygon"],
          paint: { "fill-color": "#fbbf24", "fill-opacity": 0.22 }
        });
        map.addLayer({
          id: "fci-pending-line",
          type: "line",
          source: "fci-pending",
          filter: ["==", ["geometry-type"], "LineString"],
          paint: { "line-color": "#fbbf24", "line-width": 2.5, "line-dasharray": [2, 1] }
        });
        map.addLayer({
          id: "fci-pending-points",
          type: "circle",
          source: "fci-pending",
          filter: ["==", ["geometry-type"], "Point"],
          paint: {
            "circle-radius": 6,
            "circle-color": "#fbbf24",
            "circle-stroke-color": "#161614",
            "circle-stroke-width": 2
          }
        });
        map.addLayer({
          id: "fci-pending-labels",
          type: "symbol",
          source: "fci-pending",
          filter: ["==", ["geometry-type"], "Point"],
          layout: { "text-field": ["get", "label"], "text-size": 11, "text-offset": [0, -1.3], "text-allow-overlap": true },
          paint: { "text-color": "#fde68a", "text-halo-color": "#161614", "text-halo-width": 1.5 }
        });
        // Landmark calibration markers, numbered like on the camera feed.
        map.addSource("fci-align", { type: "geojson", data: fci.align });
        map.addLayer({
          id: "fci-align-points",
          type: "circle",
          source: "fci-align",
          paint: {
            "circle-radius": 8,
            "circle-color": "rgba(34, 211, 238, 0.15)",
            "circle-stroke-color": "#22d3ee",
            "circle-stroke-width": 2.5
          }
        });
        map.addLayer({
          id: "fci-align-labels",
          type: "symbol",
          source: "fci-align",
          layout: { "text-field": ["get", "label"], "text-size": 12, "text-offset": [1.1, 0], "text-anchor": "left", "text-allow-overlap": true },
          paint: { "text-color": "#22d3ee", "text-halo-color": "#161614", "text-halo-width": 1.5 }
        });

        if (heatmapOnly) {
          for (const layer of map.getStyle().layers) {
            if (layer.id.startsWith("fci-") && layer.id !== "fci-heatmap") {
              map.setLayoutProperty(layer.id, "visibility", "none");
            }
          }
        }
      });

      // The official PNG already shows every stage, bar and gate.
      if (!official) mapProject.pois.forEach((poi) => {
        const style = poiStyles[poi.category];
        const marker = document.createElement("button");
        marker.type = "button";
        marker.className = "map-poi";
        marker.textContent = style.label;
        marker.style.backgroundColor = style.color;
        marker.title = poi.name;
        marker.setAttribute("aria-label", poi.name);

        const popupContent = document.createElement("div");
        const title = document.createElement("strong");
        title.textContent = poi.name;
        const description = document.createElement("span");
        description.textContent = poi.description;
        popupContent.append(title, description);
        if (poi.click_and_collect) {
          const pickup = document.createElement("span");
          pickup.textContent = "Click & Collect disponibil";
          popupContent.append(pickup);
        }
        if (poi.service_rate_per_min > 0) {
          const serviceRate = document.createElement("span");
          serviceRate.textContent = `Servire: ${poi.service_rate_per_min} persoane/min`;
          popupContent.append(serviceRate);
        }

        const popup = new maplibregl.Popup({ offset: 18, className: "map-popup" }).setDOMContent(popupContent);
        new maplibregl.Marker({ element: marker, anchor: "bottom" })
          .setLngLat(toCoordinates(poi))
          .setPopup(popup)
          .addTo(map);
      });

      cleanup = () => {
        resizeObserver?.disconnect();
        mapRef.current = null;
        map.remove();
      };
    })();

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, [baseMap, heatmapOnly]);

  useEffect(() => {
    // isStyleLoaded() is false while background tiles load (e.g. after a pan),
    // which would drop live updates; the FCI sources exist once "load" ran.
    const map = mapRef.current;
    if (!map) return;
    const data = fciFeatureCollections(machineVision);
    const people = map.getSource("fci-people") as GeoJSONSource | undefined;
    const trajectories = map.getSource("fci-trajectories") as GeoJSONSource | undefined;
    const directions = map.getSource("fci-directions") as GeoJSONSource | undefined;
    const pressure = map.getSource("fci-pressure") as GeoJSONSource | undefined;
    const cameras = map.getSource("fci-cameras") as GeoJSONSource | undefined;
    const fov = map.getSource("fci-fov") as GeoJSONSource | undefined;
    const queues = map.getSource("fci-queues") as GeoJSONSource | undefined;
    const align = map.getSource("fci-align") as GeoJSONSource | undefined;
    const pending = map.getSource("fci-pending") as GeoJSONSource | undefined;
    people?.setData(data.people);
    trajectories?.setData(data.trajectories);
    directions?.setData(data.directions);
    pressure?.setData(data.pressure);
    (map.getSource("fci-density") as GeoJSONSource | undefined)?.setData(densityCells(machineVision));
    if (map.getLayer("fci-heatmap")) {
      map.setPaintProperty("fci-heatmap", "heatmap-radius", densityRadius(map, machineVision?.metersPerMapPixel));
    }
    cameras?.setData(data.cameras);
    fov?.setData(data.fov);
    queues?.setData(data.queues);
    align?.setData(data.align);
    pending?.setData(data.pending);
  }, [machineVision]);

  return <div ref={containerRef} className="interactive-map-canvas" aria-label="Hartă interactivă a festivalului" />;
}
