"use client";

import { useCallback, useEffect, useRef, useState, type MouseEvent } from "react";
import FestivalMap from "@/components/map/FestivalMap";
import type { FciCamera, FciMapOverlay, FciTelemetry, MapPoint } from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_FCI_API_URL || "http://localhost:8001").replace(/\/+$/, "");
const WS_URL = (process.env.NEXT_PUBLIC_FCI_WS_URL || "ws://localhost:8001/ws/telemetry").replace(/\/+$/, "");

export default function MachineVisionPanel() {
  const [cameras, setCameras] = useState<FciCamera[]>([]);
  const [telemetry, setTelemetry] = useState<FciTelemetry | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [connection, setConnection] = useState("Se conectează");
  const [error, setError] = useState<string | null>(null);
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [sourceKind, setSourceKind] = useState<"image" | "video" | null>(null);
  const [sourceName, setSourceName] = useState("");
  const [frameState, setFrameState] = useState("Alege o cameră și o sursă video/imagine.");
  const [confidence, setConfidence] = useState(0.25);
  const [mapTool, setMapTool] = useState<"position" | "fov" | "align" | null>(null);
  const [pendingFov, setPendingFov] = useState<MapPoint[]>([]);
  const [pendingAlignImage, setPendingAlignImage] = useState<MapPoint | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const sourceRev = useRef(0);
  const inFlight = useRef(false);

  const selectedCamera = cameras.find((camera) => camera.id === selectedId) ?? null;

  const refresh = useCallback(async () => {
    const [healthResponse, cameraResponse, telemetryResponse] = await Promise.all([
      fetch(`${API_BASE}/api/health`, { cache: "no-store" }),
      fetch(`${API_BASE}/api/cameras`, { cache: "no-store" }),
      fetch(`${API_BASE}/api/telemetry`, { cache: "no-store" })
    ]);
    if (!healthResponse.ok || !cameraResponse.ok || !telemetryResponse.ok) {
      throw new Error("Nu s-a putut citi starea serviciului FCI.");
    }
    const nextCameras = (await cameraResponse.json()) as FciCamera[];
    const nextTelemetry = (await telemetryResponse.json()) as FciTelemetry;
    setCameras(nextCameras);
    setTelemetry(nextTelemetry);
    setSelectedId((current) => current && nextCameras.some((camera) => camera.id === current)
      ? current
      : nextCameras[0]?.id ?? "");
    setConnection("Backend FCI conectat");
    setError(null);
  }, []);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnect: ReturnType<typeof setTimeout> | null = null;
    let poll: ReturnType<typeof setInterval> | null = null;
    let backoff = 1000;

    const load = async () => {
      try {
        await refresh();
      } catch (reason) {
        if (!disposed) {
          setConnection("Backend FCI offline");
          setError(reason instanceof Error ? reason.message : "Eroare necunoscută la conectarea FCI.");
        }
      }
    };

    const connect = () => {
      if (disposed) return;
      socket = new WebSocket(WS_URL);
      socket.onopen = () => {
        backoff = 1000;
        setConnection("Telemetrie live");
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
        setConnection("Se reconectează la telemetrie");
        reconnect = setTimeout(connect, backoff);
        backoff = Math.min(backoff * 2, 10000);
      };
    };

    void load();
    connect();
    poll = setInterval(load, 10000);
    return () => {
      disposed = true;
      if (reconnect) clearTimeout(reconnect);
      if (poll) clearInterval(poll);
      socket?.close();
    };
  }, [refresh]);

  useEffect(() => {
    setConfidence(selectedCamera?.detector.conf ?? 0.25);
  }, [selectedCamera]);

  useEffect(() => () => {
    if (sourceUrl) URL.revokeObjectURL(sourceUrl);
  }, [sourceUrl]);

  useEffect(() => {
    if (!sourceUrl || sourceKind !== "video" || !selectedCamera) return;
    let timer: ReturnType<typeof setInterval> | null = null;
    const capture = async () => {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      if (!video || !canvas || video.paused || video.ended || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || inFlight.current) return;
      inFlight.current = true;
      try {
        const context = canvas.getContext("2d");
        if (!context) throw new Error("Canvas-ul pentru captură nu este disponibil.");
        canvas.width = 960;
        canvas.height = 640;
        context.drawImage(video, 0, 0, canvas.width, canvas.height);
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
  }, [sourceKind, sourceUrl, selectedCamera]);

  const chooseSource = (file?: File) => {
    if (!file) return;
    const isVideo = file.type.startsWith("video/");
    const isImage = file.type.startsWith("image/");
    if (!isVideo && !isImage) {
      setError("Alege un fișier imagine sau video compatibil cu browserul.");
      return;
    }
    sourceRev.current += 1;
    setSourceUrl(URL.createObjectURL(file));
    setSourceKind(isVideo ? "video" : "image");
    setSourceName(file.name);
    setPendingAlignImage(null);
    setFrameState(isVideo ? "Video pregătit pentru analiză." : "Imagine pregătită pentru analiză.");
    setError(null);
    if (selectedCamera) {
      void saveCamera({ ...selectedCamera, source_mode: isVideo ? "video" : "image" }).catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Nu s-a putut salva tipul sursei.")
      );
    }
  };

  const sendStillImage = async () => {
    const image = imageRef.current;
    const canvas = canvasRef.current;
    if (!selectedCamera || !image || !canvas || !image.complete) return;
    const context = canvas.getContext("2d");
    if (!context) {
      setError("Canvas-ul pentru captură nu este disponibil.");
      return;
    }
    canvas.width = 960;
    canvas.height = 640;
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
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
    await refresh();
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

  const overlay: FciMapOverlay = { telemetry, cameras };

  return (
    <section className="feature-panel" aria-label="Machine Vision Festival Crowd Intelligence">
      <header className="feature-heading">
        <p className="feature-kicker">SIGURANȚĂ / MACHINE VISION</p>
        <h2>FESTIVAL CROWD INTELLIGENCE</h2>
        <p>{connection} · Camera, heatmap și cozi folosesc coordonatele hărții oficiale.</p>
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
            <button
              type="button"
              className="feature-button"
              disabled={!selectedCamera || !sourceUrl}
              onClick={() => { setPendingAlignImage(null); setMapTool("align"); }}
            >
              Calibrare cu repere
            </button>
            {mapTool === "fov" && (
              <>
                <span>{pendingFov.length} puncte FOV (minimum 3)</span>
                <button type="button" className="feature-button feature-button-primary" disabled={pendingFov.length < 3} onClick={() => void saveFov()}>
                  Salvează FOV
                </button>
                <button type="button" className="feature-button" onClick={() => { setMapTool(null); setPendingFov([]); }}>
                  Anulează
                </button>
              </>
            )}
            {mapTool === "align" && (
              <>
                <span>{pendingAlignImage ? "Punct feed selectat; alege aceeași locație pe hartă." : "Selectează un punct de reper în feed."}</span>
                <button
                  type="button"
                  className="feature-button"
                  onClick={() => { setMapTool(null); setPendingAlignImage(null); }}
                >
                  Închide calibrarea
                </button>
              </>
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

          <label className="feature-button feature-button-primary" htmlFor="fci-source">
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
            <video ref={videoRef} className="feature-video" src={sourceUrl} controls muted playsInline />
          )}
          {sourceUrl && sourceKind === "image" && (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img ref={imageRef} src={sourceUrl} alt="Sursă încărcată pentru analiza FCI" className="feature-source-image" onLoad={() => void sendStillImage().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Analiza imaginii a eșuat."))} />
              <button type="button" className="feature-button" onClick={() => void sendStillImage().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Analiza imaginii a eșuat."))}>Reanalizează imaginea</button>
            </>
          )}
          {sourceUrl && (
            <canvas
              ref={canvasRef}
              className={`feature-feed-canvas${mapTool === "align" ? " is-pick-mode" : ""}`}
              onClick={selectFeedReference}
              onKeyDown={(event) => {
                if (mapTool === "align" && event.key === "Enter") setPendingAlignImage({ x: 480, y: 320 });
              }}
              role="button"
              tabIndex={0}
              aria-label="Feed video; în modul calibrare selectează un reper, Enter alege centrul cadrului"
            />
          )}

          {telemetry?.queues.map((queue) => (
            <div className="feature-list-item" key={queue.zone_id}>
              <strong>{queue.zone_id}</strong>
              <span>{queue.count} persoane · ~{queue.est_wait_min.toFixed(1)} min</span>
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

        <div className="feature-map" aria-label="Heatmap și poziții FCI suprapuse pe harta festivalului">
          {mapTool && <div className="map-pick-instruction">Selectează pe harta oficială {mapTool === "position" ? "poziția camerei" : mapTool === "fov" ? "colțurile acoperirii FOV" : "punctul corespondent de calibrare"}.</div>}
          <FestivalMap machineVision={overlay} onMapPointPick={placeMapPoint} />
        </div>
      </div>
      <p className="feature-row">FCI analizează fișiere imagine/video încărcate local; nu există încă un conector direct pentru flux CCTV live. Detectările din fișiere nu reprezintă telemetrie reală de festival.</p>
    </section>
  );
}
