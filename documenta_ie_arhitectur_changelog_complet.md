# Festival Crowd Intelligence — Documentație Arhitecturală & Istoric Dezvoltare

Acest document centralizează arhitectura sistemului de **Machine Vision, Spatial Analytics și Crowd Intelligence** pentru monitorizarea în timp real a festivalurilor, precum și toate etapele de evoluție și actualizările implementate până în prezent.

---

## 1. Scopul Sistemului & Funcționalitățile Acoperite

Platforma procesează fluxuri video și imagini aeriene/statice ale perimetrului unui festival, fără a stoca date biometrice sau cadre brute (conformitate GDPR nativă), acoperind direct următoarele module operaționale:

1. **Monitorizarea Cozilor la Baruri și Magazine (#1 — Queue Intelligence):**
   - Numără în timp real persoanele aflate în poligoanele ROI (*Region of Interest*) definite în fața tejghelelor.
   - Calculează rata de servire ($R$, persoane/minut care părăsesc zona) și estimează timpul de așteptare: $T = N / R$.
2. **Detectarea Îmbulzelii în Timp Real (#2 — AI Crowd Density Tracking):**
   - Transformă detecțiile din perspectiva camerei în coordonate metrice $(X, Y)$ pe harta 2D a festivalului.
   - Calculează densitatea pe metru pătrat ($\text{pers}/\text{m}^2$) și viteza medie de deplasare pe celule spațiale de $2.5\text{m} \times 2.5\text{m}$.
3. **Live Festival Heatmap (#3 — Command Center & Analytics):**
   - Agregă în timp real toate camerele active într-o hartă termică globală interactivă.
   - Calculează timpul de staționare (*dwell time*) în dreptul activărilor comerciale și al zonelor de interes.
4. **Crowd Control Automatizat și Predictiv (#4):**
   - Declanșează recomandări acționabile atunci când densitatea depășește pragul critic (ex. $> 3.5\text{ pers}/\text{m}^2$) simultan cu scăderea vitezei de deplasare (*bottleneck*).
   - Propune măsuri pe două planuri: **Nudging** către participanți (rute ocolitoare + oferte flash la barurile libere) și **Control Operațional** (deschiderea culoarelor suplimentare de defluire).
5. **Alerte Automate la Detectarea Anomaliilor (#8):**
   - Detectează persoane căzute/imobile în zonele de tranzit și le semnalează vizual pe hartă cu pin-uri pulsante și analiză semantică asistată de **Gemini Vision AI**.

---

## 2. Istoricul Actualizărilor și Evoluția Arhitecturală (V1 → V6)

### Versiunea 1.0 — Arhitectura Python Decuplată & Sandbox Streamlit
- **Structură modulară în 4 componente:**
  - `calibrate.py`: Utilitar OpenCV pentru calibrarea omografică în 4 puncte (`P1–P4`), estimarea scării metrice ($\text{metri}/\text{pixel}$) și definirea poligoanelor ROI pentru baruri/porți.
  - `model_adapters.py`: Interfață unificată (`BaseCrowdDetector`) pentru testarea rapidă a modelelor **YOLO11** (`nano`, `small`, `medium`), **RT-DETR**, **YOLO11-Pose** și verificare semantică în doi pași cu **Gemini VLM** (`VLMAnomalyVerifier`) pentru eliminarea alarmelor false.
  - `core_metrics.py`: Motor matematic complet decuplat de UI care proiectează punctul de contact cu solul `(x_center, y_bottom)` prin matricea de omografie $H$ și emite telemetria JSON (`FrameTelemetry`).
  - `sandbox_app.py`: Interfață Streamlit *split-screen* (video adnotat în stânga, heatmap pe hartă 2D în dreapta) + `AGENTS.md` cu reguli arhitecturale pentru agenții AI.

### Versiunea 2.0 — Migrarea 100% Web-Based (`festival_crowd_sandbox.html`)
- **Eliminarea dependenței de terminal și instalări locale:** Întregul pipeline a fost portat într-o aplicație web *single-file* care rulează direct în browser.
- **Inference în Browser:** Integrare **TensorFlow.js (`COCO-SSD`)** + solver liniar Gaussian în JavaScript pentru calculul matricei de omografie $3 \times 3$ în timp real.
- **Calibrare & ROI pe Canvas:** Desenarea punctelor `P1–P4` și a poligoanelor de coadă direct cu click pe imaginea camerei și pe harta 2D, plus upload nativ pentru imagini (`.png`, `.jpg`, `.webp`) și fluxuri video (`.mp4`, `.webm`).

### Versiunea 3.0 — Arhitectura Multi-Cameră, Poziționare Fizică & FOV Clipping
- **Suport Multi-Cameră:** Adăugarea posibilității de a gestiona simultan multiple camere din locații diferite (`CAM-01: Mainstage`, `CAM-02: Bar Nord`, `CAM-03: Poartă B & Bar Est`, plus buton de adăugare camere noi).
- **Plasare Fizică & Orientare pe Hartă:** Fiecare cameră poate fi poziționată pe harta 2D, având configurabile azimutul (`0°–359°`), unghiul de deschidere al lentilei (`FOV`) și scara metrică (`📏 Scară Distanță`).
- **Limite de Acoperire pe Hartă (`FOV Boundary Clipping`):** Rezolvarea problemei în care o cameră filmată de aproape (*close-up*) proiecta detecții în afara zonei reale (ex. în backstage sau în spatele scenei). Fiecare cameră are un poligon de acoperire pe hartă; detecțiile proiectate în afara lui sunt excluse automat din heatmap și densitate.

### Versiunea 4.0 — Separarea Hărții Main Globale de Command Center-ul per Cameră
- **Harta Main Festival (Globală & Imutabilă):** Panoul superior afișează permanent agregarea tuturor camerelor active și **nu se modifică** atunci când operatorul navighează între camere.
- **Command Center Izolat per Cameră:** Panoul inferior oferă fiecărei camere propriul spațiu de lucru cu upload dedicat, propriul canvas de detecții și propriul editor izolat de calibrare și limite pe hartă.

### Versiunea 5.0 — Motor Hibrid High-Density Crowd (`SAHI` + `P2PNet Integral Image`)
- **Rezolvarea sub-detecției în mulțimi aeriene / dronă:**
  - **SAHI Tiled Inference (`3×3` / `4×4`):** Împarte cadrul în ferestre suprapuse la rezoluție nativă (`maxNumBoxes = 100` per tile) și fuzionează rezultatele prin *Non-Maximum Suppression* (NMS) spațial.
  - **Detector Multi-Scală cu Imagini Integrale ($O(1)$) & Gradient de Perspectivă:** Calculează contrastul local cap/umeri și energia de textură, adaptând automat dimensiunea țintei de la `0.52×` în plan îndepărtat (lângă scenă) până la `1.40×` în prim-plan (lângă poartă).
  - **Randare & Heatmap Adaptiv:** Folosește micro-markere compacte când sunt detectate peste 150 de persoane și normalizează dinamic intensitatea heatmap-ului între 500 și 3.000+ persoane pentru a păstra gradientul termic complet.

### Versiunea 6.0 — Zone de Excludere per Cameră (`Exclusion Zones / Static Structure Masking`)
- **Rezolvarea alarmelor false pe structuri statice:** În cadrele aeriene, elemente arhitecturale fixe precum turnul central de sunet (FOH), corturile barurilor, schelele scenei sau rampele de cabluri generează contrast ridicat și pot fi contorizate ca grupuri de persoane.
- **Implementare:**
  - Fiecare cameră dispune acum de propria listă `cam.exclusionZones` și de butonul **`🚫 Desenează Zonă Excludere (Structuri)`**.
  - Operatorul conturează poligonul structurii direct pe feed-ul video al camerei; orice detecție al cărei centru sau punct de contact cu solul cade în interiorul poligonului este marcată `is_excluded_zone = true`, afișată discret în roșu pal pe feed-ul de debug și **eliminată complet** din proiecția pe hartă, din heatmap, din calculul densității și din alerte.
  - Zonele de excludere sunt proiectate omografic și pe harta de calibrare a camerei pentru verificare spațială.

---

## 3. Pipeline-ul Matematic & Contractul de Date

La fiecare cadru procesat, fiecare cameră activă execută următorul flux:

1. **Detecție (`detectPersonsInFrame`):** Extrage `bbox = [x1, y1, x2, y2]` și punctul de contact cu solul `foot_point = [(x1 + x2) / 2, y2]`.
2. **Filtrare Structuri (`Exclusion Zones`):** Verifică prin algoritmul *Ray-Casting* (`pointInPolygon`) dacă `foot_point` sau centrul `bbox` se află într-un poligon din `cam.exclusionZones`. Dacă da, detecția este ignorată.
3. **Proiecție Omografică (`applyHomography`):** Aplică matricea $3 \times 3$ a camerei:
   $$\begin{bmatrix} u' \\ v' \\ w \end{bmatrix} = H \cdot \begin{bmatrix} x_{\text{foot}} \\ y_{\text{foot}} \\ 1 \end{bmatrix}, \quad X_{\text{map}} = \frac{u'}{w}, \quad Y_{\text{map}} = \frac{v'}{w}$$
4. **Filtrare Limite Hartă (`FOV Clipping`):** Verifică dacă $(X_{\text{map}}, Y_{\text{map}})$ este în interiorul `cam.fovPolygonMap`.
5. **Agregare Globală (`FrameTelemetry`):** Fuzionează toate punctele valide într-un payload JSON standardizat, pregătit pentru conectarea ulterioară la un dashboard **Leaflet.js (`L.CRS.Simple` + `leaflet.heat`)**:

```json
{
  "frame_idx": 240,
  "timestamp_sec": 12.4,
  "active_cameras": 3,
  "total_people": 642,
  "clipped_people": 14,
  "max_density_sqm": 3.84,
  "points_2d": [
    { "camera_id": "CAM-01", "track_id": "CAM-01_t_1", "x": 452.3, "y": 218.6, "speed_mps": 0.18, "dwell_sec": 11.2 }
  ],
  "queues": [
    { "camera_id": "CAM-02", "zone_id": "Bar Nord", "count": 48, "service_rate_per_min": 6.0, "est_wait_min": 8.0, "status": "HIGH", "map_center": [150, 340] }
  ],
  "alerts": [
    { "alert_id": "bottleneck_18_9", "type": "BOTTLENECK", "severity": "HIGH", "x": 462, "y": 237, "message": "Îmbulzeală critică: 3.8 pers/m²", "recommended_action": "Crowd Control (#4): Deschide culoar defluire + trimite push promo -15% la Bar Est." }
  ]
}
```

---

## 4. Ghid Rapid de Utilizare pentru Operator

1. **Selectează Camera:** Alege tab-ul camerei dorite din secțiunea **Command Center Individual Camere** (ex. `CAM-01: Mainstage Aerian`).
2. **Încarcă Feed-ul:** Apasă **📤 Upload Feed pentru această cameră** și selectează imaginea (`.png`/`.jpg`) sau videoclipul (`.mp4`).
3. **Calibrează Poziția & Limitele:**
   - Folosește **📐 4 Repere (P1–P4)** pentru a potrivi 4 colțuri din imagine cu aceleași 4 puncte pe harta din dreapta.
   - Folosește **✏️ Desenează Limite** pentru a delimita exact zona vizibilă pe hartă.
4. **Exclude Structurile Statice (Nou):**
   - Apasă **🚫 Desenează Zonă Excludere (Structuri)**.
   - Dă click pe colțurile turnului de sunet FOH, ale corturilor sau ale schelelor de pe feed-ul video, introdu un nume (ex. `Turn Sunet FOH`) și apasă **Salvează Excludere**.
   - Poți crea oricâte zone de excludere pe fiecare cameră și le poți șterge individual din lista de sub buton.