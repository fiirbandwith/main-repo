"use client";

import { useState } from "react";
import { displayStart } from "@/components/features/smart-lineup/lineup";
import SectionHead from "@/components/ui/SectionHead";
import type { ScheduleCategory, ScheduleItem } from "@/lib/types";

type Filter = "all" | ScheduleCategory;

const FILTERS: Array<{ value: Filter; label: string }> = [
  { value: "all", label: "Toate" },
  { value: "main", label: "Scena Mare" },
  { value: "beach", label: "Pe Plajă" },
  { value: "night", label: "Noaptea" }
];

interface Props {
  schedule: ScheduleItem[];
  favorites: string[];
  onToggleFavorite: (id: string) => void;
}

export default function ScheduleSection({ schedule, favorites, onToggleFavorite }: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const visible = filter === "all" ? schedule : schedule.filter((item) => item.category === filter);
  // Dacă selecția nu mai e în lista filtrată, se afișează primul moment (ca în varianta inițială).
  const selected = visible.find((item) => item.id === selectedKey) ?? visible[0] ?? schedule[0];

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
                  <th aria-label="Favorit" />
                  <th>ORA</th>
                  <th>MOMENT</th>
                  <th>LOC</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((item) => (
                  <tr
                    key={item.id}
                    className={item === selected ? "selected-row" : undefined}
                    onClick={() => setSelectedKey(item.id)}
                  >
                    <td>
                      <button
                        type="button"
                        className="star-btn"
                        aria-pressed={favorites.includes(item.id)}
                        aria-label={`Adaugă ${item.title} în line-up-ul meu`}
                        onClick={(event) => {
                          event.stopPropagation();
                          onToggleFavorite(item.id);
                        }}
                      >
                        {favorites.includes(item.id) ? "★" : "☆"}
                      </button>
                    </td>
                    <td>
                      <strong className="text-secondary">{displayStart(item)}</strong>
                      {item.delayMin > 0 && (
                        <>
                          {" "}
                          <s>{item.time}</s> <span className="badge">+{item.delayMin} min</span>
                        </>
                      )}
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
              <span className="badge">{selected && displayStart(selected)}</span>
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
