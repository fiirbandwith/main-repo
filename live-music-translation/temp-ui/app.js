/* booth-translator-service temporary UI client.
 * - Hydrates via GET /api/v1/booth/state before subscribing to the WS.
 * - Deduplicates lyric_segment events by payload.segment_id.
 * - Reconnects with exponential backoff (1s -> 2s -> 4s -> max 10s).
 */
const API = window.location.origin;
const WS_BASE = (location.protocol === "https:" ? "wss://" : "ws://") + location.host;

const $ = (id) => document.getElementById(id);
const dropzone = $("dropzone"), fileInput = $("fileInput");
const startBtn = $("startBtn"), stopBtn = $("stopBtn");
const teleprompter = $("teleprompter"), emptyHint = $("emptyHint");
const wsStatusEl = $("wsStatus");

let selectedFile = null;
let ws = null;
let wsBackoff = 1000;
let lastTrackId = null;
let seenSegmentIds = new Set();
let langMode = "both"; // both | en | ro

/* ------------------------------------------------------------------ */
/* File dropzone                                                       */
/* ------------------------------------------------------------------ */
dropzone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => setFile(fileInput.files[0]));
["dragover", "dragenter"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add("dragover"); })
);
["dragleave", "drop"].forEach((ev) =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); })
);
dropzone.addEventListener("drop", (e) => setFile(e.dataTransfer.files[0]));

function setFile(file) {
  if (!file) return;
  if (!/\.(wav|mp3)$/i.test(file.name)) { alert("Please choose a .wav or .mp3 file"); return; }
  selectedFile = file;
  dropzone.innerHTML = `<strong>✔ ${file.name}</strong><br><small>${(file.size / 1e6).toFixed(1)} MB — click to change</small>`;
  startBtn.disabled = false;
}

/* ------------------------------------------------------------------ */
/* Booth control                                                       */
/* ------------------------------------------------------------------ */
startBtn.addEventListener("click", async () => {
  if (!selectedFile) return;
  startBtn.disabled = true;
  const form = new FormData();
  form.append("file", selectedFile);
  form.append("stage_id", $("stageSelect").value);
  form.append("playback_speed", $("speedSelect").value);
  try {
    const res = await fetch(`${API}/api/v1/booth/simulate`, { method: "POST", body: form });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    const data = await res.json();
    stopBtn.disabled = false;
    setWsStatus(`Streaming "${data.filename}" (${data.duration_sec}s @ ${data.playback_speed}x)`);
  } catch (err) {
    alert("Stream failed: " + err.message);
    startBtn.disabled = false;
  }
});

