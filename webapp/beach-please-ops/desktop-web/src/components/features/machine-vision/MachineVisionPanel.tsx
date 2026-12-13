"use client";

import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import FestivalMap from "@/components/map/FestivalMap";
import type { FciCamera, FciCameraSaveResult, FciMapOverlay, FciTrack, MapPoint } from "./types";
import { FCI_API_BASE as API_BASE, FCI_CONNECTION_LABELS, useFciTelemetry } from "./useFciTelemetry";
import DensityThresholdSlider from "./DensityThresholdSlider";
import { useHeatmapSensitivity } from "./useHeatmapSensitivity";

/** FCI analyses every frame in its fixed 960×640 canvas space. */
const FRAME_W = 960;
const FRAME_H = 640;
/** Crowd test clip copied from machine-vision/test_footage by scripts/copy-test-footage.mjs. */
const TEST_VIDEO_URL = process.env.NEXT_PUBLIC_FCI_TEST_VIDEO_URL?.trim() || "/test-footage/crowd-test.mp4";
const TEST_VIDEO_NAME = "WhatsApp Video 2026-12-12 at 17.10.27.mp4 (mulțime, test)";
/** Pre-calibrated aerial camera over the main-stage crowd on the official map. */
const TEST_VIDEO_CAMERA_ID = "CAM-01";

function trackColor(track: FciTrack) {
  if (track.is_valid_fov) return track.is_pose_fallen ? "#f43f5e" : "#34d399";
  return "rgba(148, 163, 184, 0.8)";
}

