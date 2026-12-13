# BEACH, PLEASE! — Panou Organizatori & Sistem Operațional Festival (Full-Stack Modular)

Acest proiect transformă prototipul static `index.html` (**BEACH, PLEASE! — Panou Organizatori**) într-un **sistem full-stack modular, funcțional în timp real**, construit exact pe arhitectura cerută și pregătit să fie combinat cu alte module/proiecte într-un proiect final unificat.

---

## 1. Arhitectura & Stack-ul Tehnologic

## Acces unificat

Aplicația `desktop-web` este acum portalul unificat Next.js:

- `http://localhost:3000/` — experiența publică pentru participanți
- `http://localhost:3000/harta` — harta publică
- `http://localhost:3000/live-lyrics` — versurile live EN/RO pentru participanți
- `http://localhost:3000/ops` — panoul de comandă al organizatorilor

| Strat (Layer) | Tehnologie Aleasă | Rol în Proiect & Director |
| :--- | :--- | :--- |
| **Desktop Web** | **Next.js (App Router + TypeScript)** | Portalul public pentru participanți și panoul operatorilor cu ferestrele operaționale și modulele opționale de muzică live / crowd intelligence. (`desktop-web/`) |
| **Mobile Teren** | **React Native + Expo (SDK 58)** | Aplicație mobilă pentru echipele din teren (stewarzi, securitate, coordonatori zone) cu hartă densități live, alerte AI și program. (`mobile-app/`) |
| **Backend Local** | **FastAPI + Uvicorn (Python)** | API REST modular + server WebSockets + orchestrare AI + adaptor bază de date. (`backend/`) |
| **AI** | **Alertă AI** | Generarea recomandărilor AI de securitate (`#llm-analysis-container`). (`backend/app/ai/`) |
| **Database** | **Supabase Free (PostgreSQL + Realtime)** | Persistență în cloud + Row-Level Security + Realtime subscriptions, cu **fallback automat local JSON** (`backend/data/local_state.json`) dacă nu sunt configurate cheile Supabase. (`supabase/`) |
| **Real-time** | **WebSockets (`/ws/ops`)** | Sincronizare instantanee bi-direcțională între Desktop, Mobile, modulul AI și alte sub-proiecte conectate. (`backend/app/ws/`) |
| **Maps** | **MapLibre GL JS** | Hartă interactivă a perimetrului festivalului din Costinești (`[28.6368, 43.9476]`) cu strat GeoJSON heatmap + mod schiță tactică offline. (`desktop-web/src/components/windows/HeatmapWindow.tsx`) |
| **Hosting Opțional** | **Vercel** | Configurare pregătită (`desktop-web/vercel.json`) pentru publicarea interfeței web. |

---

## 2. Structura Modulară a Proiectului

