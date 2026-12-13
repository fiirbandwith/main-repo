# Harta repository-ului și integrarea funcționalităților

## Scop

Acest repository adună aplicația web BEACH, PLEASE! și două proiecte tehnice care trebuie să-i completeze interfața:

1. **Live Music Translation** — versuri live, identificare melodie și traducere EN/RO.
2. **Machine Vision / Festival Crowd Intelligence (FCI)** — detectarea și telemetria mulțimii.

Obiectivul este ca funcționalitățile să poată fi accesate din webapp. Serviciile Python/AI rămân servicii distincte; integrarea în interfață nu trebuie să importe dependențele lor ML în Next.js sau să presupună că backend-urile sunt disponibile în mediul de dezvoltare al agenților.

## Structura Git: important înainte de orice update

În configurația curentă, directoarele de mai jos sunt conținutul unui singur checkout Git, nu clone independente:

| Director | Rol | Repository Git separat acum? |
|---|---|---|
| `webapp/beach-please-ops/` | Webapp-ul Next.js și backend-ul FastAPI de bază | Nu |
| `live-music-translation/` | Serviciul de versuri live și UI-ul temporar | Nu |
| `machine-vision/` | Serviciul FCI și frontend-ul său | Nu |

Scriptul de update declară direct URL-urile publice ale repository-ului rădăcină și ale proiectului `live-music-translation`, deci nu depinde de aliasurile configurate local în `.git/config`. Branch-urile publice sunt fetch-uite în referințe locale numite `main-repo/*` și `live-music-translation/*`. Acest fetch **nu** face din folderul `live-music-translation/` un submodule și nu unește automat branch-ul proiectului în repository-ul rădăcină. `machine-vision/` nu are remote separat: conținutul lui este actualizat odată cu repository-ul rădăcină.

Verifică `git status --short --branch` și `git branch --all` înainte de update. Scriptul [`Update-Repositories.ps1`](../scripts/Update-Repositories.ps1) fetch-uiește sursele publice declarate în fișier. Fast-forward-ul repository-ului rădăcină se face doar pe branch-ul `main`, doar când working tree-ul este curat și doar dacă istoricul permite fast-forward. Checkout-urile Git suplimentare, dacă există, sunt fetch-uite și actualizate după upstream-ul lor, tot numai dacă sunt curate și fast-forward. Branch-urile de lucru, branch-urile divergente și modificările locale sunt păstrate.

## Harta proiectelor

### 1. Webapp — `webapp/beach-please-ops/`

- `desktop-web/`: Next.js App Router, React, TypeScript. Pagina publică și panoul de organizatori sunt aici.
- `desktop-web/src/app/ops/page.tsx`: compune panoul operatorilor și deține starea comună pentru ferestrele existente.
- `desktop-web/src/components/windows/`: ferestrele CCTV, heatmap, alerte AI, CMS etc.
- `desktop-web/src/lib/api.ts`: client REST al backend-ului principal.
- `desktop-web/src/lib/useOpsSocket.ts`: clientul WebSocket existent pentru `/ws/ops`.
- `desktop-web/src/types/festival.ts`: tipuri comune pentru datele aplicației.
- `backend/app/`: API FastAPI principal, persistență, WebSocket `/ws/ops`, CCTV și analiză AI existente.
- `shared/contracts.json`: contracte de integrare existente; verifică-l înainte de a inventa un contract comun nou.
- `desktop-web/.env.example` și `backend/.env.example`: exemple de configurare. Nu copia valori secrete și nu modifica fișiere `.env` locale.

Frontend-ul se conectează deja la backend-ul principal pe `NEXT_PUBLIC_API_URL` (implicit portul 8000) și `NEXT_PUBLIC_WS_URL` (`/ws/ops`). `ops/page.tsx` încarcă date CMS, heatmap, camere și alerte; fereastra CCTV interoghează API-ul principal. Păstrează aceste contracte funcționale.

### 2. Live Music Translation — `live-music-translation/`

- `backend/app/`: serviciu FastAPI autonom pentru simularea audio, identificarea track-ului, versuri sincronizate/ASR și traducere.
- `backend/app/api/routes_booth.py`: rutele REST pentru booth.
- `backend/app/api/ws_lyrics.py`: canalul WebSocket de versuri.
- `backend/app/schemas.py`: payload-urile API/WebSocket.
- `temp-ui/`: interfață temporară a serviciului, nu aplicația finală.
- `docs/AGENTS.md`, `docs/ARCHITECTURE_AND_PLAN.md` și `docs/openapi.json`: contractul de integrare și documentația serviciului.

