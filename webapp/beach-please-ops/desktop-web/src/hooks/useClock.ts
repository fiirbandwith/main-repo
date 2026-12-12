"use client";

import { useEffect, useState } from "react";

/** Ora locală HH:MM, actualizată la 15 secunde. "--:--" până la montare (evită diferențe la hidratare). */
export function useClock(): string {
  const [time, setTime] = useState("--:--");

  useEffect(() => {
    const update = () => {
      const now = new Date();
      const hh = String(now.getHours()).padStart(2, "0");
      const mm = String(now.getMinutes()).padStart(2, "0");
      setTime(`${hh}:${mm}`);
    };
    update();
    const id = setInterval(update, 15000);
    return () => clearInterval(id);
  }, []);

  return time;
}
