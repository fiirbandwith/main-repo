"use client";

import { useEffect, useState } from "react";

/**
 * Returnează id-ul secțiunii active în funcție de scroll.
 * Ultima secțiune (Zone Festival) nu poate ajunge niciodată la pragul de sus,
 * deoarece pagina se termină înainte; la finalul paginii o activăm explicit.
 */
export function useScrollSpy(sectionIds: string[], enabled: boolean): string {
  const [activeId, setActiveId] = useState(sectionIds[0] ?? "");

  useEffect(() => {
    if (!enabled) return;

    const onScroll = () => {
      const triggerY = window.innerHeight * 0.35;
      let current = sectionIds[0] ?? "";

      for (const id of sectionIds) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top <= triggerY) current = id;
      }

      const scrollBottom = window.scrollY + window.innerHeight;
      const pageHeight = document.documentElement.scrollHeight;
      if (pageHeight - scrollBottom <= 4 && sectionIds.length) {
        current = sectionIds[sectionIds.length - 1];
      }

      setActiveId(current);
    };

    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [sectionIds, enabled]);

  return activeId;
}
