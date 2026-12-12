Festival Crowd Intelligence — Documentație Arhitecturală & Istoric Dezvoltare

Acest document centralizează arhitectura actualizată a platformei Festival Crowd Intelligence (festival_crowd_sandbox.html) — un sistem 100% web-based de Machine Vision, Spatial Analytics și Crowd Control pentru monitorizarea în timp real a festivalurilor, precum și evoluția completă a versiunilor (V1.0 → V7.0).

1. Scopul Sistemului & Modulele Operaționale Acoperite

Platforma procesează fluxuri video (.mp4, .webm) și imagini aeriene/statice (.png, .jpg, .webp) direct în browser, fără a stoca date biometrice sau cadre brute (conformitate GDPR nativă), acoperind următoarele funcționalități:

Monitorizarea Cozilor la Baruri și Magazine (#1 — Queue Intelligence):

Contorizează în timp real persoanele aflate în poligoanele ROI (Region of Interest) definite în fața tejghelelor.

Calculează rata de servire ($R$, persoane/minut care părăsesc zona) și estimează timpul de așteptare:


$$T = \frac{N}{R}$$

Detectarea Îmbulzelii în Timp Real (#2 — AI Crowd Density Tracking):

Proiectează detecțiile din perspectiva camerei în coordonate metrice $(X, Y)$ pe harta 2D a festivalului.

Calculează densitatea pe metru pătrat ($\text{pers}/\text{m}^2$) și viteza medie de deplasare pe celule spațiale de $2.5\,\text{m} \times 2.5\,\text{m}$ ($6.25\,\text{m}^2$).

Live Festival Heatmap (#3 — Global Command Center & Analytics):

Agregă în timp real toate camerele active într-o hartă termică globală continuă.

Calculează timpul de staționare (dwell time) în dreptul activărilor comerciale și al zonelor de interes.

Crowd Control Automatizat și Predictiv (#4):

Declanșează recomandări acționabile atunci când densitatea depășește pragul critic (implicit $\ge 3.5\,\text{pers}/\text{m}^2$) simultan cu scăderea vitezei de deplasare ($< 0.45\,\text{m/s}$, bottleneck).

Propune măsuri pe două planuri: Nudging către participanți (rute ocolitoare și oferte flash la barurile libere) și Control Operațional (deschiderea culoarelor suplimentare de defluire).

Alerte Automate la Detectarea Anomaliilor (#8):

Detectează persoane căzute/imobile în zonele de tranzit și le semnalează vizual pe hartă cu markere pulsante și analiză semantică asistată de Gemini Vision AI.

2. Istoricul Actualizărilor și Evoluția Arhitecturală (V1.0 → V7.0)

Versiunea 1.0 — Arhitectura Python Decuplată & Sandbox Streamlit

Structură modulară în 4 componente:

calibrate.py: Utilitar OpenCV pentru calibrarea omografică în 4 puncte (P1–P4), estimarea scării metrice ($\text{metri}/\text{pixel}$) și definirea poligoanelor ROI.

model_adapters.py: Interfață unificată (BaseCrowdDetector) pentru modelele YOLO11, RT-DETR, YOLO11-Pose și verificare semantică în doi pași cu Gemini VLM.

core_metrics.py: Motor matematic decuplat de UI care proiectează punctul de contact cu solul (x_center, y_bottom) prin matricea de omografie $H$ și emite telemetria JSON (FrameTelemetry).

sandbox_app.py: Interfață Streamlit split-screen + AGENTS.md cu reguli arhitecturale.

Versiunea 2.0 — Migrarea 100% Web-Based (festival_crowd_sandbox.html)

Eliminarea dependenței de terminal și instalări locale: Întregul pipeline a fost portat într-o aplicație web single-file care rulează nativ în browser.

Inference & Matematică în Browser: Integrare TensorFlow.js (COCO-SSD) + solver liniar Gaussian în JavaScript pentru calculul matricei de omografie $3 \times 3$ în timp real, cu suport pentru upload de imagini și videoclipuri.

Versiunea 3.0 — Arhitectura Multi-Cameră, Poziționare Fizică & FOV Clipping

Suport Multi-Cameră: Gestionare simultană pentru multiple camere din locații diferite (CAM-01: Mainstage Aerian, CAM-02: Bar Nord Close-Up, CAM-03: Poartă B & Bar Est, plus adăugare camere noi).

Plasare Fizică & Orientare pe Hartă: Configurare poziție $(X, Y)$, azimut ($0^\circ\text{--}359^\circ$), unghi de deschidere al lentilei (FOV) și scară metrică (📏 Scară Distanță).

Limite de Acoperire pe Hartă (FOV Boundary Clipping): Fiecare cameră are un poligon de acoperire pe hartă (✏️ Desenează Limite sau 🔄 Limite din P1–P4); detecțiile proiectate în afara lui sunt excluse automat din heatmap și densitate.

Versiunea 4.0 — Separarea Hărții Main Globale de Command Center-ul per Cameră

Harta Main Festival (Globală & Imutabilă): Panoul superior afișează permanent agregarea tuturor camerelor active și nu se modifică atunci când operatorul navighează între camere.

Command Center Izolat per Cameră: Panoul inferior oferă fiecărei camere propriul tab, propriul buton de upload, propriul canvas de detecții și propriul editor izolat de calibrare și limite pe hartă.

Versiunea 5.0 — Motor Hibrid High-Density Crowd (SAHI + P2PNet Integral Image)

SAHI Tiled Inference (3x3 / 4x4): Împarte cadrul în ferestre suprapuse la rezoluție nativă și fuzionează rezultatele prin Non-Maximum Suppression (NMS) spațial.

Detector Multi-Scală cu Imagini Integrale ($O(1)$) & Gradient de Perspectivă: Adaptează automat dimensiunea țintei de la $0.50\times$ în plan îndepărtat (lângă Mainstage, $4\text{--}6\,\text{px}$) până la $1.45\times$ în prim-plan (lângă poartă, $11\text{--}15\,\text{px}$).

Versiunea 6.0 — Heatmap Continuu Float32 & Detector cu Izotropie pe 4 Axe

Heatmap Termic Catifelat (Float32 + Separable Gaussian Blur + THERMAL_LUT):

Înlocuirea punctelor radiale pe 8 biți (care saturau arena în roșu la mulțimi mari) cu o acumulare biliniară în virgulă mobilă (Float32Array), filtrată printr-un kernel Gaussian 1D separabil și mapată printr-o tabelă continuă de culori (Albastru → Cyan → Verde → Galben → Portocaliu → Roșu).

Adăugarea controalelor live pe Harta Main pentru Rază Heat ($14\text{--}65\,\text{px}$) și Intensitate ($0.3\times\text{--}2.2\times$).

Detector cu Izotropie pe 4 Axe Opuse & Prag Adaptiv pe Scenă:

Evaluează contrastul RGB + luminanță pe 8 vecini organizați pe 4 axe (N-S, E-V, NV-SE, NE-SV) și extrage strict vârfurile locale 2D, eliminând grilele false și liniile drepte (cabluri, garduri, margini de corturi).

Calibrare adaptivă pe energia scenei (highEnergyRatio < 0.06): ridică automat pragul în scenele aerisite (puțini oameni pe iarbă/pământ) fără a afecta sensibilitatea în mulțimile compacte.

Filtrarea casetelor supradimensionate din COCO-SSD ($> 18\%$ lățime / $> 25\%$ înălțime) pentru a elimina alarmele false de tip ANOMALY.

Feed Video Curat: Eliminarea punctelor gri automate din afara limitelor FOV (de pe scenă, camioane, copaci sau backstage).

Versiunea 7.0 (Versiunea Curentă) — Excepții Poligonale pe Bază de Linii & Pacing Stabil 30 FPS

Sistem de Excepții Poligonale pe Bază de Linii (✏️ Desenează Excepție / 🚫 + Excepție):

Funcționează identic cu instrumentul „Desenează Limite” de pe hartă: operatorul dă click pe colțurile oricărei structuri statice (turnul de sunet FOH, corturi, schele) direct pe feed-ul camerei pentru a trasa poligonul pas cu pas, cu linie de ghidaj punctată până la cursor.

Include bară flotantă rapidă peste video (↩ Undo, Salvează, Anulează), scurtături de tastatură (Enter = Salvează, Backspace/Z = Undo, Esc = Anulează) și listă de administrare cu ștergere individuală per cameră.

Detecțiile din interiorul poligoanelor de excepție sunt eliminate complet din contor, din Harta Main Festival, din heatmap și din alerte, iar zonele sunt proiectate omografic și pe harta de calibrare a camerei.

Optimizare Completă pentru Rulare Fluidă la 30 FPS:

Pacing strict la 30 FPS ($33.33\,\text{ms}/\text{cadru}$): Elimină fluctuațiile de frame-time și sacadările interfeței.

SAHI Incremental (1 tile per tick): Distribuie inferența neuronală pe cadrele succesive fără a bloca firul principal de execuție.

Cache pe Imagini Statice & Heatmap: Imaginile încărcate (.png/.jpg) sunt procesate o singură dată (până la modificarea parametrilor CV), iar heatmap-ul și KPI-urile se redesenează doar când datele se schimbă efectiv.

### Versiunea 7.1 — Heatmap bazat pe detecțiile curente și alerte de postură

**Heatmap global actualizat după pozițiile detectate**  
Harta termică folosește pozițiile detectate și proiectate pe hartă de camerele active, după filtrarea zonelor de excepție și a limitelor de vizibilitate. Când detecțiile se mută, zonele calde se mută odată cu ele. Când o zonă se golește, intensitatea scade în funcție de detecțiile rămase în vecinătate. Dacă nu mai există nicio detecție validă, stratul termic se golește complet. Randarea este reutilizată cât timp pozițiile, raza și intensitatea rămân identice.

**Staționarea și alertele de postură**  
Depășirea pragului de 45 de secunde de staționare nu mai declanșează automat o alertă de anomalie. Timpul estimat de staționare rămâne disponibil în telemetrie prin `dwell_sec`. Pentru imaginile și videoclipurile încărcate, alerta indică o posibilă postură orizontală, estimată din proporțiile casetei de detecție. Incidentul declanșat manual în demo este semnalat în continuare pe hartă. Alertele de densitate și de coadă se calculează în continuare din detecțiile curente.

**Actualizarea detecțiilor SAHI 4×4**  
La fiecare actualizare a unei subimagini din grilă, rezultatele sale le înlocuiesc pe cele anterioare. Dacă subimaginea nu mai conține persoane detectate, punctele vechi din acea porțiune sunt eliminate din rezultatele ei. Procesările succesive ale cadrelor se execută pe rând, pentru a evita suprapunerea inferențelor.

**Comportamentul simulării pe termen lung**  
În demo, participanții își schimbă direcția la marginea arenei, iar participanții din coada de la Bar Est revin la capătul cozii după ce o parcurg. Modificările mențin mișcarea în zonele monitorizate și permit verificarea heatmap-ului pe durata unei simulări mai lungi.

3. Arhitectura & Pipeline-ul Matematic Curent

La fiecare cadru procesat, fiecare cameră activă execută următorul flux:

Detecție Hibridă (processCameraFrame):

Combină detectorul multi-scală P2P-Blob (izotropie pe 4 axe + gradient de perspectivă) cu inferența neuronală incrementală SAHI (COCO-SSD), fuzionate prin NMS spațial.

Filtrare Manuală a Structurilor (cam.exclusionZones):

Verifică prin algoritmul Ray-Casting (pointInPolygon) dacă foot_point sau centrul bbox se află într-un poligon de excepție definit de operator. Dacă da, detecția este ignorată.

Proiecție Omografică (applyHomography):

Transformă punctul de contact cu solul $(x_{\text{foot}}, y_{\text{foot}})$ în coordonate pe harta 2D prin matricea $3 \times 3$ a camerei:


$$\begin{bmatrix} u' \\ v' \\ w \end{bmatrix} = H \cdot \begin{bmatrix} x_{\text{foot}} \\ y_{\text{foot}} \\ 1 \end{bmatrix}, \quad X_{\text{map}} = \frac{u'}{w}, \quad Y_{\text{map}} = \frac{v'}{w}$$

Filtrare Limite Hartă (FOV Clipping):

Verifică dacă $(X_{\text{map}}, Y_{\text{map}})$ aparține poligonului cam.fovPolygonMap.

Agregare Globală & Randare Heatmap (aggregateGlobalTelemetry & drawThermalHeatmap):

Fuzionează toate camerele active într-un singur payload JSON (FrameTelemetry) și actualizează harta termică globală prin acumulare Float32 și convoluție Gaussiană separabilă.

Contractul JSON de Telemetrie (Pregătit pentru Leaflet.js)

{
  "frame_idx": 360,
  "timestamp_sec": 12.0,
  "active_cameras": 3,
  "total_people": 618,
  "clipped_people": 12,
  "max_density_sqm": 3.68,
  "inference_ms": 14.2,
  "points_2d": [
    {
      "camera_id": "CAM-01",
      "track_id": "CAM-01_p_14",
      "x": 452.3,
      "y": 218.6,
      "speed_mps": 0.16,
      "dwell_sec": 11.4
    }
  ],
  "queues": [
    {
      "camera_id": "CAM-02",
      "zone_id": "Bar Nord",
      "count": 48,
      "service_rate_per_min": 6.0,
      "est_wait_min": 8.0,
      "status": "HIGH",
      "map_center": [160, 340]
    }
  ],
  "alerts": [
    {
      "alert_id": "bottleneck_18_9",
      "type": "BOTTLENECK",
      "severity": "HIGH",
      "x": 462,
      "y": 237,
      "message": "Îmbulzeală critică: 3.7 pers/m² (viteză flux 0.18 m/s).",
      "recommended_action": "Crowd Control (#4): Deschide culoar defluire + trimite push promo -15% la Bar Est."
    }
  ]
}


4. Ghid Rapid de Utilizare pentru Operator

Selectează Command Center-ul Camerei: Alege tab-ul camerei dorite din secțiunea inferioară (ex. CAM-01: Mainstage Aerian). Harta Main Festival de sus rămâne permanent globală.

Încarcă Feed-ul Video / Imagine: Apasă 📤 Upload Feed pentru această cameră și selectează fișierul .png, .jpg sau .mp4.

Calibrează Poziția, Reperele & Limitele pe Hartă:

Folosește 📐 4 Repere (P1–P4) pentru a potrivi 4 puncte fixe din imagine cu aceleași 4 puncte pe harta din dreapta.

Folosește ✏️ Desenează Limite pentru a delimita zona vizibilă pe hartă.

Exclude Structurile Statice (Ex. Turn FOH, Corturi):

Apasă ✏️ Desenează Excepție (din panoul stâng) sau 🚫 + Excepție (deasupra feed-ului video).

Dă click pe colțurile structurii direct pe video pentru a trasa liniile poligonului, apoi apasă Salvează (sau tasta Enter).

Ajustează Vizualizarea & Analiza AI:

Reglează Rază Heat și Intensitate din bara Hărții Main pentru contrastul termic optim.

Apasă ✨ Analiză Gemini AI (#4 & #8) din bara de sus pentru raportul operațional automat.
