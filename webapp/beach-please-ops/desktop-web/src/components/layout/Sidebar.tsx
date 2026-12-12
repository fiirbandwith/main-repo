"use client";

import NavButton from "@/components/ui/NavButton";
import { useClock } from "@/hooks/useClock";
import { HOME_NAV, LYRICS_NAV, MAP_NAV } from "@/lib/navigation";
import { useActiveNav } from "./ActiveNavProvider";

/** Sidebar desktop & laptop (>= 1024px). */
export default function Sidebar() {
  const clock = useClock();
  const { route, sectionId } = useActiveNav();

  return (
    <aside className="desktop-sidebar" aria-label="Navigare principală desktop">
      <div className="sidebar-brand">
        <div className="brand-status">
          <span className="status-dot" />
          <span>LIVE • COSTINEȘTI</span>
        </div>
        <div className="sidebar-nav-title">GHID FESTIVAL</div>
        <p className="brand-sub">Ediția de Vară • Plaja Nord</p>
      </div>

      <nav className="sidebar-nav" aria-label="Secțiuni și pagini festival">
        {HOME_NAV.map((item) => (
          <NavButton
            key={item.href}
            href={item.href}
            className={`nav-link${route === "home" && sectionId === item.section ? " active" : ""}`}
          >
            <span className="nav-link-left">
              <span className="nav-index">{item.index}</span>
              <span>{item.label}</span>
            </span>
          </NavButton>
        ))}

        <div className="sidebar-divider" role="separator" />

        <NavButton href={MAP_NAV.href} className={`nav-link map-link${route === "map" ? " active" : ""}`}>
          <span className="nav-link-left">
            <span className="nav-index">{MAP_NAV.index}</span>
            <span>{MAP_NAV.label}</span>
          </span>
          <span aria-hidden="true">↗</span>
        </NavButton>

        <NavButton href={LYRICS_NAV.href} className={`nav-link${route === "lyrics" ? " active" : ""}`}>
          <span className="nav-link-left">
            <span className="nav-index">{LYRICS_NAV.index}</span>
            <span>{LYRICS_NAV.label}</span>
          </span>
          <span aria-hidden="true">↗</span>
        </NavButton>
      </nav>

      <div className="sidebar-footer">
        <div className="sidebar-clock-card" title="Ora locală Costinești">
          <span className="clock-label-group">
            <span className="clock-pulse" aria-hidden="true" />
            <span className="clock-label">ORA LOCALĂ</span>
          </span>
          <span className="clock-value">{clock}</span>
        </div>
        <NavButton href={MAP_NAV.href} className="btn btn-primary btn-full">
          DESCHIDE HARTA →
        </NavButton>
        <NavButton href="/ops" className="btn btn-secondary btn-full">
          ACCES ORGANIZATORI
        </NavButton>
      </div>
    </aside>
  );
}
