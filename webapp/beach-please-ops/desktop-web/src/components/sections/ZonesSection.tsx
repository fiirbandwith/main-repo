"use client";

import { useState } from "react";
import NavButton from "@/components/ui/NavButton";
import SectionHead from "@/components/ui/SectionHead";
import type { Zone } from "@/lib/types";

export default function ZonesSection({ zones }: { zones: Zone[] }) {
  const [open, setOpen] = useState<Set<number>>(new Set());

  const toggle = (index: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });

  return (
    <section id="sec-zone" className="page-section">
      <SectionHead tag="04 // ZONELE DIN FESTIVAL" title="UNDE NE VEDEM" />

      <div className="zones-grid">
        {zones.map((zone, index) => {
          const isOpen = open.has(index);
          const panelId = `zone-panel-${index}`;
          const triggerId = `zone-trigger-${index}`;

          return (
            <article key={zone.code} className={`card zone-card${isOpen ? " is-open" : ""}`}>
              <button
                type="button"
                id={triggerId}
                className="zone-accordion-trigger"
                aria-expanded={isOpen}
                aria-controls={panelId}
                onClick={() => toggle(index)}
              >
                <div className="zone-meta">
                  <span>{zone.code}</span>
                  <span>{zone.tag}</span>
                </div>
                <div className="zone-header-row">
                  <h3>{zone.name}</h3>
                  <span className="zone-accordion-icon" aria-hidden="true">
                    {isOpen ? "−" : "+"}
                  </span>
                </div>
                <p className="zone-summary">{zone.desc}</p>
              </button>

              <div id={panelId} className="zone-accordion-panel" role="region" aria-labelledby={triggerId}>
                <div className="zone-accordion-inner">
                  <div className="zone-accordion-content">
                    <div className="zone-list-title">CE GĂSEȘTI AICI:</div>
                    <ul className="zone-items-list">
                      {zone.items.map((entry) => (
                        <li key={entry}>
                          <span className="zone-item-bullet" aria-hidden="true" />
                          <span>{entry}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            </article>
          );
        })}
      </div>

      <div className="footer-strip">
        <span>COSTINEȘTI • PLAJA NORD • ACCES DESCHIS</span>
        <div className="footer-actions">
          <NavButton href="/harta" className="btn btn-primary">
            HARTĂ FESTIVAL →
          </NavButton>
          <NavButton href="/#sec-acasa" className="btn btn-secondary">
            ↑ SUS
          </NavButton>
        </div>
      </div>
    </section>
  );
}
