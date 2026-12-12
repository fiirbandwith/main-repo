"use client";

import { useEffect, useRef, useState } from "react";

type Track = {
  track_id: string;
  title: string;
  artist: string;
  cover_art_url?: string | null;
  source: string;
};

type Segment = {
  segment_id: string;
  track_id?: string | null;
  start_sec: number;
  end_sec: number;
  detected_language: string;
  raw_transcript: string;
  translations: { en: string; ro: string };
  lyrics_source?: string | null;
  translation_source?: string | null;
};

type BoothState = {
  is_playing: boolean;
  current_track: Track | null;
  recent_segments: Segment[];
  health: { llama_server: string; whisper: string; uvr: string };
};

type WsEvent =
  | { type: "track_detected"; payload: Track }
  | { type: "lyric_segment"; payload: Segment }
  | { type: "stage_status"; payload: { state: string; message?: string } };

const API_BASE = (process.env.NEXT_PUBLIC_LYRICS_API_URL || "http://localhost:8090").replace(/\/+$/, "");
const WS_BASE = (process.env.NEXT_PUBLIC_LYRICS_WS_URL || "ws://localhost:8090").replace(/\/+$/, "");

export default function LiveLyrics() {
  const [track, setTrack] = useState<Track | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [language, setLanguage] = useState<"ro" | "en">("ro");
  const [connection, setConnection] = useState("Se conectează");
  const [stageState, setStageState] = useState("stopped");
  const [health, setHealth] = useState<BoothState["health"] | null>(null);
  const [stageId, setStageId] = useState("main-stage");
  const seen = useRef(new Set<string>());

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let healthTimer: ReturnType<typeof setInterval> | null = null;
    let backoff = 1000;
    seen.current.clear();
    setTrack(null);
    setSegments([]);
    setHealth(null);
    setStageState("stopped");
    setConnection("Se conectează");

    const acceptSegment = (segment: Segment) => {
      if (seen.current.has(segment.segment_id)) return;
      seen.current.add(segment.segment_id);
      setSegments((previous) => [...previous, segment].slice(-50));
    };

    const hydrate = async () => {
      try {
        const response = await fetch(
          `${API_BASE}/api/v1/booth/state?stage_id=${encodeURIComponent(stageId)}`,
          { cache: "no-store" }
        );
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const state = (await response.json()) as BoothState;
        if (disposed) return;
        setTrack(state.current_track);
        setHealth(state.health);
        setStageState(state.is_playing ? "playing" : "stopped");
        seen.current.clear();
        state.recent_segments.forEach(acceptSegment);
        setConnection("Conectat");
      } catch {
        if (!disposed) setConnection("Serviciul de versuri este indisponibil");
      }

      if (!disposed) connect();
    };

    const connect = () => {
      if (disposed) return;
      socket = new WebSocket(
        `${WS_BASE}/ws/v1/live-lyrics?stage_id=${encodeURIComponent(stageId)}`
      );
      socket.onopen = () => {
        backoff = 1000;
        setConnection("Live");
      };
      socket.onmessage = (message) => {
        if (message.data === "pong") return;
        try {
          const event = JSON.parse(message.data) as WsEvent;
          if (event.type === "track_detected") {
            setTrack(event.payload);
            setStageState("playing");
          } else if (event.type === "lyric_segment") {
            acceptSegment(event.payload);
            setStageState("playing");
          } else if (event.type === "stage_status") {
            setStageState(event.payload.state);
          }
        } catch {
          setConnection("Actualizare live invalidă");
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (disposed) return;
        setConnection("Reconectare");
        reconnectTimer = setTimeout(connect, backoff);
        backoff = Math.min(backoff * 2, 10000);
      };
    };

    const refreshHealth = async () => {
      try {
        const response = await fetch(
          `${API_BASE}/api/v1/booth/state?stage_id=${encodeURIComponent(stageId)}`,
          { cache: "no-store" }
        );
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const state = (await response.json()) as BoothState;
        if (!disposed) setHealth(state.health);
      } catch {
        if (!disposed) setConnection("Serviciul de versuri este indisponibil");
      }
    };

    void hydrate();
    healthTimer = setInterval(refreshHealth, 15000);
    return () => {
      disposed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (healthTimer) clearInterval(healthTimer);
      socket?.close();
    };
  }, [stageId]);

  const currentSegment = [...segments].reverse().find(
    (segment) => !track || !segment.track_id || segment.track_id === track.track_id
  ) ?? null;
  const currentText = currentSegment
    ? currentSegment.translations[language] || currentSegment.raw_transcript
    : null;

  return (
    <section className="live-lyrics-page">
      <header className="feature-heading">
        <p className="feature-kicker">BEACH, PLEASE! / LIVE STAGE</p>
        <h1>VERSURI LIVE</h1>
        <p>Urmărește versurile traduse în timp real pe scena selectată.</p>
        <label className="lyrics-stage-picker" htmlFor="lyrics-stage-picker">Scenă
          <select id="lyrics-stage-picker" className="feature-select" value={stageId} onChange={(event) => setStageId(event.target.value)}>
            <option value="main-stage">Scena principală</option>
            <option value="techno-tent">Techno Tent</option>
          </select>
        </label>
      </header>

      <div className="lyrics-now-playing">
        {track?.cover_art_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={track.cover_art_url} alt="" className="lyrics-cover" />
        ) : (
          <div className="lyrics-cover lyrics-cover-empty" aria-hidden="true">♫</div>
        )}
        <div className="lyrics-track-copy">
          <span className={`service-indicator ${stageState === "playing" ? "is-live" : ""}`}>
            {stageState === "instrumental" ? "PAUZĂ INSTRUMENTALĂ" : stageState === "playing" ? "ACUM LIVE" : "ÎN AȘTEPTARE"}
          </span>
          <h2>{track?.title || "Nicio piesă identificată"}</h2>
          <p>{track?.artist || "Versurile vor apărea aici când începe transmisia."}</p>
        </div>
        <div className="lyrics-controls">
          <span className="lyrics-connection">{connection}</span>
          <div className="lyrics-language" aria-label="Limba versurilor">
            <button type="button" aria-pressed={language === "ro"} onClick={() => setLanguage("ro")}>RO</button>
            <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>EN</button>
          </div>
        </div>
      </div>

      <div className="lyrics-focus" aria-live="polite" aria-atomic="true">
        {currentText ? (
          <>
            <span className="feature-kicker">{currentSegment?.lyrics_source === "lrc" ? "VERSURI SINCRONIZATE" : "TRANSCRIERE LIVE"}</span>
            <p>{currentText}</p>
            {currentSegment?.translation_source === "none" && <small>Traducere indisponibilă; este afișat textul detectat.</small>}
          </>
        ) : (
          <p className="lyrics-empty">{stageState === "instrumental" ? "Moment instrumental" : "Așteptăm următoarele versuri…"}</p>
        )}
      </div>

      <details className="lyrics-history">
        <summary>Versuri recente ({segments.length})</summary>
        <ol>
          {segments.map((segment) => (
            <li key={segment.segment_id}>
              <span>{segment.translations[language] || segment.raw_transcript}</span>
              <small>{Math.floor(segment.start_sec / 60)}:{String(Math.floor(segment.start_sec % 60)).padStart(2, "0")}</small>
            </li>
          ))}
        </ol>
      </details>

      <footer className="lyrics-health" aria-label="Stare serviciu">
        <span>Traducere: {health?.llama_server || "—"}</span>
        <span>Transcriere: {health?.whisper || "—"}</span>
        <span>Audio: {health?.uvr || "—"}</span>
      </footer>
    </section>
  );
}
