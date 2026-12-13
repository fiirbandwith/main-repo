"use client";

import React from "react";
import { ScheduleItem } from "@/types/festival";

interface ProgramWindowProps {
  schedule: ScheduleItem[];
  onChange: (updated: ScheduleItem[]) => void;
  onNotify: (msg: string) => void;
}

export function ProgramWindow({ schedule, onChange, onNotify }: ProgramWindowProps) {
  const updateField = (idx: number, field: keyof ScheduleItem, value: string) => {
    const next = schedule.map((item, i) =>
      i === idx ? { ...item, [field]: value } : item
    );
    onChange(next);
  };

  const addProgram = () => {
    onChange([
      ...schedule,
      {
        id: crypto.randomUUID(),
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
            <div key={idx} className="compact-item-card">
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
                    onChange={(e) => updateField(idx, "time", e.target.value)}
                  />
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
