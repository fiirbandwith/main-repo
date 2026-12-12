"use client";

import { useClock } from "@/hooks/useClock";
import NavButton from "@/components/ui/NavButton";

/** Header compact pentru mobil & tabletă (< 1024px). */
export default function MobileHeader() {
  const clock = useClock();

  return (
    <header className="mobile-header">
      <div className="mobile-brand">
        <span className="status-dot" />
        <span>COSTINEȘTI // LIVE</span>
      </div>
      <div className="mobile-clock-badge" title="Ora locală Costinești">
        <span className="mobile-clock-tag">ORA</span>
        <span className="mobile-clock">{clock}</span>
      </div>
      <NavButton href="/live-lyrics" className="btn btn-secondary">VERSURI LIVE</NavButton>
    </header>
  );
}
