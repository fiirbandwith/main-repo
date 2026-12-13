export interface NavItem {
  index: string;
  label: string;
  /** Eticheta scurtă din bara de jos (mobil/tabletă) */
  shortLabel: string;
  href: string;
  /** id-ul secțiunii din pagina principală; lipsește pentru pagina Hartă */
  section?: string;
}

export const HOME_NAV: NavItem[] = [
  { index: "01", label: "Acasă & Repere", shortLabel: "Acasă", href: "/#sec-acasa", section: "sec-acasa" },
  { index: "02", label: "Program pe Ore", shortLabel: "Program", href: "/#sec-program", section: "sec-program" },
  { index: "03", label: "Line-up-ul meu", shortLabel: "Line-up", href: "/#sec-lineup", section: "sec-lineup" },
  { index: "04", label: "Ghid Rapid", shortLabel: "Ghid", href: "/#sec-ghid", section: "sec-ghid" },
  { index: "05", label: "Zone Festival", shortLabel: "Zone", href: "/#sec-zone", section: "sec-zone" },
  { index: "06", label: "Feedback Live", shortLabel: "Pulse", href: "/#sec-feedback", section: "sec-feedback" }
];

export const MAP_NAV: NavItem = {
  index: "07",
  label: "Hartă Festival",
  shortLabel: "Hartă",
  href: "/harta"
};

export const LYRICS_NAV: NavItem = {
  index: "08",
  label: "Versuri Live",
  shortLabel: "Live",
  href: "/live-lyrics"
};

export const HOME_SECTION_IDS = HOME_NAV.map((item) => item.section as string);
