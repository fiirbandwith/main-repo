"use client";

import React, { useEffect, useState } from "react";
import { MainTabId } from "@/types/festival";

interface SidebarNavProps {
  activeTab: MainTabId;
  onSelectTab: (tab: MainTabId) => void;
  onSavePublic: () => void;
  wsConnected: boolean;
}

const PUBLIC_TABS: { id: MainTabId; label: string }[] = [
  { id: "win-program", label: "1. Program Concerte" },
  { id: "win-repere", label: "2. Reperele Zilei" },
  { id: "win-zone", label: "3. Zone Festival" },
  { id: "win-ghid", label: "4. Întrebări Ghid" },
];

const OPS_TABS: { id: MainTabId; label: string }[] = [
  { id: "win-cctv", label: "5. Camere Video" },
  { id: "win-ai", label: "6. Alertă AI (LLM)" },
  { id: "win-harta", label: "7. Hartă & Heatmap" },
  { id: "win-live-music", label: "8. Consolă Muzică Live" },
  { id: "win-machine-vision", label: "9. Crowd Intelligence" },
  { id: "win-feedback", label: "11. Feedback Live (Pulse)" },
];

export function SidebarNav({
  activeTab,
  onSelectTab,
  onSavePublic,
  wsConnected,
}: SidebarNavProps) {
  const [clockText, setClockText] = useState("ORA: 20:45");

  useEffect(() => {
    const update = () => {
      const now = new Date();
      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      setClockText(`ORA: ${hh}:${mm}`);
    };
    update();
    const timer = setInterval(update, 15000);
    return () => clearInterval(timer);
  }, []);

  return (
    <aside className="ops-sidebar-left" aria-label="Meniu ferestre organizatori">
      <div className="sidebar-top-row">
        <div className="ops-brand">
          <span className="ops-badge-inverted">
            ORGANIZATORI {wsConnected ? "• WS LIVE" : "• OFFLINE"}
          </span>
          <h1 className="ops-title">BEACH, PLEASE!</h1>
        </div>

        <div className="ops-clock-box" aria-label="Ora curentă">
          {clockText}
        </div>
      </div>

      <nav className="main-tabs" aria-label="Alege fereastra de comandă">
        <span className="nav-group-label">SITE PUBLIC</span>
        {PUBLIC_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`main-tab-btn ${activeTab === t.id ? "active" : ""}`}
            onClick={() => onSelectTab(t.id)}
          >
            <span>{t.label}</span>
            <span className="tab-arrow" aria-hidden="true">
              →
            </span>
          </button>
        ))}

        <span className="nav-group-label">SIGURANȚĂ &amp; TEREN</span>
        {OPS_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`main-tab-btn ${activeTab === t.id ? "active" : ""}`}
            onClick={() => onSelectTab(t.id)}
          >
            <span>{t.label}</span>
            <span className="tab-arrow" aria-hidden="true">
              →
            </span>
          </button>
        ))}
      </nav>

      <div className="sidebar-actions-footer">
        <button type="button" onClick={onSavePublic} className="btn btn-solid btn-full">
          SALVEAZĂ PE SITE ✓
        </button>
        <a href="/" className="btn btn-outline btn-full">
          DESCHIDE SITE-UL PUBLIC →
        </a>
      </div>
    </aside>
  );
}
