"use client";

import React from "react";
import { displayStart, toFestivalMinutes } from "@/components/features/smart-lineup/lineup";
import { ScheduleItem } from "@/types/festival";

const DELAY_STEPS = [5, 10, 15, 30];
const MAX_DELAY_MIN = 240;

interface ProgramWindowProps {
  schedule: ScheduleItem[];
  onChange: (updated: ScheduleItem[]) => void;
  onNotify: (msg: string) => void;
  /** Anunță întârzierea imediat, fără Publicare. */
  onDelay: (itemId: string, delayMin: number) => void;
}

export function ProgramWindow({ schedule, onChange, onNotify, onDelay }: ProgramWindowProps) {
  const updateField = (idx: number, field: keyof ScheduleItem, value: string | number) => {
    const next = schedule.map((item, i) =>
      i === idx ? { ...item, [field]: value } : item
    );
    onChange(next);
  };

  const addProgram = () => {
    onChange([
      ...schedule,
      {
        // randomUUID lipsește pe http în afara localhost.
        id: crypto.randomUUID?.() ?? `moment-${Date.now()}`,
        durationMin: 60,
        delayMin: 0,
        time: "22:00",
        title: "Concert Nou",
        place: "Main Stage",
        category: "main",
        desc: "Detalii moment.",
      },
    ]);
    onNotify("Moment nou adăugat în program.");
  };

  const deleteProgram = (idx: number) => {
    onChange(schedule.filter((_, i) => i !== idx));
  };

  return (
    <section className="view-section" aria-label="Fereastra Programul Concertelor">
      <div className="panel-box panel-box--full">
        <div className="panel-header">
          <span>1. PROGRAMUL CONCERTELOR</span>
          <button type="button" onClick={addProgram} className="btn btn-solid btn-xs">
            + ADAUGĂ MOMENT
          </button>
        </div>

        <div className="panel-scroll-body">
          {schedule.map((item, idx) => (
            <div key={item.id || idx} className="compact-item-card">
              <div className="compact-item-head">
                <span>
                  #{idx + 1} • {item.title}
                </span>
                <button
                  type="button"
                  className="btn btn-outline btn-xs"
                  onClick={() => deleteProgram(idx)}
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
                    aria-invalid={toFestivalMinutes(item.time) === null}
                    onChange={(e) => updateField(idx, "time", e.target.value)}
                  />
                  {toFestivalMinutes(item.time) === null && (
                    <span className="field-label-sm" role="alert">
                      Format HH:MM
                    </span>
                  )}
                </div>
                <div className="field-stack">
                  <label className="field-label-sm">Concert / Moment</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={item.title}
                    onChange={(e) => updateField(idx, "title", e.target.value)}
                  />
                </div>
              </div>

              <div className="fields-row-equal">
                <div className="field-stack">
                  <label className="field-label-sm">Scena</label>
                  <input
                    type="text"
                    className="input-fit"
                    value={item.place}
                    onChange={(e) => updateField(idx, "place", e.target.value)}
                  />
                </div>
                <div className="field-stack">
                  <label className="field-label-sm">Categorie</label>
                  <select
                    className="select-fit"
                    value={item.category}
                    onChange={(e) =>
                      updateField(idx, "category", e.target.value as ScheduleItem["category"])
                    }
                  >
                    <option value="main">Scena Mare</option>
                    <option value="beach">Pe Plajă</option>
                    <option value="night">Noaptea</option>
                  </select>
                </div>
              </div>

              <div className="field-stack">
                <label className="field-label-sm">Durată (min)</label>
                <input
                  type="number"
                  min={5}
                  max={600}
                  step={5}
                  className="input-fit"
                  value={item.durationMin ?? 60}
                  onChange={(e) => updateField(idx, "durationMin", Math.round(Number(e.target.value)))}
                  onBlur={() =>
                    updateField(idx, "durationMin", Math.min(600, Math.max(5, item.durationMin)))
                  }
                />
              </div>

              {item.id && (
              <div className="field-stack">
                <span className="field-label-sm">Întârziere (se anunță imediat)</span>
                {item.delayMin > 0 && (
                  <span className="slot-id-badge">
                    {item.time} → {displayStart(item)} (+{item.delayMin} min)
                  </span>
                )}
                <div className="heatmap-presets">
                  {DELAY_STEPS.map((step) => (
                    <button
                      key={step}
                      type="button"
                      className="btn btn-outline btn-xs"
                      disabled={item.delayMin >= MAX_DELAY_MIN}
                      onClick={() => onDelay(item.id, Math.min(MAX_DELAY_MIN, item.delayMin + step))}
                    >
                      +{step}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="btn btn-outline btn-xs"
                    disabled={item.delayMin === 0}
                    onClick={() => onDelay(item.id, 0)}
                  >
                    Reset
                  </button>
                </div>
              </div>
              )}

              <div className="field-stack">
                <label className="field-label-sm">Descriere</label>
                <input
                  type="text"
                  className="input-fit"
                  value={item.desc}
                  onChange={(e) => updateField(idx, "desc", e.target.value)}
                />
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
