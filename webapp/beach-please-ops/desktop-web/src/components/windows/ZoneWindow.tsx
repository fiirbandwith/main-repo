"use client";

import React from "react";
import { ZoneDetail } from "@/types/festival";

interface ZoneWindowProps {
  zones: ZoneDetail[];
  onChange: (updated: ZoneDetail[]) => void;
}

export function ZoneWindow({ zones, onChange }: ZoneWindowProps) {
  const updateZone = (idx: number, field: "name" | "desc", value: string) => {
    onChange(zones.map((z, i) => (i === idx ? { ...z, [field]: value } : z)));
  };

  const updateItems = (idx: number, rawLines: string) => {
    const items = rawLines
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    onChange(zones.map((z, i) => (i === idx ? { ...z, items } : z)));
  };

  return (
    <section className="view-section" aria-label="Fereastra Zonele Festivalului">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>3. ZONELE FESTIVALULUI</span>
          <span>{zones.length} ZONE</span>
        </div>

        <div className="panel-scroll-body">
          {zones.map((zone, idx) => (
            <div key={zone.code} className="compact-item-card">
              <div className="compact-item-head">
                <span>
                  {zone.code} — {zone.name}
                </span>
              </div>

              <div className="fields-row-equal">
                <div className="field-stack">
                  <label className="field-label-sm">Nume zonă</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={zone.name}
                    onChange={(e) => updateZone(idx, "name", e.target.value)}
                  />
                </div>
                <div className="field-stack">
                  <label className="field-label-sm">Descriere scurtă</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={zone.desc}
                    onChange={(e) => updateZone(idx, "desc", e.target.value)}
                  />
                </div>
              </div>

              <div className="field-stack">
                <label className="field-label-sm">Facilități (câte una pe rând)</label>
                <textarea
                  className="textarea-fit"
                  value={(zone.items || []).join("\n")}
                  onChange={(e) => updateItems(idx, e.target.value)}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