export default function MachineVisionPanel({ hidden = false }: { hidden?: boolean }) {
  const { cameras, telemetry, settings, connection, error, setError, refresh, saveSettings, saveDensityThreshold } =
    useFciTelemetry({ withTracks: true });
  const [heatmapSensitivity] = useHeatmapSensitivity();
  const [selectedId, setSelectedId] = useState("");
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [sourceKind, setSourceKind] = useState<"image" | "video" | null>(null);
  const [sourceName, setSourceName] = useState("");
  const [frameState, setFrameState] = useState("Alege o cameră și o sursă video/imagine.");
  const [confidence, setConfidence] = useState(0.25);
  const [mapTool, setMapTool] = useState<"position" | "fov" | "align" | "scale" | null>(null);
  const [pendingFov, setPendingFov] = useState<MapPoint[]>([]);
  // Map scale: two points on the official map and their real distance.
  const [scalePoints, setScalePoints] = useState<MapPoint[]>([]);
  const [scaleMeters, setScaleMeters] = useState(25);
  const [pendingAlignImage, setPendingAlignImage] = useState<MapPoint | null>(null);
  // Per-landmark error in metres from the last calibration the server solved, per camera.
  const [alignErrors, setAlignErrors] = useState<Record<string, Array<number | null>>>({});
  const [videoPaused, setVideoPaused] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  // Frames are encoded from an off-screen canvas so the boxes drawn on the
  // visible feed never end up in the JPEG sent to FCI.
  const captureCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const hasFrame = useRef(false);
  // FCI drops frames whose source_rev is lower than the last one it saw, and it
  // keeps that in memory across page reloads, so start from the clock, not 0.
  const sourceRev = useRef(Math.floor(Date.now() / 1000));
  const inFlight = useRef(false);

  const selectedCamera = cameras.find((camera) => camera.id === selectedId) ?? null;
  const selectedResult = selectedId ? telemetry?.camera_results?.[selectedId] ?? null : null;

  useEffect(() => {
    setSelectedId((current) => current && cameras.some((camera) => camera.id === current)
      ? current
      : cameras[0]?.id ?? "");
  }, [cameras]);

  const captureCanvas = () => {
    if (!captureCanvasRef.current) captureCanvasRef.current = document.createElement("canvas");
    const canvas = captureCanvasRef.current;
    canvas.width = FRAME_W;
    canvas.height = FRAME_H;
    return canvas;
  };

  /** Draws the live source plus FCI boxes and the numbered calibration landmarks. */
  const paintFeed = useCallback(() => {
    const canvas = canvasRef.current;
    // Skip drawing while the panel is hidden on another tab (capture continues).
    if (!canvas || canvas.offsetParent === null) return;
    const context = canvas.getContext("2d");
    if (!context) return;
    if (canvas.width !== FRAME_W) canvas.width = FRAME_W;
    if (canvas.height !== FRAME_H) canvas.height = FRAME_H;
    const video = videoRef.current;
    const frame = captureCanvasRef.current;
    if (sourceKind === "video" && video && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
      context.drawImage(video, 0, 0, FRAME_W, FRAME_H);
    } else if (frame && hasFrame.current) {
      context.drawImage(frame, 0, 0);
    } else {
      context.fillStyle = "#0f172a";
      context.fillRect(0, 0, FRAME_W, FRAME_H);
    }
    for (const track of selectedResult?.tracks ?? []) {
      const [x1, y1, x2, y2] = track.bbox;
      context.strokeStyle = trackColor(track);
      context.fillStyle = trackColor(track);
      context.setLineDash(track.is_valid_fov ? [] : [4, 3]);
      if (track.kind === "point") {
        context.beginPath();
        context.arc((x1 + x2) / 2, (y1 + y2) / 2, 3, 0, Math.PI * 2);
        context.fill();
      } else {
        context.lineWidth = 2;
        context.strokeRect(x1, y1, x2 - x1, y2 - y1);
      }
    }
    context.setLineDash([]);
    // Calibration landmarks, numbered like their markers on the map.
    (selectedCamera?.align_pairs ?? []).forEach((pair, index) => {
      const [x, y] = pair.img;
      context.strokeStyle = "#22d3ee";
      context.lineWidth = 2.5;
      context.beginPath();
      context.arc(x, y, 9, 0, Math.PI * 2);
      context.stroke();
      context.fillStyle = "#22d3ee";
      context.font = "700 14px sans-serif";
      context.textAlign = "left";
      context.fillText(String(index + 1), x + 12, y + 5);
    });
    if (pendingAlignImage) {
      context.strokeStyle = "#fbbf24";
      context.lineWidth = 3;
      context.beginPath();
      context.arc(pendingAlignImage.x, pendingAlignImage.y, 11 + 2 * Math.sin(performance.now() / 150), 0, Math.PI * 2);
      context.stroke();
    }
  }, [selectedResult, selectedCamera, pendingAlignImage, sourceKind]);

  // Repaint every animation frame so the feed plays smoothly; the latest
  // painter is read from a ref so the loop does not restart on each update.
  const paintFeedRef = useRef(paintFeed);
  paintFeedRef.current = paintFeed;

  useEffect(() => {
    if (!sourceUrl) return;
    let frameId = 0;
    const loop = () => {
      paintFeedRef.current();
      frameId = requestAnimationFrame(loop);
    };
    frameId = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(frameId);
  }, [sourceUrl]);

  useEffect(() => {
    setConfidence(selectedCamera?.detector.conf ?? 0.25);
  }, [selectedCamera]);

  useEffect(() => () => {
    // Only uploaded files own an object URL; the bundled test clip is a static path.
    if (sourceUrl?.startsWith("blob:")) URL.revokeObjectURL(sourceUrl);
  }, [sourceUrl]);

  useEffect(() => {
    if (!sourceUrl || sourceKind !== "video" || !selectedCamera) return;
    let timer: ReturnType<typeof setInterval> | null = null;
    const capture = async () => {
      const video = videoRef.current;
      if (!video || video.paused || video.ended || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || inFlight.current) return;
      inFlight.current = true;
      try {
        const canvas = captureCanvas();
        const context = canvas.getContext("2d");
        if (!context) throw new Error("Canvas-ul pentru captură nu este disponibil.");
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
        hasFrame.current = true;
        const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.86));
        if (!blob) throw new Error("Nu s-a putut captura cadrul video.");
        const response = await fetch(
          `${API_BASE}/api/cameras/${encodeURIComponent(selectedCamera.id)}/frame?media_time=${video.currentTime}&source_rev=${sourceRev.current}`,
          { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob }
        );
        if (!response.ok) throw new Error(`FCI a respins cadrul (HTTP ${response.status}).`);
        setFrameState(`Analiză video la ${video.currentTime.toFixed(1)} s`);
        setError(null);
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Eroare la trimiterea cadrului.");
      } finally {
        inFlight.current = false;
      }
    };
    timer = setInterval(() => void capture(), 650);
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [sourceKind, sourceUrl, selectedCamera, setError]);

  const chooseSource = (file?: File) => {
    if (!file) return;
    const isVideo = file.type.startsWith("video/");
    const isImage = file.type.startsWith("image/");
    if (!isVideo && !isImage) {
      setError("Alege un fișier imagine sau video compatibil cu browserul.");
      return;
    }
    applySource(URL.createObjectURL(file), isVideo ? "video" : "image", file.name, selectedCamera);
  };

  const applySource = (url: string, kind: "image" | "video", name: string, camera: FciCamera | null) => {
    sourceRev.current += 1;
    hasFrame.current = false;
    setSourceUrl(url);
    setSourceKind(kind);
    setSourceName(name);
    setPendingAlignImage(null);
    setFrameState(kind === "video" ? "Video pregătit pentru analiză." : "Imagine pregătită pentru analiză.");
    setError(null);
    if (camera && camera.source_mode !== kind) {
      void saveCamera({ ...camera, source_mode: kind }).catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Nu s-a putut salva tipul sursei.")
      );
    }
  };

  const playTestVideo = () => {
    const camera = cameras.find((item) => item.id === TEST_VIDEO_CAMERA_ID) ?? selectedCamera;
    if (!camera) {
      setError("FCI nu are nicio cameră. Pornește serviciul FCI sau adaugă o cameră.");
      return;
    }
    setMapTool(null);
    setPendingFov([]);
    setSelectedId(camera.id);
    // One save: an enabled camera in video mode (projects the full frame onto its map target).
    const ready: FciCamera = { ...camera, enabled: true, source_mode: "video" };
    if (!camera.enabled || camera.source_mode !== "video") {
      void saveCamera(ready).catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Nu s-a putut pregăti camera pentru videoclipul de test.")
      );
    }
    applySource(TEST_VIDEO_URL, "video", TEST_VIDEO_NAME, ready);
  };

  const sendStillImage = async () => {
    const image = imageRef.current;
    if (!selectedCamera || !image || !image.complete) return;
    const canvas = captureCanvas();
    const context = canvas.getContext("2d");
    if (!context) {
      setError("Canvas-ul pentru captură nu este disponibil.");
      return;
    }
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    hasFrame.current = true;
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.86));
    if (!blob) {
      setError("Nu s-a putut codifica imaginea.");
      return;
    }
    const response = await fetch(
      `${API_BASE}/api/cameras/${encodeURIComponent(selectedCamera.id)}/frame?source_rev=${sourceRev.current}`,
      { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob }
    );
    if (!response.ok) throw new Error(`FCI a respins cadrul (HTTP ${response.status}).`);
    setFrameState("Imagine analizată");
    await refresh();
  };

  const updateConfidence = async (value: number) => {
    setConfidence(value);
    if (!selectedCamera) return;
    const updated = {
      ...selectedCamera,
      detector: { ...selectedCamera.detector, conf: value }
    };
    const response = await fetch(`${API_BASE}/api/cameras/${encodeURIComponent(selectedCamera.id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updated)
    });
    if (!response.ok) throw new Error(`Nu s-au putut salva setările detectorului (HTTP ${response.status}).`);
    await refresh();
  };

  const saveCamera = async (camera: FciCamera) => {
    const response = await fetch(`${API_BASE}/api/cameras/${encodeURIComponent(camera.id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(camera)
    });
    if (!response.ok) throw new Error(`Nu s-au putut salva setările camerei (HTTP ${response.status}).`);
    const result = (await response.json()) as FciCameraSaveResult;
    setAlignErrors((current) => ({ ...current, [camera.id]: result.align_errors ?? [] }));
    await refresh();
    return result;
  };

  // ---- Calibrare prin repere (same flow as the standalone FCI UI) ----
  const toggleAlign = () => {
    if (mapTool === "align") {
      setMapTool(null);
      setPendingAlignImage(null);
      return;
    }
    setPendingFov([]);
    setPendingAlignImage(null);
    setMapTool("align");
    // A still frame makes landmarks easier to pick; playback resumes with ▶.
    videoRef.current?.pause();
  };

  const saveAlignPairs = async (pairs: FciCamera["align_pairs"], message: string) => {
    if (!selectedCamera) return;
    try {
      await saveCamera({ ...selectedCamera, align_pairs: pairs });
      setFrameState(message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-au putut salva reperele de calibrare.");
    }
  };

  const resetAlign = () => {
    setPendingAlignImage(null);
    void saveAlignPairs([], "Reperele au fost șterse; camera revine la proiecția fără calibrare.");
  };

  const deleteAlignPair = (index: number) => {
    if (!selectedCamera) return;
    void saveAlignPairs(
      selectedCamera.align_pairs.filter((_, position) => position !== index),
      `Reperul ${index + 1} a fost șters.`
    );
  };

  const toggleEstimateExtra = (checked: boolean) => {
    if (!selectedCamera) return;
    void saveCamera({ ...selectedCamera, align_estimate_extra: checked }).catch((reason: unknown) =>
      setError(reason instanceof Error ? reason.message : "Nu s-a putut salva opțiunea de calibrare.")
    );
  };

  const togglePlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) void video.play();
    else video.pause();
  };

  const selectFeedReference = (event: MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas || mapTool !== "align") return;
    const bounds = canvas.getBoundingClientRect();
    setPendingAlignImage({
      x: ((event.clientX - bounds.left) / bounds.width) * canvas.width,
      y: ((event.clientY - bounds.top) / bounds.height) * canvas.height
    });
  };

  const saveAlignmentPair = async (mapPoint: MapPoint) => {
    if (!selectedCamera || !pendingAlignImage) return;
    const nextPairs = [
      ...(selectedCamera.align_pairs ?? []),
      { img: [pendingAlignImage.x, pendingAlignImage.y], map: [mapPoint.x, mapPoint.y] }
    ];
    try {
      await saveCamera({ ...selectedCamera, align_pairs: nextPairs });
      setPendingAlignImage(null);
      setFrameState(`Reper ${nextPairs.length} salvat. Calibrarea se rezolvă după cel puțin două perechi.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut salva reperul de calibrare.");
    }
  };

  const placeMapPoint = (point: MapPoint) => {
    if (mapTool === "scale") {
      setScalePoints((points) => (points.length >= 2 ? [point] : [...points, point]));
      return;
    }
    if (!selectedCamera || !mapTool) return;
    if (mapTool === "align") {
      if (!pendingAlignImage) {
        setError("Alege mai întâi punctul corespondent din feed-ul camerei.");
        return;
      }
      void saveAlignmentPair(point);
      return;
    }
    if (mapTool === "position") {
      void saveCamera({ ...selectedCamera, map_position: [point.x, point.y] })
        .then(() => setFrameState("Poziția camerei a fost salvată pe harta oficială."))
        .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Nu s-a putut salva poziția."));
      setMapTool(null);
      return;
    }
    setPendingFov((points) => [...points, point]);
  };

  const scalePixels = scalePoints.length === 2
    ? Math.hypot(scalePoints[1].x - scalePoints[0].x, scalePoints[1].y - scalePoints[0].y)
    : 0;
  const saveScale = async () => {
    if (scalePixels < 5 || !(scaleMeters > 0)) return;
    try {
      await saveSettings({ meters_per_map_pixel: Number((scaleMeters / scalePixels).toFixed(4)) });
      setFrameState(`Scara hărții a fost salvată: 1 px = ${(scaleMeters / scalePixels).toFixed(3)} m.`);
      setMapTool(null);
      setScalePoints([]);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut salva scara hărții.");
    }
  };

  const addCamera = async () => {
    const nextNumber = Math.max(0, ...cameras.map((camera) => Number(camera.id.replace(/\D/g, "")) || 0)) + 1;
    const id = `CAM-${String(nextNumber).padStart(2, "0")}`;
    const camera: FciCamera = {
      id,
      name: `${id}: Cameră nouă`,
      location: "Festival",
      enabled: true,
      source_mode: "demo",
      map_position: null,
      direction_deg: 270,
      fov_polygon_map: [],
      align_pairs: [],
      detector: { method: "yolo", model: "auto", conf: 0.25, weights: "yolo11n.pt" }
    };
    try {
      await saveCamera(camera);
      setSelectedId(id);
      setFrameState("Cameră creată. Plasează-i poziția pe hartă.");
      setMapTool("position");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut crea camera.");
    }
  };

  const removeSelectedCamera = async () => {
    if (!selectedCamera || !window.confirm(`Ștergi camera ${selectedCamera.name} și configurația ei?`)) return;
    try {
      const response = await fetch(`${API_BASE}/api/cameras/${encodeURIComponent(selectedCamera.id)}`, { method: "DELETE" });
      if (!response.ok) throw new Error(`Nu s-a putut șterge camera (HTTP ${response.status}).`);
      setSourceUrl(null);
      setSourceKind(null);
      setSourceName("");
      setMapTool(null);
      setPendingFov([]);
      setPendingAlignImage(null);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut șterge camera.");
    }
  };

  const saveFov = async () => {
    if (!selectedCamera || pendingFov.length < 3) return;
    try {
      await saveCamera({ ...selectedCamera, fov_polygon_map: pendingFov.map(({ x, y }) => [x, y]) });
      setPendingFov([]);
      setMapTool(null);
      setFrameState("Acoperirea camerei a fost salvată.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut salva acoperirea.");
    }
  };

  const alignPairs = selectedCamera?.align_pairs ?? [];
  const overlay: FciMapOverlay = {
    telemetry,
    cameras,
    alignPoints: alignPairs.map((pair, index) => ({ x: pair.map[0], y: pair.map[1], label: String(index + 1) })),
    pendingPolygon: mapTool === "fov" ? pendingFov : mapTool === "scale" ? scalePoints : [],
    densityThreshold: settings?.density_threshold,
    heatmapSensitivity,
    metersPerMapPixel: settings?.meters_per_map_pixel
  };
  const calibrated = selectedCamera?.persp?.mode === "manual";
  const pairErrors = selectedCamera && calibrated && alignPairs.length >= 2 ? alignErrors[selectedCamera.id] ?? [] : [];

  let alignHelp: string;
  if (!selectedCamera) alignHelp = "Alege o cameră.";
  else if (!sourceUrl) alignHelp = "Pornește videoclipul de test sau încarcă o imagine / un video ca să vezi feed-ul camerei.";
  else if (!selectedCamera.map_position) alignHelp = "Plasează întâi camera pe hartă (Plasează pe hartă), apoi începe calibrarea.";
  else if (mapTool !== "align") alignHelp = alignPairs.length
    ? `${alignPairs.length} repere salvate. Apasă „Începe calibrarea” ca să adaugi altele.`
    : "Alege 3–4 puncte pe care le recunoști și în imagine și pe hartă (colț de cort, stâlp, intrare), la distanțe diferite și nu toate pe aceeași linie. Direcția, înclinarea și înălțimea camerei se calculează automat.";
  else if (pendingAlignImage) alignHelp = `Reperul ${alignPairs.length + 1}, pasul 2: apasă același loc pe harta de mai sus.`;
  else if (alignPairs.length === 0) alignHelp = "Reperul 1, pasul 1: apasă pe imaginea camerei un punct pe care îl găsești și pe hartă.";
  else if (alignPairs.length === 1) alignHelp = "Încă un reper, de preferat la altă distanță de cameră decât primul. Pasul 1: apasă pe imagine.";
  else alignHelp = "Calibrat. Adaugă repere pentru precizie (la distanțe diferite) sau oprește calibrarea.";

  let alignResult: { text: string; warn: boolean } | null = null;
  if (pairErrors.length && pairErrors.every((value) => value != null && Number.isFinite(value))) {
    const values = pairErrors as number[];
    const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
    const max = Math.max(...values);
    const persp = selectedCamera?.persp;
    alignResult = {
      warn: max > 5,
      text: `Eroare medie ${mean.toFixed(1)} m, maximă ${max.toFixed(1)} m. Azimut ${selectedCamera?.direction_deg}°, înclinare ${persp?.tilt}°, înălțime ${persp?.height} m, FOV ${selectedCamera?.fov_angle_deg}°, distanță maximă ${persp?.range} m.`
        + (max > 5 ? " Eroare mare: verifică asocierea reperelor sau adaugă altele la distanțe diferite." : "")
    };
  } else if (pairErrors.length) {
    alignResult = { warn: true, text: "Unele repere cad deasupra orizontului. Alege puncte de pe sol." };
  }

  return (
    <section
      className="feature-panel"
      aria-label="Machine Vision Festival Crowd Intelligence"
      aria-hidden={hidden}
      style={hidden ? { display: "none" } : undefined}
    >
      <header className="feature-heading">
        <p className="feature-kicker">SIGURANȚĂ / MACHINE VISION</p>
        <h2>FESTIVAL CROWD INTELLIGENCE</h2>
        <p>{FCI_CONNECTION_LABELS[connection]} · Camera, heatmap și cozi folosesc coordonatele hărții oficiale.</p>
      </header>

      <div className="feature-grid">
        <div className="feature-card" style={{ alignItems: "flex-start", flexDirection: "column" }}>
          <div className="feature-form">
            <button type="button" className="feature-button" onClick={() => void addCamera()}>Adaugă cameră</button>
            <button type="button" className="feature-button" disabled={!selectedCamera} onClick={() => void removeSelectedCamera()}>Șterge camera</button>
            <button
              type="button"
              className="feature-button"
              disabled={!selectedCamera}
              onClick={() => selectedCamera && void saveCamera({ ...selectedCamera, enabled: !selectedCamera.enabled }).catch((reason: unknown) =>
                setError(reason instanceof Error ? reason.message : "Nu s-a putut schimba starea camerei.")
              )}
            >
              {selectedCamera?.enabled ? "Dezactivează" : "Activează"}
            </button>
            <button
              type="button"
              className="feature-button"
              disabled={!selectedCamera}
              onClick={() => { setPendingFov([]); setMapTool("position"); }}
            >
              Plasează pe hartă
            </button>
            <button
              type="button"
              className="feature-button"
              disabled={!selectedCamera}
              onClick={() => { setPendingFov([]); setMapTool("fov"); }}
            >
              Desenează acoperirea
            </button>
            {mapTool === "fov" && (
              <>
                <span>{pendingFov.length} puncte FOV (minimum 3)</span>
                <button type="button" className="feature-button" disabled={!pendingFov.length} onClick={() => setPendingFov((points) => points.slice(0, -1))}>
                  Șterge ultimul punct
                </button>
                <button type="button" className="feature-button feature-button-primary" disabled={pendingFov.length < 3} onClick={() => void saveFov()}>
                  Salvează FOV
                </button>
                <button type="button" className="feature-button" onClick={() => { setMapTool(null); setPendingFov([]); }}>
                  Anulează
                </button>
              </>
            )}
            <button
              type="button"
              className="feature-button"
              disabled={!settings}
              onClick={() => { setPendingFov([]); setScalePoints([]); setMapTool("scale"); }}
            >
              Calibrează scara hărții
            </button>
            {mapTool === "scale" && (
              <div className="feature-scale-tool">
                <span>
                  Alege pe hartă două puncte la distanță cunoscută (de ex. lățimea scenei).
                  {settings && ` Acum: 1 px = ${settings.meters_per_map_pixel.toFixed(3)} m.`}
                </span>
                <label htmlFor="fci-scale-meters">
                  Distanța reală (m)
                  <input
                    id="fci-scale-meters"
                    type="number"
                    min="1"
                    max="2000"
                    value={scaleMeters}
                    onChange={(event) => setScaleMeters(Number(event.target.value))}
                  />
                </label>
                <span>
                  {scalePoints.length < 2
                    ? `${scalePoints.length}/2 puncte`
                    : `${scalePixels.toFixed(0)} px → 1 px = ${(scaleMeters / scalePixels).toFixed(3)} m`}
                </span>
                <button type="button" className="feature-button feature-button-primary" disabled={scalePixels < 5 || !(scaleMeters > 0)} onClick={() => void saveScale()}>
                  Salvează scara
                </button>
                <button type="button" className="feature-button" onClick={() => { setMapTool(null); setScalePoints([]); }}>
                  Anulează
                </button>
              </div>
            )}
          </div>
          <label htmlFor="fci-camera-select">Cameră activă</label>
          <select
            id="fci-camera-select"
            className="feature-select"
            value={selectedId}
            onChange={(event) => {
              setSourceUrl(null);
              setSourceKind(null);
              setSourceName("");
              setMapTool(null);
              setPendingFov([]);
              setPendingAlignImage(null);
              setSelectedId(event.target.value);
              setFrameState("Alege o sursă nouă pentru camera selectată.");
            }}
            disabled={!cameras.length}
          >
            {cameras.map((camera) => <option key={camera.id} value={camera.id}>{camera.name}</option>)}
          </select>

          <div className="feature-row">
            <span>{telemetry?.total_people_in_bounds ?? "—"} persoane în acoperire</span>
            <span>{telemetry?.max_density_sqm?.toFixed(2) ?? "—"} pers/m² maxim</span>
            <span>
              Viteză medie: {telemetry?.mean_speed_mps == null ? "—" : `${telemetry.mean_speed_mps.toFixed(2)} m/s`}
              {telemetry?.tracked_people_count ? ` · ${telemetry.tracked_people_count} urmărite` : ""}
            </span>
            <span>{telemetry?.pressure_points?.length ?? 0} puncte de presiune estimate</span>
            <span>{cameras.length} camere configurate</span>
          </div>

          {selectedCamera && (
            <>
              <label htmlFor="fci-detector-method">Metodă detecție</label>
              <select
                id="fci-detector-method"
                className="feature-select"
                value={selectedCamera.detector.method}
                onChange={(event) => {
                  const method = event.target.value;
                  if (method !== "yolo" && method !== "p2pnet" && method !== "combined") return;
                  void saveCamera({
                    ...selectedCamera,
                    detector: { ...selectedCamera.detector, method }
                  }).catch((reason: unknown) =>
                    setError(reason instanceof Error ? reason.message : "Nu s-a putut schimba metoda de detecție.")
                  );
                }}
              >
                <option value="yolo">YOLO</option>
                <option value="p2pnet">P2PNet (mulțime densă)</option>
                <option value="combined">Combinat</option>
              </select>
              <label htmlFor="fci-confidence">Prag de încredere: {confidence.toFixed(2)}</label>
              <input
                id="fci-confidence"
                type="range"
                min="0.05"
                max="0.95"
                step="0.05"
                value={confidence}
                onChange={(event) => setConfidence(Number(event.target.value))}
                onPointerUp={() => void updateConfidence(confidence).catch((reason: unknown) =>
                  setError(reason instanceof Error ? reason.message : "Nu s-au putut salva setările detectorului.")
                )}
                onKeyUp={() => void updateConfidence(confidence).catch((reason: unknown) =>
                  setError(reason instanceof Error ? reason.message : "Nu s-au putut salva setările detectorului.")
                )}
              />
            </>
          )}
          {settings && (
            <DensityThresholdSlider
              value={settings.density_threshold}
              maxDensity={telemetry?.max_density_sqm}
              onCommit={(value) => void saveDensityThreshold(value).catch((reason: unknown) =>
                setError(reason instanceof Error ? reason.message : "Nu s-a putut salva pragul de densitate.")
              )}
            />
          )}

          <button
            type="button"
            className="feature-button feature-button-primary"
            disabled={!cameras.length}
            onClick={playTestVideo}
          >
            Rulează videoclipul de test (mulțime)
          </button>
          <label className="feature-button" htmlFor="fci-source">
            Încarcă imagine / video pentru analiză
          </label>
          <input
            id="fci-source"
            type="file"
            accept="image/*,video/*"
            hidden
            onChange={(event) => chooseSource(event.target.files?.[0])}
          />
          {sourceName && <span>{sourceName}</span>}
          <p>{frameState}</p>

          {sourceUrl && sourceKind === "video" && (
            <video
              ref={videoRef}
              className="feature-media-hidden"
              src={sourceUrl}
              muted
              playsInline
              autoPlay
              loop
              onPlay={() => setVideoPaused(false)}
              onPause={() => setVideoPaused(true)}
              onError={() => setError(sourceUrl === TEST_VIDEO_URL
                ? "Videoclipul de test lipsește. Rulează din nou npm run dev ca să fie copiat din machine-vision/test_footage."
                : "Browserul nu poate reda acest fișier video.")}
            />
          )}
          {sourceUrl && sourceKind === "image" && (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img ref={imageRef} src={sourceUrl} alt="Sursă încărcată pentru analiza FCI" className="feature-media-hidden" onLoad={() => void sendStillImage().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Analiza imaginii a eșuat."))} />
              <button type="button" className="feature-button" onClick={() => void sendStillImage().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Analiza imaginii a eșuat."))}>Reanalizează imaginea</button>
            </>
          )}
          {telemetry?.queues.map((queue) => (
            <div className="feature-list-item" key={queue.zone_id}>
              <strong>{queue.zone_id}</strong>
              <span>{queue.count} persoane · ~{queue.est_wait_min.toFixed(1)} min</span>
            </div>
          ))}
          {(telemetry?.pressure_points ?? []).slice(0, 5).map((point, index) => (
            <div className="feature-list-item" key={`${point.x}-${point.y}-${index}`}>
              <strong>{point.level}: flux aglomerat · {point.density_sqm.toFixed(1)} pers/m²</strong>
              <span>
                {point.reason} · viteză medie {point.mean_speed_mps.toFixed(2)} m/s
                {point.direction_deg == null ? "" : ` · direcție ${point.direction_deg.toFixed(0)}°`}
              </span>
            </div>
          ))}
          {telemetry?.alerts.map((alert, index) => (
            <div className="feature-list-item" key={`${alert.type}-${index}`}>
              <strong>{alert.severity}: {alert.message}</strong>
              <span>{alert.action}</span>
            </div>
          ))}
          {error && <p className="feature-error" role="alert">{error}</p>}
        </div>

        <div className="feature-map-column">
          <div className="feature-map" aria-label="Heatmap și poziții FCI suprapuse pe harta festivalului">
            {mapTool && <div className="map-pick-instruction">Selectează pe harta oficială {mapTool === "position" ? "poziția camerei" : mapTool === "fov" ? "colțurile acoperirii FOV" : mapTool === "scale" ? "două puncte la distanță cunoscută" : pendingAlignImage ? "același loc ca reperul ales pe feed" : "— întâi alege reperul pe feed-ul de mai jos"}.</div>}
            <FestivalMap baseMap="official" machineVision={overlay} onMapPointPick={placeMapPoint} />
          </div>

          <section className="feature-calibration" aria-label="Feed cameră și calibrare prin repere">
            <div className="feature-calibration-head">
              <div>
                <strong>Feed {selectedCamera?.name ?? "cameră"} · Calibrare prin repere</strong>
                <p>{alignHelp}</p>
              </div>
              <div className="feature-form">
                <button
                  type="button"
                  className="feature-button feature-button-primary"
                  disabled={!selectedCamera || !sourceUrl || (!selectedCamera.map_position && mapTool !== "align")}
                  onClick={toggleAlign}
                >
                  {mapTool === "align" ? "■ Oprește calibrarea" : "▶ Începe calibrarea"}
                </button>
                <button type="button" className="feature-button" disabled={!alignPairs.length} onClick={resetAlign}>
                  Șterge reperele
                </button>
              </div>
            </div>

            {alignPairs.length > 0 && (
              <div className="feature-align-pairs">
                {alignPairs.map((_, index) => {
                  const pairError = pairErrors[index];
                  const tone = pairError === undefined ? "" : pairError == null || pairError > 5 ? " is-bad" : " is-good";
                  return (
                    <span key={index} className={`feature-align-chip${tone}`}>
                      Reper {index + 1}
                      {pairError === undefined ? "" : pairError == null ? " · în afara solului" : ` · ${pairError.toFixed(1)} m`}
                      <button type="button" aria-label={`Șterge reperul ${index + 1}`} onClick={() => deleteAlignPair(index)}>✕</button>
                    </span>
                  );
                })}
              </div>
            )}
            {selectedCamera && (
              <label className="feature-check">
                <input
                  type="checkbox"
                  checked={selectedCamera.align_estimate_extra ?? true}
                  onChange={(event) => toggleEstimateExtra(event.target.checked)}
                />
                Estimează și poziția camerei și FOV-ul (de la 3 repere; scoate bifa dacă știi unde e camera)
              </label>
            )}
            {alignResult && <p className={alignResult.warn ? "feature-calibration-warn" : "feature-calibration-ok"}>{alignResult.text}</p>}

            {sourceUrl ? (
              <canvas
                ref={canvasRef}
                width={FRAME_W}
                height={FRAME_H}
                className={`feature-calibration-canvas${mapTool === "align" ? " is-pick-mode" : ""}`}
                onClick={selectFeedReference}
                onKeyDown={(event) => {
                  if (mapTool === "align" && event.key === "Enter") setPendingAlignImage({ x: FRAME_W / 2, y: FRAME_H / 2 });
                }}
                role="button"
                tabIndex={0}
                aria-label="Feed-ul camerei; în modul calibrare apasă un reper, Enter alege centrul cadrului"
              />
            ) : (
              <div className="feature-feed-empty">Niciun feed. Apasă „Rulează videoclipul de test (mulțime)” sau încarcă o sursă.</div>
            )}

            {sourceUrl && (
              <div className="feature-row">
                {sourceKind === "video" && (
                  <button type="button" className="feature-button" onClick={togglePlayback}>
                    {videoPaused ? "▶ Redă" : "⏸ Pauză"}
                  </button>
                )}
                <span>{selectedResult ? `${selectedResult.valid_count} persoane pe hartă` : "Așteaptă primul rezultat FCI"}</span>
                <span>{selectedResult?.clipped ?? 0} excluse (în afara acoperirii)</span>
                {selectedResult?.inference_ms != null && <span>{Math.round(selectedResult.inference_ms)} ms / cadru</span>}
                {selectedResult?.error && <span className="feature-error">{selectedResult.error}</span>}
              </div>
            )}
          </section>
        </div>
      </div>
      <p className="feature-row">FCI analizează fișiere imagine/video încărcate local; nu există încă un conector direct pentru flux CCTV live. Detectările din fișiere nu reprezintă telemetrie reală de festival.</p>
    </section>
  );
}
