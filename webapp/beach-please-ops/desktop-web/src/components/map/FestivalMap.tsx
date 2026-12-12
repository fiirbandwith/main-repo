"use client";

import { useEffect, useRef } from "react";
import type { FeatureCollection, LineString, Point, Polygon } from "geojson";
import type { GeoJSONSource, Map as MapLibreMap } from "maplibre-gl";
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
  return { people, cameras, fov, queues };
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

/** Interactive public map rendered from the Festival Map Studio export. */
export default function FestivalMap({
  machineVision,
  onMapPointPick
}: {
  machineVision?: FciMapOverlay;
  onMapPointPick?: (point: MapPoint) => void;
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

      const map = new maplibregl.Map({
        container,
        bounds: projectBounds,
        maxBounds: projectBounds,
        fitBoundsOptions: { padding: 48, maxZoom: 16.5 },
        attributionControl: { compact: true },
        style: {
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
      map.addControl(new maplibregl.ScaleControl({ maxWidth: 100, unit: "metric" }));
      map.on("click", (event) => {
        const pick = mapPointPickRef.current;
        if (!pick) return;
        const x = ((event.lngLat.lng - topLeft[1]) / (topRight[1] - topLeft[1])) * mapProject.meta.width_px;
        const y = ((event.lngLat.lat - topLeft[0]) / (bottomLeft[0] - topLeft[0])) * mapProject.meta.height_px;
        pick({ x, y });
      });

      map.on("load", () => {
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

        const fci = fciFeatureCollections(machineVisionRef.current);
        map.addSource("fci-people", { type: "geojson", data: fci.people });
        map.addLayer({
          id: "fci-heatmap",
          type: "heatmap",
          source: "fci-people",
          paint: {
            "heatmap-weight": ["get", "weight"],
            "heatmap-intensity": 0.8,
            "heatmap-radius": 24,
            "heatmap-opacity": 0.65,
            "heatmap-color": ["interpolate", ["linear"], ["heatmap-density"], 0, "rgba(56,189,248,0)", 0.25, "#38bdf8", 0.5, "#34d399", 0.75, "#fbbf24", 1, "#f43f5e"]
          }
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

      });

      mapProject.pois.forEach((poi) => {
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
        mapRef.current = null;
        map.remove();
      };
    })();

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const data = fciFeatureCollections(machineVision);
    const people = map.getSource("fci-people") as GeoJSONSource | undefined;
    const cameras = map.getSource("fci-cameras") as GeoJSONSource | undefined;
    const fov = map.getSource("fci-fov") as GeoJSONSource | undefined;
    const queues = map.getSource("fci-queues") as GeoJSONSource | undefined;
    people?.setData(data.people);
    cameras?.setData(data.cameras);
    fov?.setData(data.fov);
    queues?.setData(data.queues);
  }, [machineVision]);

  return <div ref={containerRef} className="interactive-map-canvas" aria-label="Hartă interactivă a festivalului" />;
}
