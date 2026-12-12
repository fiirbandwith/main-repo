"use client";

import React from "react";
import { HighlightItem } from "@/types/festival";

interface RepereWindowProps {
  highlights: HighlightItem[];
  onChange: (updated: HighlightItem[]) => void;
  onNotify: (msg: string) => void;
}

export function RepereWindow({ highlights, onChange, onNotify }: RepereWindowProps) {
  const updateField = (idx: number, field: keyof HighlightItem, value: string) => {
    onChange(
      highlights.map((item, i) => (i === idx ? { ...item, [field]: value } : item))
    );
  };

  const addReper = () => {
    onChange([...highlights, { time: "21:30", text: "Anunț nou pentru participanți" }]);
    onNotify("Reper nou adăugat.");
  };

  const deleteReper = (idx: number) => {
    onChange(highlights.filter((_, i) => i !== idx));
  };

  return (
    <section className="view-section" aria-label="Fereastra Reperele Zilei">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>2. REPERELE ZILEI</span>
          <button type="button" onClick={addReper} className="btn btn-solid btn-xs">
            + ADAUGĂ REPER
          </button>
        </div>

        <div className="panel-scroll-body">
          {highlights.map((item, idx) => (
            <div key={idx} className="compact-item-card">
              <div className="compact-item-head">
                <span>Reper #{idx + 1}</span>
                <button
                  type="button"
                  className="btn btn-outline btn-xs"
                  onClick={() => deleteReper(idx)}
                >
                  Șterge
                </button>
              </div>

              <div className="fields-row-2">
                <div className="field-stack">
                  <label className="field-label-sm">Ora</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={item.time}
                    onChange={(e) => updateField(idx, "time", e.target.value)}
                  />
                </div>
                <div className="field-stack">
                  <label className="field-label-sm">Mesaj</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={item.text}
                    onChange={(e) => updateField(idx, "text", e.target.value)}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
