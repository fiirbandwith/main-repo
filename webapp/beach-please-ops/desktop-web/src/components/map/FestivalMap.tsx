"use client";

import { useEffect, useRef } from "react";
import type { FeatureCollection, LineString, Polygon } from "geojson";
import mapProject from "../../../../festival_map_studio_project.json";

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
export default function FestivalMap() {
  const containerRef = useRef<HTMLDivElement>(null);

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

      map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      map.addControl(new maplibregl.ScaleControl({ maxWidth: 100, unit: "metric" }));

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

      cleanup = () => map.remove();
    })();

    return () => {
      disposed = true;
      cleanup?.();
    };
  }, []);

  return <div ref={containerRef} className="interactive-map-canvas" aria-label="Hartă interactivă a festivalului" />;
}