stopBtn.addEventListener("click", async () => {
  try {
    await fetch(`${API}/api/v1/booth/stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage_id: $("stageSelect").value }),
    });
  } finally {
    stopBtn.disabled = true;
    startBtn.disabled = !selectedFile;
    setWsStatus("Stream stopped");
  }
});

/* ------------------------------------------------------------------ */
/* Language switch                                                     */
/* ------------------------------------------------------------------ */
document.querySelectorAll(".lang-switch button").forEach((btn) =>
  btn.addEventListener("click", () => {
    document.querySelectorAll(".lang-switch button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    langMode = btn.dataset.lang;
    applyLangMode();
  })
);

function applyLangMode() {
  teleprompter.querySelectorAll(".line").forEach((el) => {
    el.querySelector(".en").style.display = langMode === "ro" ? "none" : "";
    el.querySelector(".ro").style.display = langMode === "en" ? "none" : "";
  });
}

/* ------------------------------------------------------------------ */
/* State hydration + health polling                                   */
/* ------------------------------------------------------------------ */
async function hydrate() {
  try {
    const res = await fetch(`${API}/api/v1/booth/state?stage_id=${$("stageSelect").value}`);
    const state = await res.json();
    if (state.current_track) renderTrack(state.current_track);
    (state.recent_segments || []).forEach(appendSegment);
    setHealth(state.health);
  } catch (_) { /* service still booting */ }
}

function setHealth(health) {
  const pill = (id, status) => {
    const el = $(id);
    el.className = "pill " + (status === "ok" ? "ok" : status === "unknown" || status === "loading" ? "" : "bad");
    el.querySelector("b").textContent = status;
  };
  pill("pillLlama", health.llama_server);
  pill("pillWhisper", health.whisper);
  pill("pillUvr", health.uvr);
}

setInterval(async () => {
  try {
    const res = await fetch(`${API}/api/v1/booth/state?stage_id=${$("stageSelect").value}`);
    setHealth((await res.json()).health);
  } catch (_) { /* ignore */ }
}, 10000);

/* ------------------------------------------------------------------ */
/* WebSocket with exponential backoff                                 */
/* ------------------------------------------------------------------ */
function connectWS() {
  ws = new WebSocket(`${WS_BASE}/ws/v1/live-lyrics?stage_id=${$("stageSelect").value}`);
  ws.onopen = () => {
    wsBackoff = 1000;
    wsStatusEl.classList.add("live");
    setWsStatus("WebSocket: live");
  };
  ws.onmessage = (e) => {
    if (e.data === "pong") return;
    try { handleEvent(JSON.parse(e.data)); } catch (_) { /* ignore */ }
  };
  ws.onclose = () => {
    wsStatusEl.classList.remove("live");
    setWsStatus(`WebSocket: disconnected — retrying in ${wsBackoff / 1000}s`);
    setTimeout(connectWS, wsBackoff);
    wsBackoff = Math.min(wsBackoff * 2, 10000); // 1s -> 2s -> 4s -> max 10s
  };
  ws.onerror = () => ws.close();
}

function setWsStatus(text) { wsStatusEl.textContent = text; }

/* ------------------------------------------------------------------ */
/* Event rendering                                                     */
/* ------------------------------------------------------------------ */
function handleEvent(evt) {
  switch (evt.type) {
    case "track_detected":
      renderTrack(evt.payload);
      break;
    case "lyric_segment":
      if (seenSegmentIds.has(evt.payload.segment_id)) return; // dedup
      seenSegmentIds.add(evt.payload.segment_id);
      appendSegment(evt.payload);
      $("pillLatency").querySelector("b").textContent = evt.payload.latency_ms + " ms";
      break;
    case "stage_status":
      if (evt.payload.state === "instrumental") {
        showInstrumental();
      } else if (evt.payload.state === "error") {
        setWsStatus(evt.payload.message || "Audio processing failed");
        startBtn.disabled = false;
        stopBtn.disabled = true;
      } else if (evt.payload.state === "stopped") {
        setWsStatus(evt.payload.message || "Stream ended");
        startBtn.disabled = !selectedFile;
        stopBtn.disabled = true;
      }
      break;
  }
}

function renderTrack(track) {
  if (track.track_id !== lastTrackId) {
    lastTrackId = track.track_id;
    addDivider(`${track.title} — ${track.artist}`);
  }
  $("npTitle").textContent = track.title;
  $("npArtist").textContent = track.artist;
  const badge = $("npBadge");
  badge.hidden = false;
  badge.textContent = track.source + (track.confidence ? ` ${(track.confidence * 100).toFixed(0)}%` : "");
  const art = $("npArt");
  art.innerHTML = track.cover_art_url ? `<img src="${track.cover_art_url}" alt="cover" />` : "🎵";
}

function appendSegment(seg) {
  emptyHint?.remove();
  document.querySelector(".instrumental")?.remove();
  const div = document.createElement("div");
  div.className = "line";
  div.innerHTML = `
    <div class="raw">${escapeHtml(seg.raw_transcript)}</div>
    <div class="en">${escapeHtml(seg.translations.en)}</div>
    <div class="ro">${escapeHtml(seg.translations.ro)}</div>`;
  teleprompter.appendChild(div);
  applyLangMode();
  teleprompter.scrollTop = teleprompter.scrollHeight; // auto-scroll
}

function addDivider(label) {
  const div = document.createElement("div");
  div.className = "divider";
  div.textContent = label;
  teleprompter.appendChild(div);
}

function showInstrumental() {
  if (document.querySelector(".instrumental")) return;
  const div = document.createElement("div");
  div.className = "instrumental";
  div.innerHTML = `<div class="pulse"></div>Instrumental break / DJ drop…`;
  teleprompter.appendChild(div);
  teleprompter.scrollTop = teleprompter.scrollHeight;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ------------------------------------------------------------------ */
hydrate();
connectWS();