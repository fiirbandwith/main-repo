"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import { HeatmapZone } from "@/types/festival";

interface HeatmapWindowProps {
  zones: HeatmapZone[];
  onApplyPreset: (preset: "concert" | "apus" | "pauza") => void;
  onUpdateZoneDensity: (zoneId: string, density: number) => void;
}

export function HeatmapWindow({
  zones,
  onApplyPreset,
  onUpdateZoneDensity,
}: HeatmapWindowProps) {
  const [activePreset, setActivePreset] = useState<"concert" | "apus" | "pauza">("concert");
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [selectedZoneId, setSelectedZoneId] = useState("main-stage");
  const [mapMode, setMapMode] = useState<"maplibre" | "tactical">("maplibre");

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<maplibregl.Map | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const sortedZones = [...zones].sort((a, b) => b.density - a.density);
  const peakZone = sortedZones[0];

  // 1. Inițializare MapLibre GL JS (centrat pe Costinești [28.6368, 43.9475])
  useEffect(() => {
    if (mapMode !== "maplibre" || !mapContainerRef.current) return;

    let map: maplibregl.Map | null = null;
    try {
      map = new maplibregl.Map({
        container: mapContainerRef.current,
        center: [28.6368, 43.9476],
        zoom: 15.6,
        pitch: 24,
        attributionControl: false,
        style: {
          version: 8,
          sources: {
            "osm-dark": {
              type: "raster",
              tiles: ["https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png"],
              tileSize: 256,
            },
          },
          layers: [
            {
              id: "bg-layer",
              type: "background",
              paint: { "background-color": "#161614" },
            },
            {
              id: "osm-tiles",
              type: "raster",
              source: "osm-dark",
              paint: {
                "raster-opacity": 0.42,
                "raster-saturation": -0.85,
              },
            },
          ],
        },
      });

      map.on("load", () => {
        if (!map) return;

        // Perimetrul festivalului în Costinești
        map.addSource("festival-perimeter", {
          type: "geojson",
          data: {
            type: "Feature",
            properties: {},
            geometry: {
              type: "Polygon",
              coordinates: [
                [
                  [28.6342, 43.9502],
                  [28.6394, 43.9498],
                  [28.6391, 43.9453],
                  [28.6345, 43.9456],
                  [28.6342, 43.9502],
                ],
              ],
            },
          },
        });

        map.addLayer({
          id: "perimeter-outline",
          type: "line",
          source: "festival-perimeter",
          paint: {
            "line-color": "#bfb9a5",
            "line-width": 2.5,
            "line-dasharray": [3, 2],
          },
        });

        map.addSource("crowd-zones", {
          type: "geojson",
          data: {
            type: "FeatureCollection",
            features: zones.map((z) => ({
              type: "Feature",
              properties: {
                id: z.id,
                name: z.name,
                density: z.density,
                label: `${z.name} (${z.density}%)`,
              },
              geometry: {
                type: "Point",
                coordinates: [z.lng, z.lat],
              },
            })),
          },
        });

        map.addLayer({
          id: "crowd-heat-circles",
          type: "circle",
          source: "crowd-zones",
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["get", "density"],
              0,
              22,
              100,
              68,
            ],
            "circle-color": "#a69f86",
            "circle-opacity": [
              "interpolate",
              ["linear"],
              ["get", "density"],
              0,
              0.18,
              100,
              0.68,
            ],
            "circle-stroke-width": 2,
            "circle-stroke-color": "#bfb9a5",
          },
        });

        map.on("click", "crowd-heat-circles", (e) => {
          const feature = e.features?.[0];
          const zid = feature?.properties?.id;
          if (zid) setSelectedZoneId(String(zid));
        });
      });

      mapInstanceRef.current = map;
    } catch {
      setMapMode("tactical");
    }

    return () => {
      map?.remove();
      mapInstanceRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mapMode]);

  // Actualizare sursă GeoJSON MapLibre când se schimbă densitățile sau vizibilitatea
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map || !map.isStyleLoaded()) return;

    const src = map.getSource("crowd-zones") as maplibregl.GeoJSONSource | undefined;
    if (src) {
      src.setData({
        type: "FeatureCollection",
        features: zones.map((z) => ({
          type: "Feature",
          properties: {
            id: z.id,
            name: z.name,
            density: z.density,
            label: `${z.name} (${z.density}%)`,
          },
          geometry: {
            type: "Point",
            coordinates: [z.lng, z.lat],
          },
        })),
      });
    }

    if (map.getLayer("crowd-heat-circles")) {
      map.setLayoutProperty(
        "crowd-heat-circles",
        "visibility",
        heatmapVisible ? "visible" : "none"
      );
    }
  }, [zones, heatmapVisible]);

  // 2. Canvas Tactic (identic cu index.html pentru modul offline / schiță arhitecturală)
  const drawTacticalCanvas = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.floor(rect.width * dpr);
    canvas.height = Math.floor(rect.height * dpr);

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const w = rect.width;
    const h = rect.height;
    const fg = "#bfb9a5";
    const accent = "#a69f86";
    const surface = "#22221f";
    const bg = "#161614";

    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    ctx.strokeStyle = "rgba(191, 185, 165, 0.1)";
    ctx.lineWidth = 1;
    for (let x = 34; x < w; x += 34) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
    for (let y = 34; y < h; y += 34) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    const shoreX = w * 0.84;
    ctx.fillStyle = "rgba(191, 185, 165, 0.06)";
    ctx.fillRect(shoreX, 0, w - shoreX, h);

    ctx.strokeStyle = fg;
    ctx.lineWidth = 2.5;
    ctx.setLineDash([8, 6]);
    ctx.beginPath();
    ctx.moveTo(shoreX, 0);
    ctx.lineTo(shoreX, h);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.save();
    ctx.translate(shoreX + (w - shoreX) * 0.5, h * 0.5);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = fg;
    ctx.font = "700 13px 'Chakra Petch', sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("MAREA NEAGRĂ — ȚĂRM", 0, 4);
    ctx.restore();

    ctx.strokeStyle = "rgba(191, 185, 165, 0.55)";
    ctx.lineWidth = 2;
    ctx.strokeRect(w * 0.07, h * 0.08, w * 0.74, h * 0.84);

    if (heatmapVisible) {
      zones.forEach((zone) => {
        const cx = zone.x * w;
        const cy = zone.y * h;
        const intensity = zone.density / 100;
        const maxRadius = Math.min(w, h) * (0.14 + intensity * 0.18);

        const grad = ctx.createRadialGradient(cx, cy, 4, cx, cy, maxRadius);
        grad.addColorStop(0, `rgba(166, 159, 134, ${0.22 + intensity * 0.5})`);
        grad.addColorStop(0.5, `rgba(166, 159, 134, ${0.08 + intensity * 0.26})`);
        grad.addColorStop(1, "rgba(166, 159, 134, 0)");

        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy, maxRadius, 0, Math.PI * 2);
        ctx.fill();
      });
    }

    zones.forEach((zone) => {
      const cx = zone.x * w;
      const cy = zone.y * h;
      const isSelected = zone.id === selectedZoneId;
      const isHot = zone.density >= 75;
      const label = `${zone.name} (${zone.density}%)`;
      ctx.font = "700 12px 'Chakra Petch', sans-serif";
      const boxW = ctx.measureText(label).width + 18;
      const boxH = 28;
      const boxX = Math.max(10, Math.min(shoreX - boxW - 8, cx - boxW / 2));
      const boxY = Math.max(10, Math.min(h - boxH - 10, cy - boxH / 2));

      ctx.fillStyle = isHot || isSelected ? accent : surface;
      ctx.fillRect(boxX, boxY, boxW, boxH);
      ctx.strokeStyle = fg;
      ctx.lineWidth = isSelected ? 3 : 2;
      ctx.strokeRect(boxX, boxY, boxW, boxH);
      ctx.fillStyle = isHot || isSelected ? bg : fg;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, boxX + boxW / 2, boxY + boxH / 2 + 1);
    });
  }, [zones, heatmapVisible, selectedZoneId]);

  useEffect(() => {
    if (mapMode === "tactical") {
      drawTacticalCanvas();
    }
  }, [mapMode, drawTacticalCanvas]);

  return (
    <section className="view-section" aria-label="Fereastra Hartă și Heatmap">
      <div className="heatmap-toolbar">
        <div className="heatmap-presets" role="group" aria-label="Alege momentul serii">
          {(
            [
              { id: "concert", label: "Concert Principal" },
              { id: "apus", label: "Apus pe Plajă" },
              { id: "pauza", label: "Pauză & Mâncare" },
            ] as const
          ).map((p) => (
            <button
              key={p.id}
              type="button"
              className={`btn btn-outline btn-xs ${activePreset === p.id ? "active" : ""}`}
              onClick={() => {
                setActivePreset(p.id);
                onApplyPreset(p.id);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-outline btn-xs"
            onClick={() => setMapMode(mapMode === "maplibre" ? "tactical" : "maplibre")}
          >
            {mapMode === "maplibre" ? "MOD SCHIȚĂ TACTICĂ" : "MOD MAPLIBRE GIS"}
          </button>

          <button
            type="button"
            className={`btn btn-xs ${heatmapVisible ? "btn-solid" : "btn-outline"}`}
            onClick={() => setHeatmapVisible((v) => !v)}
          >
            {heatmapVisible ? "HEATMAP PORNIT ✓" : "HEATMAP OPRIT"}
          </button>
        </div>
      </div>

      <div className="heatmap-layout">
        <div className="panel-box">
          <div className="panel-header">
            <span>HARTĂ PERIMETRU (COSTINEȘTI • {mapMode.toUpperCase()})</span>
            {peakZone && (
              <span className="ops-badge-inverted">
                MAXIM: {peakZone.name.toUpperCase()} ({peakZone.density}%)
              </span>
            )}
          </div>

          <div className="map-canvas-frame">
            {mapMode === "maplibre" ? (
              <div ref={mapContainerRef} style={{ width: "100%", height: "100%" }} />
            ) : (
              <canvas
                ref={canvasRef}
                style={{ width: "100%", height: "100%", display: "block", cursor: "pointer" }}
              />
            )}
          </div>

          <div className="heatmap-legend">
            <div className="legend-items">
              <span className="legend-item">
                <span className="legend-dot-high" aria-hidden="true" />
                <span>Peste 75%</span>
              </span>
              <span className="legend-item">
                <span className="legend-dot-mid" aria-hidden="true" />
                <span>45% – 75%</span>
              </span>
              <span className="legend-item">
                <span className="legend-dot-low" aria-hidden="true" />
                <span>Sub 45%</span>
              </span>
            </div>
            <span>MapLibre GL + Sincronizare WebSocket</span>
          </div>
        </div>

        <div className="panel-box">
          <div className="panel-header">
            <span>UNDE SUNT CEI MAI MULȚI OAMENI</span>
            <span>LIVE</span>
          </div>

          <div className="density-list">
            {sortedZones.map((zone, rank) => {
              const isHot = zone.density >= 75;
              const isSelected = zone.id === selectedZoneId;
              const statusText = isHot
                ? "RIDICAT"
                : zone.density >= 45
                ? "MEDIU"
                : "LEJER";

              return (
                <div
                  key={zone.id}
                  className={`density-card ${isSelected ? "selected" : ""}`}
                  onClick={() => setSelectedZoneId(zone.id)}
                >
                  <div className="density-card-top">
                    <span className="density-zone-name">
                      #{rank + 1} {zone.name}
                    </span>
                    <span className={`density-pill ${isHot ? "hot" : ""}`}>
                      {zone.density}% • {statusText}
                    </span>
                  </div>

                  <div className="density-bar-track" aria-hidden="true">
                    <div
                      className="density-bar-fill"
                      style={{ width: `${zone.density}%` }}
                    />
                  </div>

                  <div className="density-controls">
                    <span className="density-note">{zone.exitNote}</span>
                    <input
                      aria-label={`Densitate ${zone.name}`}
                      type="range"
                      min={5}
                      max={100}
                      value={zone.density}
                      className="density-slider"
                      onChange={(e) => {
                        setSelectedZoneId(zone.id);
                        onUpdateZoneDensity(zone.id, Number(e.target.value));
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
