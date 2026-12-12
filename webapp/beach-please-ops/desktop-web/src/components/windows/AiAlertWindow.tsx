"use client";

import React from "react";
import { AiCrowdAlert } from "@/types/festival";

interface AiAlertWindowProps {
  alert: AiCrowdAlert | null;
  onReanalyze: () => void;
}

export function AiAlertWindow({ alert, onReanalyze }: AiAlertWindowProps) {
  return (
    <section className="view-section" aria-label="Fereastra Analiză AI Aglomerație">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>6. ANALIZĂ AI AGLOMERAȚIE (LLM)</span>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            <span className="ops-badge-inverted">
              RISC: {alert?.riskLevel || "EVALUARE..."}
            </span>
            <button type="button" onClick={onReanalyze} className="btn btn-outline btn-xs">
              REANALIZEAZĂ ACUM ↻
            </button>
          </div>
        </div>

        <div
          id="llm-analysis-container"
          className="llm-slot-card"
          role="region"
          aria-label="Spațiu analiză AI aglomerație"
        >
          <span className="slot-id-badge" style={{ width: "fit-content" }}>
            #llm-analysis-container • SURSĂ: {alert?.triggerSource || "opencv-yolo"}
          </span>

          <div className="llm-placeholder-row">
            <span className="llm-placeholder-label">STARE ZONĂ:</span>
            <span id="llm-status-slot" className="llm-placeholder-value">
              {alert?.zoneStatus || "Se așteaptă conectarea modulului AI..."}
            </span>
          </div>

          <div className="llm-placeholder-row">
            <span className="llm-placeholder-label">
              RECOMANDĂRI PENTRU ECHIPA DE SECURITATE:
            </span>
            <span id="llm-advice-slot" className="llm-placeholder-value">
              {alert?.securityAdvice || "Aici vor fi afișate măsurile sugerate de AI."}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
