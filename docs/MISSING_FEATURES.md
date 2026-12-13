# Funcționalități Lipsă / Parțial Implementate

> Analiza gap-urilor între lista de funcționalități țintă a proiectului BEACH, PLEASE!
> (cele 11 funcționalități AI + GPS) și starea actuală din repository.
>
> Legende: 🟢 Implementat · 🟡 Parțial · 🔴 Lipsă
> Data analizei: 2026-12-13

## Sumar

| # | Funcționalitate | Status | Componentă vizată |
|---|---|---|---|
| 1 | Queue Intelligence (AI) | 🟡 Parțial | `machine-vision/` |
| 2 | AI Crowd Density Tracking | 🟢 Implementat | `machine-vision/` + `webapp/` |
| 3 | Live Festival Heatmap (Command Center) | 🟡 Parțial | `machine-vision/` + `webapp/` |
| 4 | Crowd Control automat și predictiv | 🔴 Aproape absent | `machine-vision/` + `webapp/` |
| 5 | Line-up inteligent (overlap + delay) | 🟢 Implementat | `webapp/` |
| 6 | Live Lyrics Translation & Artist Lore | 🟡 Parțial | `live-music-translation/` |
| 7 | Social Line-up Sharing | 🔴 Lipsește | `webapp/` |
| 8 | Alerte automate la anomalii în mulțime | 🟡 Parțial | `machine-vision/` |
| 9 | Buton SOS cu geolocalizare precisă | 🔴 Lipsește | `webapp/mobile-app/` |
| 10 | Click & Collect (Food Court & Merch) | 🔴 Lipsește | `webapp/` |
| 11 | Feedback Live (Pulse & Quality Check) | 🟢 Implementat | `webapp/` |

## Detalii

### 1. Queue Intelligence — 🟡 Parțial

**Există:** numărarea persoanelor în ROI-uri trase de operator în fața tejghelelor și estimarea
timpului de așteptare cu formula `T = N / R` (pipeline-ul FCI, `machine-vision/backend/fci/pipeline.py`).

**Lipsește:**
- Rata de servire este fixă (4,5 pers/min, `service_rate_per_min`); lipsește estimarea dinamică a
  vitezei reale de procesare la tejghea din fluxul video.
