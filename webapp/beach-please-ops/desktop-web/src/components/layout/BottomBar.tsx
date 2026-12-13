"use client";

import type { ReactNode } from "react";
import NavButton from "@/components/ui/NavButton";
import { HOME_NAV, MAP_NAV } from "@/lib/navigation";
import { useActiveNav } from "./ActiveNavProvider";

const ICONS: Record<string, ReactNode> = {
  "sec-acasa": (
    <>
      <path d="M3 10.5L12 3l9 7.5V21h-6v-6H9v6H3V10.5z" />
    </>
  ),
  "sec-program": (
    <>
      <rect x="3" y="4" width="18" height="17" />
        <path d="M8 2v4M16 2v4M3 10h18" />
    </>
  ),
  "sec-lineup": (
    <polygon points="12 3 14.8 8.8 21 9.6 16.5 14 17.6 20.5 12 17.4 6.4 20.5 7.5 14 3 9.6 9.2 8.8" />
  ),
  "sec-ghid": (
    <>
      <circle cx="12" cy="12" r="9" />
        <path d="M9.5 9a2.5 2.5 0 0 1 5 0c0 1.5-2.5 2-2.5 3.5M12 17h.01" />
    </>
  ),
  "sec-zone": (
    <>
      <path d="M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10z" />
        <circle cx="12" cy="11" r="2" />
    </>
  ),
  "sec-feedback": (
    <>
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z" />
      <path d="M5 12h3l2-3 3 6 2-3h4" />
    </>
  ),
  "map": (
    <>
      <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" />
        <line x1="8" y1="2" x2="8" y2="18" />
        <line x1="16" y1="6" x2="16" y2="22" />
    </>
  ),
  "ops": (
    <>
        <rect x="3" y="3" width="18" height="18" />
        <path d="M3 9h18M9 3v18" />
    </>
  )
};

/** Bară de navigare jos pentru telefon & tabletă (< 1024px). */
export default function BottomBar() {
  const { route, sectionId } = useActiveNav();

  const items = [
    ...HOME_NAV.map((item) => ({
      item,
      iconKey: item.section as string,
      active: route === "home" && sectionId === item.section
    })),
    { item: MAP_NAV, iconKey: "map", active: route === "map" },
    {
      item: { href: "/ops", section: "ops", label: "Organizatori", shortLabel: "Ops", index: "09" },
      iconKey: "ops",
      active: false
    }
  ];

  return (
    <nav className="bottom-bar" aria-label="Navigare rapidă mobil și tabletă">
      {items.map(({ item, iconKey, active }) => (
        <NavButton key={item.href} href={item.href} className={`bottom-nav-btn${active ? " active" : ""}`}>
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            {ICONS[iconKey]}
          </svg>
          <span>{item.shortLabel}</span>
        </NavButton>
      ))}
    </nav>
  );
}