```text
beach-please-ops/
├── README.md                                  # Documentația completă a sistemului
├── docker-compose.yml                         # Pornire rapidă opțională cu Docker
├── .env.example                               # Template variabile de mediu globale
├── shared/
│   ├── contracts.json                         # Contracte JSON & evenimente WS pentru integrare cu alte proiecte
│   └── festival_seed.json                     # Datele inițiale exacte din index.html
├── supabase/
│   ├── migrations/
│   │   └── 001_init_schema.sql                # Tabele PostgreSQL, politici RLS și Supabase Realtime
│   └── seed.sql                               # Date inițiale (Program, Repere, Zone, Ghid, Heatmap)
├── backend/                                   # Server FastAPI local + WebSockets
│   ├── requirements.txt
│   ├── run.py
│   └── app/
│       ├── main.py                            # App factory modular & WebSocket /ws/ops
│       ├── core/
│       │   ├── config.py                      # Configurare Pydantic Settings
│       │   └── security.py                    # Autentificare X-Module-Key pentru module externe
│       ├── models/
│       │   └── schemas.py                     # Modele de date Pydantic v2
│       ├── db/
│       │   └── repository.py                  # Adaptor hibrid Supabase Free + fallback local JSON
│       ├── ws/
│       │   └── manager.py                     # ConnectionManager WebSockets
│       ├── ai/
│       │   └── crowd_advisor.py               # Modul Analiză AI Aglomerație & Recomandări Securitate
│       └── api/v1/
│           ├── router.py                      # Agregare routere modulare
│           ├── cms.py                         # Fereastra 1–4: Program, Repere, Zone, Ghid
│           ├── heatmap.py                     # Fereastra 6: Hartă & Heatmap densități
│           ├── ai_alerts.py                   # Fereastra 5: Alertă AI (LLM / Heuristic Advisor)
│           ├── feedback.py                    # Feedback Live al participanților (Pulse & Quality Check)
│           └── integration.py                 # API Federat pentru combinarea cu alte proiecte
├── desktop-web/                               # Aplicația Desktop Next.js
│   ├── vercel.json
│   └── src/
│       ├── app/                               # Layout, pagină principală, globals.css (tema din index.html)
│       ├── lib/                               # api.ts, supabase.ts, useOpsSocket.ts
│       └── components/
│           ├── SidebarNav.tsx                 # Meniu stânga + ceas live + SALVEAZĂ PE SITE ✓
│           ├── CmsToolbar.tsx                 # Backup JSON & Resetare la inițial
│           └── windows/                       # Cele 7 ferestre decuplate ca module React independente
└── mobile-app/                                # Aplicația Mobilă React Native + Expo
    └── src/
        ├── theme/tokens.ts                    # Aceeași temă vizuală dark brutalistă
        ├── services/apiClient.ts              # Client REST + WebSocket
        ├── components/FestivalMapCard.tsx     # Hartă & controale rapide densitate din teren
        └── App.tsx                            # Navigație mobilă (Hartă, Alertă AI, Program)
```

---

## 3. Ghid de Instalare și Pornire Locală