- Expunerea către **participanți** în aplicație (ex: „Bar Nord — 2 min, Bar Mainstage — 18 min");
  datele există doar în telemetria FCI / panoul de organizatori.

### 2. AI Crowd Density Tracking — 🟢 Implementat

**Există:** calculul densității pe metru pătrat (celule nominale 5×5 m) din detecțiile proiectate
pe harta canonică, în timp real.

**Completat:** asocierea detecțiilor între cadre produce ID-uri efemere, viteza și direcția
de deplasare și trasee scurte. Telemetria FCI expune viteza medie și punctele de presiune estimate
din densitatea locală și fluxul lent/opozant; panoul webapp desenează traseele și evidențiază
zonele respective pe harta live. Estimarea este una vizuală și nu măsoară forța fizică exercitată
de mulțime.

### 3. Live Festival Heatmap (Command Center & Analytics) — 🟡 Parțial

**Există:** heatmap termic global continuu (Float32 + Gaussian blur), agregare multi-cameră live,
dwell time în dreptul zonelor/comercialelor, integrare în `/ops` → Crowd Intelligence.

**Lipsește:**
- Dashboard-uri dedicate pe roluri: **Securitate & Intervenție**, **Producție Media & Cameramani**
  (indicarea zonei cu energie maximă), **Sponsori & Activări Comerciale**.
- Rapoarte post-eveniment bazate pe trafic pietonal și dwell time la standurile partenere.

### 4. Crowd Control automat și predictiv — 🔴 Aproape absent

**Există:** doar afișarea de recomandări pentru operator când densitatea atinge pragul configurat
sau așteptarea la coadă depășește ~8 minute (`crowd_advisor` în webapp + alerte FCI).

**Lipsește (complet):**
- **Nudging către participanți:** notificări push cu rute ocolitoare pe hartă și oferte flash
  (ex: „15% reducere la Barul de Est în următoarele 15 minute”) pentru dispersarea mulțimilor.
- **Control operațional:** alertarea echipele de la porți pentru deschiderea culoarelor suplimentare
  cu 15–20 de minute înainte de un val estimat de oameni (predictie pe baza tendințelor FCI).

### 5. Line-up inteligent cu overlap & delay — 🟢 Implementat

Pagina publică permite participanților să salveze artiștii favoriți și să consulte programul
personalizat; favoritele sunt păstrate local în browser. Aplicația detectează suprapunerile pe baza
duratei și întârzierii seturilor și sugerează cum pot fi împărțite între scene, incluzând un interval
de deplasare de 5 minute.

Organizatorii pot actualiza întârzierea din `/ops`. Modificările sunt difuzate în timp real prin
WebSocket; participanții conectați care au artistul la favorite primesc o notificare în aplicație
și, dacă au acordat permisiunea, o notificare de browser. Partajarea programului și coordonarea
programelor unui grup rămân în afara acestei funcționalități și sunt urmărite separat la punctul 7.

### 6. Live Lyrics Translation & Artist Lore — 🟡 Parțial

**Există:** pipeline complet de versuri live EN/RO (identificare Shazam/LRCLIB, UVR, faster-whisper,
traducere LLM local cu fallback Argos), pipeline look-ahead optimizat, coadă muzicală partajată,
pagina publică `/live-lyrics` cu redare audio sincronizată.

**Lipsește:**
- **Artist Lore:** informații scurte și captivante despre artist, povestea piesei, discografie,
  afișate langă versurile live.

### 7. Social Line-up Sharing — 🔴 Lipsește

**Lipsește (complet):**
- Partajarea programului personalizat prin link sau cod QR.
- Suprapunerea programelor grupului și evidențierea momentelor în care toată gasca e la aceeași
  scenă, respectiv unde se despart.

### 8. Alerte automate la anomalii în mulțime — 🟡 Parțial

**Există:** detecția posibilei căderi pe baza proporțiilor casetelor YOLO (posturi orizontale);
incidentul poate fi marcat manual pe hartă în demo.

**Lipsește:**
- Detectarea altercațiilor și a presiunii critice la gardurile de protecție.
- Marcare **automată** a incidentului în timp real pe harta din Command Center
  (acum: doar detecție + declanșare manuală).

### 9. Buton SOS cu geolocalizare precisă — 🔴 Lipsește

**Lipsește (complet):**
- Buton de urgență cu un singur gest, în aplicația mobilă (`webapp/beach-please-ops/mobile-app/`).
- Transmitem coordonelor exacte (sector, scenă, cel mai apropiat stalp numerotat) către dispecerat
  și echipa medicală.
- Fallback pentru internet mobil slab: rețeaua Wi-Fi locală a festivalului sau generare automată
  de SMS pre-completat cu coordonatele GPS.

### 10. Click & Collect pentru Food Court și Merch — 🔴 Lipsește

**Lipsește (complet):**
- Comandă și plată din aplicație pentru mâncare, băuturi și merchandise.
- Notificare + cod QR unic la finalizarea comenzii.
- Ghiseu expres dedicat (Fast Lane) în panoul de organizatori pentru ridicare.

### 11. Feedback Live al Festivalului (Pulse & Quality Check) — 🟢 Implementat

Site-ul public oferă formularul rapid cu cele cinci categorii predefinite și rating 1–5. La trimitere,
browserul cere locația și identifică automat cea mai apropiată scenă/zonă; dacă accesul la GPS nu este
disponibil, participantul poate selecta zona manual. Coordonatele GPS exacte nu sunt trimise sau
stocate.

Backend-ul persistă ultimele 1.000 de rapoarte în starea locală, expune agregarea pe ultima oră și o
transmite în timp real prin WebSocket către `/ops` → **Feedback Live**. La cel puțin trei evaluări de
1–2 stele pentru aceeași categorie și zonă în 10 minute, emite o alertă live către interfața
operațională; pentru Audio/Sunet, alerta este adresată inginerilor de sunet.

## Prioritate sugerată pentru demo

1. **#9 Buton SOS** — impact maxim (siguranță), bazat pe GPS/geolocalizare deja disponibile.
2. **#10 Click & Collect** — valoare comercială demonstrabilă.
3. **#7 Social Line-up Sharing** — complet nou, dar simplu (link/QR + suprapunere).
4. Completările de la #1, #3, #4 și #8 — datele FCI există deja, trebuie doar expuse către
   participanți și făcute predictive/automate.