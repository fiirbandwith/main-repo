"use client";

import { useEffect, useRef } from "react";
import { BackgroundScene } from "@/lib/scene/BackgroundScene";

/** Fundal persistent: apus la malul mării + 3D Sun Grid (canvas). */
export default function BackgroundCanvas() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const scene = new BackgroundScene(canvas, ctx);
    scene.start();
    return () => scene.destroy();
  }, []);

  return <canvas id="bg-canvas" ref={ref} aria-hidden="true" />;
}