### Pasul 1: Pornirea Backend-ului FastAPI + AI (Port `8000`)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python run.py
```
* **Documentație interactivă Swagger UI:** `http://localhost:8000/docs`
* **Health Check:** `http://localhost:8000/health`
* **Notă Supabase Free:** Dacă lași `SUPABASE_URL` și `SUPABASE_KEY` goale în `backend/.env`, backend-ul pornește imediat folosind `backend/data/local_state.json`. Când creezi un proiect gratuit pe [supabase.com](https://supabase.com), rulezi `supabase/migrations/001_init_schema.sql` și `supabase/seed.sql` în SQL Editor și completezi cheile în `.env`.

### Pasul 2: Pornirea Interfeței Desktop Next.js (Port `3000`)

```bash
cd desktop-web
npm install
cp .env.example .env.local
npm run dev
```
Accesează **`http://localhost:3000`** în browser. Vei vedea exact designul din `index.html` cu toate cele 7 ferestre conectate live la FastAPI prin REST și WebSockets.

Harta publică folosește MapLibre ca fundal temporar. Pentru a înlocui fundalul cu un PNG georeferențiat, adaugă imaginea în `desktop-web/public/` și setează `NEXT_PUBLIC_FESTIVAL_MAP_IMAGE_URL` (de exemplu, `/maps/festival.png`) în `desktop-web/.env.local`. PNG-ul trebuie să corespundă limitelor GPS din `festival_map_studio_project.json`; zonele, traseele, camerele și POI-urile rămân aceleași peste ambele tipuri de fundal.

## Live Lyrics și Machine Vision în aplicația unificată

Interfața Next.js integrează serviciile opționale fără a muta serviciile Python/AI în backend-ul principal:

- `/live-lyrics` — ecran public simplificat cu piesa curentă și versurile EN/RO. Butonul opțional **♫ Muzică** (oprit implicit) redă piesa scenei, sincronizată cu versurile.
- `/ops` → **Consolă Muzică Live** — coadă partajată MP3/WAV pentru simularea inputului audio; coada și fișierele sunt păstrate de serviciul Live Lyrics până când operatorul șterge elementele. Limită: 250 MiB per fișier.
- `/ops` → **Crowd Intelligence** — camere, analiză cadru/video, densitate, cozi și heatmap FCI suprapus peste harta festivalului.
- `/harta` rămâne harta publică. Feed-urile și detecțiile individuale sunt doar în panoul operatorilor.

Pornește serviciile opționale separat:

```powershell
# FCI
cd machine-vision\backend
uvicorn main:app --host 0.0.0.0 --port 8001

# Live Lyrics (alt terminal)
cd live-music-translation\backend
.\start_all.bat
```

În `desktop-web/.env.local`, configurează originea Live Lyrics pe `http://localhost:8090` / `ws://localhost:8090` și FCI pe `http://localhost:8001` / `ws://localhost:8001/ws/telemetry`. Pentru folosirea din alt dispozitiv, înlocuiește `localhost` cu adresa serverului accesibilă în rețeaua locală.

Coordonatele de hartă folosesc `festival_map_studio_project.json` (1400×920) și limitele GPS definite acolo; coordonatele feed-ului unei camere rămân separate. Nu publica endpoint-urile operatorilor sau serviciile fără autentificare pe internet: această integrare presupune o rețea locală de încredere.

### Verificare manuală

1. Pornește backend-ul principal (`8000`), FCI (`8001`), Live Lyrics (`8090`) și Next.js (`3000`).
2. În `/ops`, încarcă mai multe MP3/WAV, verifică ordinea, mutarea, ștergerea, redarea, stop/skip și faptul că lista rămâne după reload sau deschiderea într-un al doilea browser.
3. Lasă o piesă să termine și verifică starea „finalizată”; apoi verifică `/live-lyrics` pentru track, segmente EN/RO, starea instrumentală și starea serviciului. Pornește **♫ Muzică** și verifică dacă versurile apar odată cu piesa (dă mute previzualizării din `/ops`).
4. În `/ops` → **Crowd Intelligence**, alege camera, încarcă o imagine/video, verifică detecțiile și heatmap-ul pe aceeași hartă ca `/harta`, apoi plasează camera și trasează acoperirea FOV. Confirmă că feed-ul/detecțiile sunt etichetate ca demo când nu provin dintr-o cameră reală.
5. Testează comportamentul cu fiecare serviciu oprit: restul panoului trebuie să rămână utilizabil și să arate serviciul opțional ca indisponibil.

Aceste scenarii depind de serviciile locale și modelele AI; build-ul frontend singur nu demonstrează funcționarea end-to-end.

### Pasul 3: Pornirea Aplicației Mobile React Native + Expo

```bash
cd mobile-app
npm install
cp .env.example .env
# Editează .env și pune IP-ul local al PC-ului (ex: http://192.168.1.50:8000)
npx expo start
```
Scanează codul QR cu aplicația **Expo Go** pe Android/iOS.

### Pasul 4 (Opțional): Hosting Frontend pe Vercel
1. Încarcă folderul `desktop-web` în Vercel (sau setează Root Directory = `desktop-web`).
2. Configurează variabilele de mediu `NEXT_PUBLIC_API_URL` (URL-ul public/tunel al FastAPI local, ex. Cloudflare Tunnel / ngrok) și `NEXT_PUBLIC_WS_URL` (`wss://...`).
3. Fișierul `desktop-web/vercel.json` este deja configurat.

---

## 4. Ferestrele Funcționale (Mapare din `index.html`)

1. **1. Program Concerte (`win-program`)**: Adăugare, editare (oră, titlu, scenă, categorie `main`/`beach`/`night`, descriere) și ștergere momente din program.
2. **2. Reperele Zilei (`win-repere`)**: Gestionare repere/anunțuri importante cu oră și mesaj.
3. **3. Zone Festival (`win-zone`)**: Editare nume, descriere și listă de facilități pentru cele 4 zone (`ZONA 01` – `ZONA 04`).
4. **4. Întrebări Ghid (`win-ghid`)**: Editare răspunsuri automate pentru participanți (`intrare`, `bratara`, `plaja`, `transport` + răspuns general).
   * *Bara comună CMS (`CmsToolbar`)*: **SALVEAZĂ PE SITE ✓** (persistă în DB și emite `CMS_UPDATED` pe WebSocket), **COPIAZĂ BACKUP** (JSON în clipboard) și **REVINO LA INIȚIAL** (confirmare în 2 pași).
5. **5. Alertă AI (`win-ai` / `#llm-analysis-container`)**: Populează automat `#llm-status-slot` (**STARE ZONĂ**) și `#llm-advice-slot` (**RECOMANDĂRI PENTRU ECHIPA DE SECURITATE**) pe baza densităților din teren.
6. **6. Hartă & Heatmap (`win-harta`)**: Hartă interactivă **MapLibre GL JS** centrată pe Costinești cu strat heatmap GeoJSON + mod schiță tactică, preseturi rapide (*Concert Principal*, *Apus pe Plajă*, *Pauză & Mâncare*) și slidere live per zonă sincronizate în timp real pe Desktop și Mobile.
7. **7. Feedback Live (`FeedbackWindow`)**: Barometru live al feedback-ului participanților (formular public cu 5 categorii + rating 1–5, cu zonă identificată automat din GPS sau selectată manual). Backend-ul păstrează ultimele 1.000 de rapoarte, transmite agregarea pe ultima oră prin WebSocket către `/ops` și emite alertă când 3+ evaluări de 1–2 stele pentru aceeași categorie/zonă ajung în 10 minute (alerta Audio/Sunet merge către inginerii de sunet).

Module suplimentare în `/ops`: **Consolă Muzică Live** (coadă partajată Live Lyrics), **Crowd Intelligence** (analiză FCI: camere, cadre/video, densitate, cozi, heatmap) și **Line-up inteligent** în Program Concerte (durată per moment + anunțare delay cu notificări live către favoriți pe site-ul public).

---

## 5. Referință Completă Endpoint-uri API (REST & WebSockets)

Base URL local: `http://localhost:8000`

### A. Sistem & Sănătate
| Metodă | Endpoint | Descriere |
| :--- | :--- | :--- |
| `GET` | `/health` | Verifică starea serverului, modul de stocare (`supabase` vs `local`) și numărul de clienți WebSocket activi. |

### B. CMS Site Public (`/api/v1/cms`) — Ferestrele 1–4
| Metodă | Endpoint | Body / Params | Descriere |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/festival` | — | Adaptează CMS-ul și coordonatele heatmap în formatul folosit de site-ul public (`/` și `/harta`). |
| `GET` | `/api/v1/cms` | — | Returnează obiectul complet `FestivalCmsData` (`highlights`, `schedule`, `zones`, `guideAnswers`, `defaultGuideAnswer`). |
| `PUT` | `/api/v1/cms` | `FestivalCmsData` (JSON) | Salvează modificările în Supabase/local și emite evenimentul WebSocket `CMS_UPDATED`. |
| `POST` | `/api/v1/cms/reset` | — | Resetează toate datele CMS la valorile implicite din `index.html` și emite `CMS_UPDATED`. |

### C. Hartă & Heatmap (`/api/v1/heatmap`) — Fereastra 6
| Metodă | Endpoint | Body / Params | Descriere |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/heatmap` | — | Returnează lista celor 5 zone din Costinești (`id`, `name`, `x`, `y`, `lat`, `lng`, `density`, `capacity`, `exitNote`). |
| `PATCH` | `/api/v1/heatmap` | `{"updates": {"main-stage": 85}, "source": "manual"}` | Actualizează densitatea (0–100%) pentru una sau mai multe zone, recalculează alerta AI și emite `HEATMAP_UPDATED` + `AI_ALERT_UPDATED`. |
| `POST` | `/api/v1/heatmap/preset` | `{"preset": "concert" \| "apus" \| "pauza"}` | Aplică unul dintre cele 3 scenarii predefinite ale serii. |

### D. Analiză AI Aglomerație (`/api/v1/ai`) — Fereastra 5
| Metodă | Endpoint | Descriere |
| :--- | :--- | :--- |
| `GET` | `/api/v1/ai/alert` | Returnează evaluarea curentă (`riskLevel`, `targetZone`, `peakDensity`, `zoneStatus`, `securityAdvice`). |
| `POST` | `/api/v1/ai/analyze` | Forțează o nouă analiză AI (folosind și LLM extern dacă `LLM_API_URL` este setat) și emite `AI_ALERT_UPDATED`. |

### E2. Feedback Live (`/api/v1/feedback`)
| Metodă | Endpoint | Descriere |
| :--- | :--- | :--- |
| `GET` | `/api/v1/feedback/summary` | Returnează agregarea feedback-ului pe ultima oră (pe categorie și zonă). |
| `POST` | `/api/v1/feedback` | Primește un raport de la site-ul public (categorie, rating 1–5, zonă); persistă în starea locală/Supabase, emite `FEEDBACK_UPDATED` pe `/ws/ops` și, la pragul atins, `FEEDBACK_ALERT`. |

### F. Integrare cu Alte Proiecte (`/api/v1/integration`) — Pentru Proiectul Final
| Metodă | Endpoint | Autentificare | Descriere |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/integration/manifest` | Public | *Service Discovery*: expune capabilitățile și rutele acestui modul către alte proiecte din echipă. |
| `GET` | `/api/v1/integration/snapshot` | Public | Returnează întreaga stare a sistemului (`cms` + `heatmap` + `aiAlert`) într-un singur apel JSON. |
| `POST` | `/api/v1/integration/events` | Header `X-Module-Key` | Primește evenimente de la alte proiecte (ex. validări brățări NFC la porți, rapoarte din aplicația participanților) și actualizează automat heatmap-ul. |
| `GET` | `/api/v1/integration/events` | Public | Listează ultimele 50 de evenimente primite de la modulele partenere. |

### G. Canal Real-Time WebSockets (`ws://localhost:8000/ws/ops`)
La conectare, clientul primește automat mesajul `INITIAL_STATE`. Ulterior primește în timp real:
* `CMS_UPDATED` — datele publice au fost salvate/resetate;
* `HEATMAP_UPDATED` — densitățile zonelor s-au modificat;
* `AI_ALERT_UPDATED` — recomandări noi pentru echipa de securitate;
* `FEEDBACK_UPDATED` — agregatul feedback-ului s-a modificat;
* `FEEDBACK_ALERT` — alertă când mai mulți participanți raportează aceeași problemă;
* `EXTERNAL_MODULE_EVENT` — eveniment primit de la un alt sub-proiect.

Există și un canal public **`/ws/public`** care transportă doar `SCHEDULE_DELAY` și `SCHEDULE_UPDATED` (programul și delay-urile), fără date CCTV/AI/feedback.

---

## 6. Cum Combini Acest Proiect cu Alte Proiecte (Proiectul Final)

Acest proiect a fost gândit ca un **modul decuplat (plug-and-play)** în cadrul unui ecosistem mai mare:

1. **Integrare la nivel de Backend (Mount în alt FastAPI):**
   ```python
   from fastapi import FastAPI
   from backend.app.main import app as organizer_ops_app

   master_app = FastAPI(title="BEACH, PLEASE! — Platformă Unificată")
   master_app.mount("/ops", organizer_ops_app)
   ```
2. **Integrare prin Event Bus / Webhook-uri REST (Recomandat dacă ceilalți colegi folosesc Node.js, Java, Go sau alt server):**
   Un alt proiect (ex. *Sistem Ticketing & Brățări NFC* sau *Aplicație Participanți*) poate trimite date de flux către acest modul printr-un simplu `POST`:
   Cheia `bp-dev-module-key-2026` este exclusiv implicitul pentru dezvoltare locală. Înainte de publicare, setează `MODULE_INTEGRATION_KEY` la o valoare secretă și unică și folosește-o consistent în call-urile externe.
   ```bash
   curl -X POST http://localhost:8000/api/v1/integration/events \
     -H "Content-Type: application/json" \
     -H "X-Module-Key: bp-dev-module-key-2026" \
     -d '{
       "sourceModule": "ticketing-nfc-gates",
       "eventType": "GATE_FLOW_UPDATE",
       "payload": {
         "densities": {
           "intrare-nord": 78,
           "main-stage": 94
         }
       }
     }'
   ```
   Imediat, harta MapLibre de pe Desktop, aplicația Expo de pe telefon și modulul de Alerte AI se actualizează automat.
3. **Integrare la nivel de Bază de Date (Supabase Free):**
   Orice alt proiect al echipei se poate conecta la aceeași instanță Supabase și poate citi direct tabelele `public.festival_cms_state` (pentru a afișa programul pe site-ul public al participanților) sau `public.zone_densities` / `public.ai_alerts`.
4. **Integrare la nivel de UI (Next.js):**
   Fiecare fereastră din `desktop-web/src/components/windows/` (`ProgramWindow`, `HeatmapWindow`, `AiAlertWindow` etc.) este o componentă React izolată ce poate fi importată direct într-un alt dashboard Next.js.