Contractul de integrare documentat:

- REST: `GET /api/v1/booth/state?stage_id=<id>`, `POST /api/v1/booth/simulate`, `POST /api/v1/booth/stop`, `GET /api/v1/booth/audio?stage_id=<id>` (muzica opțională din `/live-lyrics`).
- WebSocket: `/ws/v1/live-lyrics?stage_id=<id>`.
- Evenimente: `track_detected`, `lyric_segment`, `stage_status`.
- Configurația web documentată pentru integrare: `NEXT_PUBLIC_LYRICS_API_URL` și `NEXT_PUBLIC_LYRICS_WS_URL`.
- Încărcarea stării inițiale precedă abonarea la WebSocket; deduplică segmentele după `payload.segment_id` și implementează reconectarea conform documentației serviciului.

Nu muta Python/audio/LLM/Whisper/ONNX în webapp. Tratează indisponibilitatea serviciului ca stare vizibilă în UI; nu afișa versuri fabricate ca și cum ar fi live.

### 3. Machine Vision — `machine-vision/`

- `backend/fci/api.py`: `create_router()` oferă API-ul modular și acceptă un prefix.
- `backend/fci/store.py`, `pipeline.py`, `geometry.py`, `detector.py`, `p2pnet.py`: state, pipeline, calibrare și detecție.
- `backend/main.py`: serviciul FCI autonom.
- `frontend/index.html`: UI autonom al FCI.
- `README.md`: instalare, API, modelul de date și opțiunile de integrare.

Contractul API FCI din cod/README include. Pentru evitarea conflictului cu backend-ul BEACH de pe portul `8000`, pornește FCI pe `8001` implicit:

- REST: `http://localhost:8001/api/health`, `http://localhost:8001/api/cameras`, `http://localhost:8001/api/cameras/{id}/frame`, `http://localhost:8001/api/cameras/{id}/detections`, `http://localhost:8001/api/telemetry`.
- WebSocket: `ws://localhost:8001/ws/telemetry` (poate primi `tracks=true`).
- În acest serviciu, payload-urile și coordonatele sunt specifice FCI. Nu le confunda cu tipurile API pentru CCTV din webapp-ul principal.

Webapp-ul are deja implementări CCTV/AI proprii în `webapp/beach-please-ops/backend/app/` și contracte existente în `/api/v1/cctv` și `/ws/ops`. Agentul trebuie să păstreze aceste funcții și să explice explicit dacă noua UI folosește un serviciu FCI separat sau un adaptor aprobat. Nu suprascrie rutele/tipurile existente și nu adăuga dependențe YOLO/PyTorch/OpenCV în backend-ul principal doar pentru a simplifica integrarea.

## Recomandări pentru interfața unificată

1. Adaugă funcționalitățile ca module UI dedicate sub `desktop-web/src/` și păstrează API adapter/hook și tipurile fiecărei funcționalități lângă modulul său.
2. Folosește origini configurabile pentru servicii. Live Lyrics folosește variabilele documentate mai sus. Pentru FCI, folosește separat `NEXT_PUBLIC_FCI_API_URL` (implicit `http://localhost:8001`) și `NEXT_PUBLIC_FCI_WS_URL` (implicit `ws://localhost:8001/ws/telemetry`); nu reutiliza URL-ul backend-ului principal fără un adaptor demonstrat.
3. Nu modifica fișiere `.env` locale, nu include chei sau date de autentificare în cod și nu introduce fallback-uri care prezintă date fictive ca rezultate live.
4. UI-ul trebuie să distingă cel puțin stările de conectare, încărcare, eroare/serviciu offline și date reale disponibile. Nu bloca panoul existent dacă unul dintre serviciile opționale lipsește.
5. Orice modificare la navigația comună, `ops/page.tsx`, tipuri globale, CSS global sau config partajat are un singur proprietar, stabilit în runbook-ul de lucru paralel.

## Limitarea mediului și criteriul de predare

Backend-urile de traducere și machine vision nu pot rula pe computerele agenților Claude. Agenții nu trebuie să pornească `uvicorn`, modele, GPU/inferență, fluxuri video/audio sau teste care necesită aceste servicii. Nu trebuie să declare integrarea end-to-end verificată. Predarea se termină cu raportul `READY_FOR_MANUAL_TEST`, lista serviciilor/variabilelor necesare, pașii de pornire pentru un calculator cu backend și orice limitări rămase.
