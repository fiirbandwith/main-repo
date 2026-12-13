"use client";

import { useCallback, useEffect, useState } from "react";
import type { FciCamera, FciTelemetry } from "./types";

export const FCI_API_BASE = (process.env.NEXT_PUBLIC_FCI_API_URL || "http://localhost:8001").replace(/\/+$/, "");
const FCI_WS_URL = (process.env.NEXT_PUBLIC_FCI_WS_URL || "ws://localhost:8001/ws/telemetry").replace(/\/+$/, "");

export type FciConnection = "connecting" | "live" | "reconnecting" | "offline";

export const FCI_CONNECTION_LABELS: Record<FciConnection, string> = {
  connecting: "Se conectează la FCI",
  live: "Telemetrie FCI live",
  reconnecting: "Se reconectează la telemetria FCI",
  offline: "Serviciul FCI este offline"
};

function telemetrySocketUrl(withTracks: boolean) {
  if (!withTracks) return FCI_WS_URL;
  return `${FCI_WS_URL}${FCI_WS_URL.includes("?") ? "&" : "?"}tracks=true`;
}

/**
 * Cameras + live telemetry from the standalone Festival Crowd Intelligence service.
 * Loads the REST state first, then subscribes to the telemetry WebSocket with
 * exponential backoff (1 s -> 10 s). `withTracks` also streams per-camera boxes.
 */
export function useFciTelemetry({ withTracks = false }: { withTracks?: boolean } = {}) {
  const [cameras, setCameras] = useState<FciCamera[]>([]);
  const [telemetry, setTelemetry] = useState<FciTelemetry | null>(null);
  const [connection, setConnection] = useState<FciConnection>("connecting");
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [healthResponse, cameraResponse, telemetryResponse] = await Promise.all([
      fetch(`${FCI_API_BASE}/api/health`, { cache: "no-store" }),
      fetch(`${FCI_API_BASE}/api/cameras`, { cache: "no-store" }),
      fetch(`${FCI_API_BASE}/api/telemetry?tracks=${withTracks}`, { cache: "no-store" })
    ]);
    if (!healthResponse.ok || !cameraResponse.ok || !telemetryResponse.ok) {
      throw new Error("Nu s-a putut citi starea serviciului FCI.");
    }
    const nextCameras = (await cameraResponse.json()) as FciCamera[];
    setCameras(nextCameras);
    setTelemetry((await telemetryResponse.json()) as FciTelemetry);
    setConnection((current) => (current === "live" ? current : "connecting"));
    setError(null);
    return nextCameras;
  }, [withTracks]);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnect: ReturnType<typeof setTimeout> | null = null;
    let backoff = 1000;

    const load = async () => {
      try {
        await refresh();
      } catch (reason) {
        if (disposed) return;
        setConnection("offline");
        setError(reason instanceof Error ? reason.message : "Eroare necunoscută la conectarea FCI.");
      }
    };

    const connect = () => {
      if (disposed) return;
      socket = new WebSocket(telemetrySocketUrl(withTracks));
      socket.onopen = () => {
        backoff = 1000;
        setConnection("live");
        setError(null);
      };
      socket.onmessage = (event) => {
        try {
          setTelemetry(JSON.parse(event.data) as FciTelemetry);
        } catch {
          setError("Telemetrie FCI invalidă.");
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (disposed) return;
        setConnection((current) => (current === "offline" ? current : "reconnecting"));
        reconnect = setTimeout(connect, backoff);
        backoff = Math.min(backoff * 2, 10000);
      };
    };

    void load();
    connect();
    const poll = setInterval(load, 10000);
    return () => {
      disposed = true;
      if (reconnect) clearTimeout(reconnect);
      clearInterval(poll);
      socket?.close();
    };
  }, [refresh, withTracks]);

  return { cameras, telemetry, connection, error, setError, refresh };
}
