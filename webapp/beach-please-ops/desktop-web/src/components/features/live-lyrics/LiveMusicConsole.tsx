"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

const API_BASE = (process.env.NEXT_PUBLIC_LYRICS_API_URL || "http://localhost:8090").replace(/\/+$/, "");
const MAX_FILE_BYTES = 250 * 1024 * 1024;

type QueueItem = {
  id: string;
  stage_id: string;
  filename: string;
  status: "queued" | "playing" | "completed";
  position: number;
  duration_sec: number;
  playback_speed: number;
  audio_url: string;
  created_at: string;
};

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      detail = response.statusText || detail;
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export default function LiveMusicConsole() {
  const [stageId, setStageId] = useState("main-stage");
  const [playbackSpeed, setPlaybackSpeed] = useState(1);
  const [items, setItems] = useState<QueueItem[]>([]);
  const [connection, setConnection] = useState("Se conectează la Live Lyrics");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const orderedItems = useMemo(
    () => [...items].sort((a, b) => a.position - b.position),
    [items]
  );
  const queuedItems = useMemo(
    () => orderedItems.filter((item) => item.status === "queued"),
    [orderedItems]
  );
  const activeItem = orderedItems.find((item) => item.status === "playing") ?? null;

  const refreshQueue = useCallback(async () => {
    const response = await requestJson<{ items: QueueItem[] }>(
      `/api/v1/booth/queue?stage_id=${encodeURIComponent(stageId)}`
    );
    setItems(response.items);
    setConnection("Consola conectată");
    setError(null);
  }, [stageId]);

  useEffect(() => {
    let disposed = false;
    const refresh = async () => {
      try {
        await refreshQueue();
      } catch (reason) {
        if (!disposed) {
          setConnection("Serviciul Live Lyrics offline");
          setError(reason instanceof Error ? reason.message : "Eroare la încărcarea cozii.");
        }
      }
    };
    void refresh();
    const timer = setInterval(refresh, 3000);
    return () => {
      disposed = true;
      clearInterval(timer);
    };
  }, [refreshQueue]);

  const queuePath = `/api/v1/booth/queue`;

  const uploadFiles = async (files: FileList | null) => {
    if (!files?.length) return;
    setBusy(true);
    setUploadStatus("");
    try {
      const selected = Array.from(files);
      for (let index = 0; index < selected.length; index += 1) {
        const file = selected[index];
        if (!/\.(mp3|wav)$/i.test(file.name)) {
          throw new Error(`${file.name}: sunt acceptate doar fișiere MP3 sau WAV.`);
        }
        if (file.size > MAX_FILE_BYTES) {
          throw new Error(`${file.name}: limita este de 250 MiB per fișier.`);
        }
        const form = new FormData();
        form.append("file", file);
        form.append("stage_id", stageId);
        await requestJson<{ stage_id: string; item: QueueItem }>(queuePath, { method: "POST", body: form });
        setUploadStatus(`Adăugat ${index + 1}/${selected.length}: ${file.name}`);
      }
      await refreshQueue();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Încărcarea nu a reușit.");
    } finally {
      setBusy(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const startItem = async (itemId?: string) => {
    setBusy(true);
    try {
      await requestJson(`${queuePath}/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage_id: stageId, item_id: itemId ?? null, playback_speed: playbackSpeed })
      });
      await refreshQueue();
      setUploadStatus("Redarea a fost pornită. Participanții văd versurile la /live-lyrics.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut porni coada.");
    } finally {
      setBusy(false);
    }
  };

  const restartItem = async (itemId: string) => {
    setBusy(true);
    try {
      await requestJson(`${queuePath}/${encodeURIComponent(itemId)}/restart`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage_id: stageId, playback_speed: playbackSpeed })
      });
      await refreshQueue();
      setUploadStatus("Piesa a fost repornită.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut reporni piesa.");
    } finally {
      setBusy(false);
    }
  };

  const controlQueue = async (action: "stop" | "skip") => {
    setBusy(true);
    try {
      await requestJson(`${queuePath}/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage_id: stageId })
      });
      await refreshQueue();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Comanda nu a reușit.");
    } finally {
      setBusy(false);
    }
  };

  const removeItem = async (itemId: string) => {
    setBusy(true);
    try {
      await requestJson(
        `${queuePath}/${encodeURIComponent(itemId)}?stage_id=${encodeURIComponent(stageId)}`,
        { method: "DELETE" }
      );
      await refreshQueue();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut șterge elementul.");
    } finally {
      setBusy(false);
    }
  };

  const moveItem = async (itemId: string, direction: -1 | 1) => {
    const from = queuedItems.findIndex((item) => item.id === itemId);
    const to = from + direction;
    if (from < 0 || to < 0 || to >= queuedItems.length) return;
    const next = [...queuedItems];
    [next[from], next[to]] = [next[to], next[from]];
    setBusy(true);
    try {
      await requestJson(`${queuePath}/order`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ stage_id: stageId, item_ids: next.map((item) => item.id) })
      });
      await refreshQueue();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Nu s-a putut reordona coada.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="feature-panel" aria-label="Consolă organizator pentru muzică live">
      <header className="feature-heading">
        <p className="feature-kicker">ORGANIZATORI / INPUT AUDIO</p>
        <h2>CONSOLĂ MUZICĂ LIVE</h2>
        <p>Încarcă setul audio pentru simulare. Coada este partajată și păstrată de serviciu până la ștergere.</p>
      </header>

      <div className="feature-card" style={{ alignItems: "flex-start", flexDirection: "column" }}>
        <div className="feature-form">
          <label htmlFor="lyrics-stage">Scenă</label>
          <select id="lyrics-stage" className="feature-select" value={stageId} onChange={(event) => setStageId(event.target.value)}>
            <option value="main-stage">Scena principală</option>
            <option value="techno-tent">Techno Tent</option>
          </select>
          <label htmlFor="lyrics-speed">Viteză simulare</label>
          <select
            id="lyrics-speed"
            className="feature-select"
            value={playbackSpeed}
            onChange={(event) => setPlaybackSpeed(Number(event.target.value))}
          >
            <option value={1}>1.0× timp real</option>
            <option value={1.5}>1.5×</option>
            <option value={2}>2.0× demo</option>
          </select>
          <button type="button" className="feature-button feature-button-primary" onClick={() => fileInput.current?.click()} disabled={busy}>
            Adaugă MP3 / WAV
          </button>
          <input
            ref={fileInput}
            type="file"
            accept=".mp3,.wav,audio/mpeg,audio/wav"
            multiple
            hidden
            onChange={(event) => void uploadFiles(event.target.files)}
          />
        </div>
        <div className="feature-row">
          <span>{connection}</span>
          <span>Limită 250 MiB per fișier</span>
          <span>Coada păstrată la repornire</span>
        </div>
        {uploadStatus && <p role="status">{uploadStatus}</p>}
        {error && <p className="feature-error" role="alert">{error}</p>}
      </div>

      <div className="feature-card" style={{ alignItems: "flex-start", flexDirection: "column" }}>
        <h2>Acum în redare</h2>
        {activeItem ? (
          <>
            <p>{activeItem.filename} · {activeItem.duration_sec.toFixed(1)} s · {activeItem.playback_speed.toFixed(1)}×</p>
            <audio controls src={`${API_BASE}${activeItem.audio_url}`} aria-label={`Previzualizare ${activeItem.filename}`} />
          </>
        ) : (
          <p>Nu există o piesă în redare. Piesele finalizate pot fi repornite sau șterse.</p>
        )}
        <div className="feature-form">
          <button
            type="button"
            className="feature-button feature-button-primary"
            disabled={busy || Boolean(activeItem) || orderedItems.every((item) => item.status !== "queued")}
            onClick={() => void startItem()}
          >
            Pornește următoarea piesă
          </button>
          <button type="button" className="feature-button" disabled={busy || !activeItem} onClick={() => void controlQueue("stop")}>
            Oprește (păstrează în coadă)
          </button>
          <button type="button" className="feature-button" disabled={busy || !activeItem} onClick={() => void controlQueue("skip")}>
            Skip
          </button>
        </div>
      </div>

      <div className="feature-card" style={{ alignItems: "stretch", flexDirection: "column" }}>
        <h2>Coada scenei · {orderedItems.length} piese</h2>
        {orderedItems.length ? (
          <ol className="feature-list">
            {orderedItems.map((item, index) => (
              <li className="feature-list-item" key={item.id}>
                <span>
                  <strong>{index + 1}. {item.filename}</strong>
                  <small className="queue-item-meta">
                    {item.status === "playing" ? "ÎN REDARE" : item.status === "completed" ? "FINALIZATĂ" : "ÎN AȘTEPTARE"}
                    {" · "}{item.duration_sec.toFixed(1)} s
                  </small>
                </span>
                <span className="feature-form">
                  {item.status === "queued" && (
                    <>
                      <button type="button" className="feature-button" disabled={busy || Boolean(activeItem)} onClick={() => void startItem(item.id)}>Redă acum</button>
                      <button
                        type="button"
                        className="feature-button"
                        disabled={busy || queuedItems[0]?.id === item.id}
                        onClick={() => void moveItem(item.id, -1)}
                        aria-label={`Mută ${item.filename} în sus`}
                      >↑</button>
                      <button
                        type="button"
                        className="feature-button"
                        disabled={busy || queuedItems[queuedItems.length - 1]?.id === item.id}
                        onClick={() => void moveItem(item.id, 1)}
                        aria-label={`Mută ${item.filename} în jos`}
                      >↓</button>
                    </>
                  )}
                  {item.status === "completed" && (
                    <button
                      type="button"
                      className="feature-button"
                      disabled={busy || Boolean(activeItem)}
                      onClick={() => void restartItem(item.id)}
                    >Repornește</button>
                  )}
                  <button type="button" className="feature-button" disabled={busy || item.status === "playing"} onClick={() => void removeItem(item.id)}>Șterge</button>
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p>Coada este goală. Adaugă fișiere audio pentru a simula inputul consolei DJ.</p>
        )}
      </div>
      <p className="feature-row">Serviciul de control nu are autentificare; folosește-l numai într-o rețea locală de încredere.</p>
    </section>
  );
}
