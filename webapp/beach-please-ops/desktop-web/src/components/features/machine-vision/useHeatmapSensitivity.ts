"use client";

import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "fci-heatmap-sensitivity";
const CHANGE_EVENT = "fci-heatmap-sensitivity-change";
export const DEFAULT_HEATMAP_SENSITIVITY = 2.5;

function readStored() {
  if (typeof window === "undefined") return DEFAULT_HEATMAP_SENSITIVITY;
  const value = Number(window.localStorage.getItem(STORAGE_KEY));
  return value > 0 ? value : DEFAULT_HEATMAP_SENSITIVITY;
}

/**
 * Heatmap colour multiplier, kept in this browser (localStorage) and shared
 * between the ops tabs. It only changes the map colours, not FCI alerts.
 */
export function useHeatmapSensitivity() {
  const [sensitivity, setSensitivityState] = useState(DEFAULT_HEATMAP_SENSITIVITY);

  useEffect(() => {
    setSensitivityState(readStored());
    const sync = () => setSensitivityState(readStored());
    window.addEventListener(CHANGE_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(CHANGE_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const setSensitivity = useCallback((value: number) => {
    window.localStorage.setItem(STORAGE_KEY, String(value));
    setSensitivityState(value);
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, []);

  return [sensitivity, setSensitivity] as const;
}
