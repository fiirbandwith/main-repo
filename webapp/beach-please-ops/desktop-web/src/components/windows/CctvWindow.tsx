"use client";

import React, { useEffect, useState } from "react";
import { opsApi } from "@/lib/api";
import { CameraDetectionResult, CameraInfo } from "@/types/festival";

interface CctvWindowProps {
  cameras: CameraInfo[];
  latestDetection: CameraDetectionResult | null;
  onApplyDensityFromVision: (zoneId: string, density: number) => void;
}

export function CctvWindow({
  cameras,
  latestDetection,
  onApplyDensityFromVision,
}: CctvWindowProps) {
  const [selectedCamId, setSelectedCamId] = useState<string>("cam-1");
  const [frameTick, setFrameTick] = useState<number>(() => Date.now());
  const [camDetection, setCamDetection] = useState<CameraDetectionResult | null>(null);

  const activeCamera =
    cameras.find((c) => c.id === selectedCamId) ||
    cameras[0] || {
      id: "cam-1",
      name: "CAMERA 1: SCENA PRINCIPALĂ",
      shortLabel: "Cam 1 — Scenă",
      zoneId: "main-stage",
      source: "synthetic://main-stage",
      maxCapacity: 250,
    };

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const det = await opsApi.getCameraDetection(activeCamera.id);
        if (active) {
          setCamDetection(det);
          setFrameTick(Date.now());
        }
      } catch {
        // Backend offline fallback
      }
    };
    poll();
    const interval = setInterval(poll, 2200);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [activeCamera.id]);

  useEffect(() => {
    if (latestDetection && latestDetection.cameraId === activeCamera.id) {
      setCamDetection(latestDetection);
    }
  }, [latestDetection, activeCamera.id]);

  return (
    <section className="view-section" aria-label="Fereastra Camere Video CCTV">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>5. FLUX CAMERE VIDEO (CCTV + OPENCV &amp; YOLO)</span>
          <span className="ops-badge-inverted">{activeCamera.name}</span>
        </div>

        <div className="camera-buttons-grid">
          {cameras.map((cam) => {
            const isActive = cam.id === activeCamera.id;
            return (
              <button
                key={cam.id}
                type="button"
                className={`cam-btn ${isActive ? "active" : ""}`}
                onClick={() => setSelectedCamId(cam.id)}
              >
                <span>{cam.shortLabel}</span>
                <span>{isActive ? "●" : "○"}</span>
              </button>
            );
          })}
        </div>

        <div
          id="cctv-stream-container"
          className="integration-slot"
          role="region"
          aria-label="Spațiu flux video CCTV"
        >
          <div
            style={{
              width: "100%",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "0.5rem",
            }}
          >
            <span className="slot-id-badge">
              #cctv-stream-container • {camDetection?.detectorBackend || "OpenCV + YOLO"}
            </span>

            {camDetection && (
              <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                <span className="slot-id-badge">
                  PERSOANE: {camDetection.personCount} • DENSITATE:{" "}
                  {camDetection.estimatedDensity}%
                </span>
                <button
                  type="button"
                  className="btn btn-solid btn-xs"
                  onClick={() =>
                    onApplyDensityFromVision(
                      camDetection.zoneId,
                      camDetection.estimatedDensity
                    )
                  }
                >
                  SINCRONIZEAZĂ ÎN HEATMAP ↑
                </button>
              </div>
            )}
          </div>

          <div
            style={{
              position: "relative",
              width: "100%",
              maxWidth: "820px",
              flex: 1,
              minHeight: "220px",
              border: "2px solid var(--c-line)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              overflow: "hidden",
            }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={opsApi.getCameraFrameUrl(activeCamera.id, frameTick)}
              alt={`Flux live ${activeCamera.name}`}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "contain",
                display: "block",
              }}
            />
          </div>
        </div>
      </div>
    </section>
  );
}
