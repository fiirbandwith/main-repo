"use client";

import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "bp-favorites";

function read(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === "string") : [];
  } catch {
    return [];
  }
}

/** Id-urile favorite, păstrate în localStorage (fără el, rezistă până la reîncărcare). */
export function useFavorites() {
  const [favorites, setFavorites] = useState<string[]>([]);

  useEffect(() => {
    setFavorites(read());
    // Alt tab a schimbat lista: fără sincronizare, următoarea stea ar suprascrie-o.
    const sync = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY) setFavorites(read());
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);

  const toggle = useCallback((id: string) => {
    setFavorites((current) => {
      const next = current.includes(id) ? current.filter((entry) => entry !== id) : [...current, id];
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // Stocare indisponibilă (ex. mod privat)
      }
      return next;
    });
  }, []);

  return { favorites, toggle };
}
