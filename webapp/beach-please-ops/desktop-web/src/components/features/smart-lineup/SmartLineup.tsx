"use client";

import { useEffect, useState } from "react";
import ScheduleSection from "@/components/sections/ScheduleSection";
import type { ScheduleItem } from "@/lib/types";
import MyLineupSection from "./MyLineupSection";
import { useFavorites } from "./useFavorites";
import { type ScheduleDelayEvent, usePublicSchedule } from "./usePublicSchedule";

const TOAST_MS = 8000;

function delayMessage(event: ScheduleDelayEvent): string {
  const change =
    event.newStart === event.originalTime
      ? `revine la ora ${event.originalTime}`
      : `începe la ${event.newStart} (era ${event.originalTime})`;
  return `${event.title} ${change} • ${event.place}${event.note ? ` — ${event.note}` : ""}`;
}

/** Leagă programul live de lista personală și de notificări. */
export default function SmartLineup({ schedule: initial }: { schedule: ScheduleItem[] }) {
  const { favorites, toggle } = useFavorites();
  const [toasts, setToasts] = useState<Array<{ key: string; text: string }>>([]);
  const [permission, setPermission] = useState<NotificationPermission | "unsupported">("unsupported");

  useEffect(() => {
    if ("Notification" in window) setPermission(Notification.permission);
  }, []);

  const schedule = usePublicSchedule(initial, (event) => {
    if (!favorites.includes(event.itemId)) return;

    const text = delayMessage(event);
    const key = `${event.itemId}-${event.at}`;
    setToasts((current) => [...current, { key, text }]);
    setTimeout(() => setToasts((current) => current.filter((toast) => toast.key !== key)), TOAST_MS);

    if (permission === "granted") {
      try {
        new Notification("BEACH, PLEASE! — program modificat", { body: text, tag: key });
      } catch {
        // Unele browsere mobile cer service worker; rămâne toast-ul.
      }
    }
  });

  const enableNotifications = async () => setPermission(await Notification.requestPermission());

  return (
    <>
      <ScheduleSection schedule={schedule} favorites={favorites} onToggleFavorite={toggle} />
      <MyLineupSection
        schedule={schedule}
        favorites={favorites}
        onToggleFavorite={toggle}
        canEnableNotifications={permission === "default"}
        onEnableNotifications={enableNotifications}
      />
      <div className="lineup-toasts" role="status" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.key} className="lineup-toast">
            {toast.text}
          </div>
        ))}
      </div>
    </>
  );
}
