"use client";

import React, { useMemo, useState } from "react";
import { HeatmapZone } from "@/types/festival";
import FestivalMap from "@/components/map/FestivalMap";
import {
  FCI_CONNECTION_LABELS,
  useFciTelemetry,
} from "@/components/features/machine-vision/useFciTelemetry";
import DensityThresholdSlider from "@/components/features/machine-vision/DensityThresholdSlider";
import { useHeatmapSensitivity } from "@/components/features/machine-vision/useHeatmapSensitivity";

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
  const [selectedZoneId, setSelectedZoneId] = useState("main-stage");
  // Live crowd positions from the optional Machine Vision (FCI) service; the
  // map still renders (zones, paths, POIs) when that service is offline.
  const { cameras, telemetry, settings, connection, saveDensityThreshold } = useFciTelemetry();
  const [thresholdError, setThresholdError] = useState<string | null>(null);
  const densityThreshold = settings?.density_threshold;
  const metersPerMapPixel = settings?.meters_per_map_pixel;
  const [heatmapSensitivity] = useHeatmapSensitivity();
  const machineVision = useMemo(
    () => ({ telemetry, cameras, densityThreshold, metersPerMapPixel, heatmapSensitivity }),
    [telemetry, cameras, densityThreshold, metersPerMapPixel, heatmapSensitivity]
  );

  const sortedZones = [...zones].sort((a, b) => b.density - a.density);
  const peakZone = sortedZones[0];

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
      </div>

      <div className="heatmap-layout">
        <div className="panel-box">
          <div className="panel-header">
            <span>HARTĂ OPERAȚIONALĂ</span>
            {peakZone && (
              <span className="ops-badge-inverted">
                MAXIM: {peakZone.name.toUpperCase()} ({peakZone.density}%)
              </span>
            )}
          </div>

          <div
            className="map-canvas-frame heatmap-live-map"
            aria-label="Harta 2D a festivalului cu heatmap-ul machine vision"
          >
            <FestivalMap baseMap="official" heatmapOnly machineVision={machineVision} />
          </div>

          <div className="heatmap-legend">
            <span>
              Machine vision: {FCI_CONNECTION_LABELS[connection]}
              {connection === "live" && telemetry
                ? ` · ${telemetry.total_people_in_bounds} persoane detectate · max ${telemetry.max_density_sqm.toFixed(2)} pers/m²`
                : ""}
            </span>
            <span>Heatmap-ul vine din camerele FCI. Densitățile pe zone sunt în lista alăturată.</span>
          </div>
          {settings && (
            <DensityThresholdSlider
              value={settings.density_threshold}
              maxDensity={connection === "live" ? telemetry?.max_density_sqm : null}
              onCommit={(value) => {
                setThresholdError(null);
                void saveDensityThreshold(value).catch((reason: unknown) =>
                  setThresholdError(reason instanceof Error ? reason.message : "Nu s-a putut salva pragul de densitate.")
                );
              }}
            />
          )}
          {thresholdError && <p className="fci-density-threshold-error" role="alert">{thresholdError}</p>}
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
