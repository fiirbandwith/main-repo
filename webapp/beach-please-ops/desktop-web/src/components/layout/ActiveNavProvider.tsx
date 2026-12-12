"use client";

import { createContext, useContext, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { useScrollSpy } from "@/hooks/useScrollSpy";
import { HOME_SECTION_IDS } from "@/lib/navigation";

interface ActiveNav {
  route: "home" | "map" | "lyrics";
  sectionId: string;
}

const ActiveNavContext = createContext<ActiveNav>({ route: "home", sectionId: HOME_SECTION_IDS[0] });

/** O singură instanță de scroll-spy, partajată de sidebar și de bara de jos. */
export function ActiveNavProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const route = pathname.startsWith("/harta")
    ? "map"
    : pathname.startsWith("/live-lyrics")
      ? "lyrics"
      : "home";
  const sectionId = useScrollSpy(HOME_SECTION_IDS, route === "home");

  return <ActiveNavContext.Provider value={{ route, sectionId }}>{children}</ActiveNavContext.Provider>;
}

export function useActiveNav(): ActiveNav {
  return useContext(ActiveNavContext);
}
