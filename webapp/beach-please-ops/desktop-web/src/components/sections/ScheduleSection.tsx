"use client";

import { useState } from "react";
import SectionHead from "@/components/ui/SectionHead";
import type { ScheduleCategory, ScheduleItem } from "@/lib/types";

type Filter = "all" | ScheduleCategory;

const FILTERS: Array<{ value: Filter; label: string }> = [
  { value: "all", label: "Toate" },
  { value: "main", label: "Scena Mare" },
  { value: "beach", label: "Pe Plajă" },
  { value: "night", label: "Noaptea" }
];

export default function ScheduleSection({ schedule }: { schedule: ScheduleItem[] }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const visible = filter === "all" ? schedule : schedule.filter((item) => item.category === filter);
  // Dacă selecția nu mai e în lista filtrată, se afișează primul moment (ca în varianta inițială).
  const selected = visible.find((item) => item.time === selectedKey) ?? visible[0] ?? schedule[0];

  return (
    <section id="sec-program" className="page-section">
      <SectionHead tag="02 // PROGRAMUL ZILEI" title="CE SE ÎNTÂMPLĂ PE SCENE" />

      <div className="schedule-layout">
        <div className="card">
          <div className="filter-bar" role="tablist" aria-label="Filtrează programul">
            {FILTERS.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                className={`filter-btn${filter === value ? " active" : ""}`}
                onClick={() => {
                  setFilter(value);
                  setSelectedKey(null);
                }}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="table-wrap">
            <table className="schedule-table">
              <thead>
                <tr>
                  <th>ORA</th>
                  <th>MOMENT</th>
                  <th>LOC</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((item) => (
                  <tr
                    key={item.time}
                    className={item === selected ? "selected-row" : undefined}
                    onClick={() => setSelectedKey(item.time)}
                  >
                    <td>
                      <strong className="text-secondary">{item.time}</strong>
                    </td>
                    <td>{item.title}</td>
                    <td>{item.place}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="schedule-aside">
          <article className="card card-secondary">
            <div className="card-header">
              <span>DETALII MOMENT</span>
              <span className="badge">{selected?.time}</span>
            </div>
            <h3 className="detail-title">{selected?.title}</h3>
            <p className="detail-desc">{selected?.desc}</p>
          </article>

          <article className="card card-note">
            <strong>SFAT DE SEARĂ</strong>
            <p>
              Ia un hanorac subțire pentru orele de după miezul nopții — briza mării se simte puternic aproape de apă.
            </p>
          </article>
        </div>
      </div>
    </section>
  );
}
