"use client";

import { useEffect, useRef, useState } from "react";
import type { ScheduleItem } from "@/lib/types";

export interface ScheduleDelayEvent {
  itemId: string;
  title: string;
  place: string;
  originalTime: string;
  newStart: string;
  delayMin: number;
  note: string | null;
  at: string;
}

function publicSocketUrl(): string {
  const url = new URL(process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws/ops");
  url.pathname = `${url.pathname.replace(/\/ws\/ops\/?$/, "").replace(/\/+$/, "")}/ws/public`;
  return url.toString();
}

/** Programul randat pe server, ținut la zi prin /ws/public. */
export function usePublicSchedule(
  initial: ScheduleItem[],
  onDelay: (event: ScheduleDelayEvent) => void
) {
  const [schedule, setSchedule] = useState(initial);
  const onDelayRef = useRef(onDelay);
  onDelayRef.current = onDelay;

  useEffect(() => {
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      try {
        socket = new WebSocket(publicSocketUrl());

        socket.onopen = () => {
          pingTimer = setInterval(() => {
            if (socket?.readyState === WebSocket.OPEN) socket.send("PING");
          }, 20000);
        };

        socket.onmessage = (event) => {
          try {
            const msg = JSON.parse(event.data);
            if (msg.type === "SCHEDULE_UPDATED") setSchedule(msg.data.schedule);
            if (msg.type === "SCHEDULE_DELAY") onDelayRef.current(msg.data);
          } catch {
            // Ignorăm mesajele malformate
          }
        };

        socket.onclose = () => {
          if (pingTimer) clearInterval(pingTimer);
          if (!unmounted) reconnectTimer = setTimeout(connect, 2500);
        };

        socket.onerror = () => socket?.close();
      } catch {
        reconnectTimer = setTimeout(connect, 3000);
      }
    };

    connect();

    return () => {
      unmounted = true;
      if (pingTimer) clearInterval(pingTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, []);

  return schedule;
}
