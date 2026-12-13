# Festival Crowd Intelligence — Documentație Arhitecturală & Istoric Dezvoltare

Acest document centralizează arhitectura actualizată a platformei Festival Crowd Intelligence — din V8.0 împărțită în `frontend/index.html` și un backend Python/FastAPI (`backend/`), inițial un sistem web-based de Machine Vision, Spatial Analytics și Crowd Control pentru monitorizarea în timp real a festivalurilor, precum și evoluția completă a versiunilor (V1.0 → V8.0).

## 1. Scopul Sistemului & Modulele Operaționale Acoperite

Platforma procesează fluxuri video și imagini aeriene/statice. Browserul redă și eșantionează sursele, iar serverul detectează persoanele și calculează telemetria. Funcționalități acoperite:

Monitorizarea Cozilor la Baruri și Magazine (#1 — Queue Intelligence):

Contorizează în timp real persoanele aflate în poligoanele ROI (Region of Interest) definite în fața tejghelelor.

Estimează timpul de așteptare din numărul de persoane ($N$) și rata de servire ($R$). Versiunea curentă folosește o rată fixă de 4,5 persoane pe minut.


$$T = \frac{N}{R}$$

Detectarea Îmbulzelii în Timp Real (#2 — AI Crowd Density Tracking):

Proiectează detecțiile pe harta 2D și folosește scara metrică a hărții pentru a calcula densitatea. Versiunea curentă folosește celule nominale de 5 × 5 m, cu o lățime minimă de 15 px pe hartă.

Live Festival Heatmap (#3 — Global Command Center & Analytics):

Agregă în timp real toate camerele active într-o hartă termică globală continuă.

Calculează timpul de staționare (dwell time) în dreptul activărilor comerciale și al zonelor de interes.

Crowd Control Automatizat și Predictiv (#4):

Afișează recomandări pentru operator când densitatea maximă atinge pragul configurat sau când timpul estimat de așteptare la o coadă atinge 8 minute.

Alerte Automate la Detectarea Anomaliilor (#8):

Marchează posibile posturi orizontale pe baza proporțiilor detecției și afișează incidentul declanșat manual în demo. Staționarea rămâne o estimare în telemetrie.

## 2. Istoricul Actualizărilor și Evoluția Arhitecturală (V1.0 → V8.0)

### Versiunea 1.0 — Arhitectura Python Decuplată & Sandbox Streamlit

Structură modulară în 4 componente:

calibrate.py: Utilitar OpenCV pentru calibrarea omografică în 4 puncte (P1–P4), estimarea scării metrice ($\text{metri}/\text{pixel}$) și definirea poligoanelor ROI.

model_adapters.py: Interfață unificată (BaseCrowdDetector) pentru modelele YOLO11, RT-DETR, YOLO11-Pose și verificare semantică în doi pași cu Gemini VLM.

core_metrics.py: Motor matematic decuplat de UI care proiectează punctul de contact cu solul (x_center, y_bottom) prin matricea de omografie $H$ și emite telemetria JSON (FrameTelemetry).

sandbox_app.py: Interfață Streamlit split-screen + AGENTS.md cu reguli arhitecturale.

### Versiunea 2.0 — Migrarea 100% Web-Based (festival_crowd_sandbox.html)

Eliminarea dependenței de terminal și instalări locale: Întregul pipeline a fost portat într-o aplicație web single-file care rulează nativ în browser.

Inference & Matematică în Browser: Integrare TensorFlow.js (COCO-SSD) + solver liniar Gaussian în JavaScript pentru calculul matricei de omografie $3 \times 3$ în timp real, cu suport pentru upload de imagini și videoclipuri.

### Versiunea 3.0 — Arhitectura Multi-Cameră, Poziționare Fizică & FOV Clipping

Suport Multi-Cameră: Gestionare simultană pentru multiple camere din locații diferite (CAM-01: Mainstage Aerian, CAM-02: Bar Nord Close-Up, CAM-03: Poartă B & Bar Est, plus adăugare camere noi).

Plasare Fizică & Orientare pe Hartă: Configurare poziție $(X, Y)$, azimut ($0^\circ\text{--}359^\circ$), unghi de deschidere al lentilei (FOV) și scară metrică (📏 Scară Distanță).

Limite de Acoperire pe Hartă (FOV Boundary Clipping): Fiecare cameră are un poligon de acoperire pe hartă (✏️ Desenează Limite sau 🔄 Limite din P1–P4); detecțiile proiectate în afara lui sunt excluse automat din heatmap și densitate.

### Versiunea 4.0 — Separarea Hărții Main Globale de Command Center-ul per Cameră

Harta Main Festival (Globală & Imutabilă): Panoul superior afișează permanent agregarea tuturor camerelor active și nu se modifică atunci când operatorul navighează între camere.

Command Center Izolat per Cameră: Panoul inferior oferă fiecărei camere propriul tab, propriul buton de upload, propriul canvas de detecții și propriul editor izolat de calibrare și limite pe hartă.

### Versiunea 5.0 — Motor Hibrid High-Density Crowd (SAHI + P2PNet Integral Image)

SAHI Tiled Inference (3x3 / 4x4): Împarte cadrul în ferestre suprapuse la rezoluție nativă și fuzionează rezultatele prin Non-Maximum Suppression (NMS) spațial.

Detector Multi-Scală cu Imagini Integrale ($O(1)$) & Gradient de Perspectivă: Adaptează automat dimensiunea țintei de la $0.50\times$ în plan îndepărtat (lângă Mainstage, $4\text{--}6\,\text{px}$) până la $1.45\times$ în prim-plan (lângă poartă, $11\text{--}15\,\text{px}$).

### Versiunea 6.0 — Heatmap Continuu Float32 & Detector cu Izotropie pe 4 Axe

Heatmap Termic Catifelat (Float32 + Separable Gaussian Blur + THERMAL_LUT):

Înlocuirea punctelor radiale pe 8 biți (care saturau arena în roșu la mulțimi mari) cu o acumulare biliniară în virgulă mobilă (Float32Array), filtrată printr-un kernel Gaussian 1D separabil și mapată printr-o tabelă continuă de culori (Albastru → Cyan → Verde → Galben → Portocaliu → Roșu).

Adăugarea controalelor live pe Harta Main pentru Rază Heat ($14\text{--}65\,\text{px}$) și Intensitate ($0.3\times\text{--}2.2\times$).

Detector cu Izotropie pe 4 Axe Opuse & Prag Adaptiv pe Scenă:

Evaluează contrastul RGB + luminanță pe 8 vecini organizați pe 4 axe (N-S, E-V, NV-SE, NE-SV) și extrage strict vârfurile locale 2D, eliminând grilele false și liniile drepte (cabluri, garduri, margini de corturi).

Calibrare adaptivă pe energia scenei (highEnergyRatio < 0.06): ridică automat pragul în scenele aerisite (puțini oameni pe iarbă/pământ) fără a afecta sensibilitatea în mulțimile compacte.

Filtrarea casetelor supradimensionate din COCO-SSD ($> 18\%$ lățime / $> 25\%$ înălțime) pentru a elimina alarmele false de tip ANOMALY.

Feed Video Curat: Eliminarea punctelor gri automate din afara limitelor FOV (de pe scenă, camioane, copaci sau backstage).

### Versiunea 7.0 — Excepții Poligonale pe Bază de Linii & Pacing Stabil 30 FPS

Sistem de Excepții Poligonale pe Bază de Linii (✏️ Desenează Excepție / 🚫 + Excepție):

Funcționează identic cu instrumentul „Desenează Limite” de pe hartă: operatorul dă click pe colțurile oricărei structuri statice (turnul de sunet FOH, corturi, schele) direct pe feed-ul camerei pentru a trasa poligonul pas cu pas, cu linie de ghidaj punctată până la cursor.

Include bară flotantă rapidă peste video (↩ Undo, Salvează, Anulează), scurtături de tastatură (Enter = Salvează, Backspace/Z = Undo, Esc = Anulează) și listă de administrare cu ștergere individuală per cameră.

Detecțiile din interiorul poligoanelor de excepție sunt eliminate complet din contor, din Harta Main Festival, din heatmap și din alerte, iar zonele sunt proiectate omografic și pe harta de calibrare a camerei.

Optimizare Completă pentru Rulare Fluidă la 30 FPS:

Pacing strict la 30 FPS ($33.33\,\text{ms}/\text{cadru}$): Elimină fluctuațiile de frame-time și sacadările interfeței.

SAHI Incremental (1 tile per tick): Distribuie inferența neuronală pe cadrele succesive fără a bloca firul principal de execuție.

Cache pe Imagini Statice & Heatmap: Imaginile încărcate (.png/.jpg) sunt procesate o singură dată (până la modificarea parametrilor CV), iar heatmap-ul și KPI-urile se redesenează doar când datele se schimbă efectiv.

### Versiunea 7.1 — Heatmap actualizat din detecțiile curente

- Heatmap-ul folosește pozițiile curente ale persoanelor detectate. Zonele calde urmează mulțimea, iar stratul termic se golește când nu mai există detecții valide. Randarea este reutilizată cât timp pozițiile, raza și intensitatea rămân identice.
- Staționarea peste 45 de secunde nu mai declanșează automat o alertă. Estimarea rămâne disponibilă în câmpul `dwell_sec`.
- În SAHI 4×4, fiecare subimagine își înlocuiește rezultatele la următoarea scanare, inclusiv atunci când devine goală. Cadrele sunt procesate pe rând.
- În demo, participanții rămân în mișcare în interiorul arenei, iar coada de la Bar Est se recirculă.

### Versiunea 7.2 — Proiecție automată din colțurile cadrului și zona de interes

- Pentru imaginile și videoclipurile încărcate, aplicația folosește automat cele patru colțuri ale cadrului ca puncte sursă pentru proiecția pe hartă. Colțurile sunt asociate cu zona preconfigurată pentru cameră. Controlul de calibrare manuală și marcajele P1–P4 au fost eliminate din interfață. Camerele demo folosesc proiecțiile lor preconfigurate.
- În **Zonă de interes (ROI) → Desenează limitele**, operatorul trasează conturul mulțimii pe imagine sau video. Cu filtrul activ, aplicația include în heatmap, densitate și telemetrie doar detecțiile al căror punct de contact cu solul se află în interiorul poligonului și trece de celelalte filtre ale camerei.
- Conturul selectat este proiectat pe harta camerei și apare pe harta globală când stratul **Limite camere și ROI** este activ. Zonele de coadă se trasează cu **+ Zonă de coadă** în același panou.
- Fiecare cameră reține separat conturul mulțimii din demo și conturul folosit pentru fișierele încărcate.

### Versiunea 7.3 — Poziția și acoperirea camerei pe Harta Main Festival

- **Adaugă Cameră** selectează camera nouă și pornește configurarea pe harta principală. Primul click fixează poziția fizică a camerei. Aplicația trece apoi la desenarea zonei de acoperire.
- Operatorul marchează cel puțin trei puncte pe conturul zonei vizibile și apasă **Salvează acoperirea**. **Ultimul punct înapoi** elimină ultimul punct adăugat. **Anulează** renunță la conturul nesalvat.
- Aplicația proiectează colțurile cadrului încărcat pe dreptunghiul care încadrează conturul. Cu filtrul de acoperire activ, detecțiile proiectate în afara poligonului sunt excluse din heatmap și telemetrie. O cameră nouă contribuie la harta globală după stabilirea poziției și a acoperirii.
- Pentru o cameră existentă, **Plasează camera** actualizează poziția marcajului, iar **Desenează acoperirea** actualizează atât conturul zonei vizibile, cât și proiecția detecțiilor. Conturul de pe hartă și ROI-ul trasat pe feed se aplică împreună când ambele filtre sunt active.

### Versiunea 7.4 — Detector configurabil pentru fiecare cameră

- În panoul **Detectorul camerei selectate**, operatorul poate alege modelul de detecție, pragul de încredere, dimensiunea medie a unei persoane în pixeli și contrastul minim. Dimensiunea și contrastul se aplică modurilor care folosesc detectorul geometric P2P-Blob.
- Fiecare cameră reține valorile sale în sesiunea curentă, inclusiv atunci când operatorul schimbă tabul sau feed-ul. O cameră nouă pornește cu modelul hibrid, pragul de încredere de 0,24, dimensiunea de 8 px și contrastul minim de 20.
- La modificarea parametrilor, aplicația recalculează detecțiile camerei respective. Rezultatele unei inferențe pornite cu setările vechi sunt ignorate. Pragul de alertă pentru densitate se aplică la nivelul festivalului.
- Heatmap-ul global colorează zonele în funcție de numărul de detecții proiectate în **Rază numărare**. Paleta folosește o scară comună pentru toate camerele, cu rază implicită de 68 px pe hartă.

### Versiunea 7.5 — Numărarea persoanelor în fotografii cu perspectivă mixtă

- **Automat pentru fotografii** este setarea implicită. COCO-SSD verifică fotografia întreagă și decupaje suprapuse. Când prim-planul conține persoane mari sau operatorul selectează **Apropiere · Prioritate COCO-SSD**, detectorul verifică suplimentar partea de sus a cadrului cu decupaje mai mici, pentru persoanele aflate la distanță.
- Aplicația compară casetele între treceri și păstrează o singură detecție când poziția și suprapunerea indică aceeași persoană. Cadrul complet are prioritate când un decupaj identifică doar o parte a corpului.
- Dacă COCO-SSD nu este disponibil sau întoarce zero detecții, panoul camerei indică **Estimare geometrică filtrată**. Estimarea folosește dimensiuni mai mici și un prag de contrast mai scăzut în fundal. În prim-plan, folosește dimensiuni mai mari și o distanță mai mare între punctele păstrate. Filtrele reduc punctele generate de liniile continue și de elementele repetitive, cum ar fi balustradele.
- Pentru estimarea geometrică, aplicația folosește limitele verticale ale ROI-ului activ pentru a aproxima distanța. Marginea superioară reprezintă fundalul, iar marginea inferioară, prim-planul. În lipsa unui ROI activ, se folosesc marginile cadrului. Modelul hibrid rămâne disponibil pentru cadrele aeriene.
- Verificările au folosit imagini sintetice cu ținte mici în fundal, marcaje duplicate în prim-plan și balustrade. Precizia pe fotografia originală a festivalului rămâne de verificat.

### Versiunea 7.6 — Redare video separată de analiza mulțimii

- Preview-ul citește cadrele curente din playerul video și țintește **30 FPS**. Randarea nu așteaptă finalizarea inferenței.
- Pentru fiecare cameră video activă, aplicația capturează un cadru la aproximativ **650 ms**. Detectorul analizează imaginea capturată, iar modurile SAHI își procesează toate decupajele din același cadru.
- O cameră are cel mult un cadru în așteptare. Dacă detectorul lucrează încă, următoarea captură o înlocuiește pe cea din așteptare. Captura rămâne periodică în timpul redării, iar ritmul actualizărilor depinde de durata inferenței.
- Numărătoarea și heatmap-ul reflectă ultimul cadru analizat pentru fiecare cameră. În dreptul preview-ului, eticheta **analiză la … s** arată momentul din videoclip al rezultatului afișat.

### Versiunea 7.7 — Harta festivalului, pagini separate și calibrare prin repere

- **Pagini separate.** Bara de navigare are două pagini: **Hartă & heatmap** (harta globală, KPI-uri, alerte, căutare locuri) și **Calibrare camere** (Command Center-ul per cameră). Datele și analiza rulează continuu, indiferent de pagina deschisă.
- **Harta canonică a festivalului** este `webapp/beach-please-ops/festival_map_studio_project.json`: 1400×920 px, cu limitele GPS în `meta.gps_bounds` și scara 0,35 m/px. Presetările FCI CAM-01/02/03 și centrele cozilor sunt ancorate pe această hartă. Canvasul standalone rămâne 960×640 și convertește coordonatele la randare și la editare; API-ul folosește numai coordonatele canonice. **Încarcă Hartă Festival** rămâne disponibil ca fundal personalizat.
- **Hartă interactivă.** Harta se mută prin tragere, zoom-ul se face cu rotița sau cu butoanele +/−/⟲. Pinii locurilor (baruri, WC, medical, zone) se filtrează din căutare și pe categorii. La baruri, lista arată timpul estimat de așteptare din cozi. **Model 3D** afișează harta ca sol 3D, cu heatmap-ul suprapus, vedere de ansamblu și mod „La sol”. Plasarea camerei și desenarea acoperirii funcționează și cu harta mărită.
- **Calibrare prin repere (imagine ↔ hartă).** În pagina **Calibrare camere**, apeși **Începe calibrarea**, apoi alternezi: un punct pe feed, același punct pe harta din dreapta. De la 2 repere se calculează azimutul, înclinarea și înălțimea camerei. De la 3 repere, opțional, și poziția și FOV-ul. Fiecare reper își afișează eroarea în metri. Pe hartă, o linie punctată leagă punctul ales de locul în care îl proiectează modelul. După calibrare, detecțiile se proiectează prin modelul fizic al camerei, acoperirea devine conturul real al solului văzut, iar punctele de dincolo de cel mai îndepărtat reper sunt excluse. **Șterge reperele** revine la proiecția din colțurile cadrului.
- **Imaginea camerelor pe sol.** Stratul cu același nume redresează cadrul camerei pe hartă, în vedere de sus, cam de 4 ori pe secundă. La video se folosește cadrul curent din player. Editorul hărții camerei afișează mereu această proiecție, ca să poți verifica alinierea din ochi.

- **Încărcare video mai robustă.** Câmpul de upload acceptă orice imagine sau video, inclusiv `.mov`, `.m4v`, `.mkv` și `.avi`. Când sistemul nu raportează tipul fișierului, aplicația îl identifică după extensie. Același fișier poate fi încărcat din nou, de exemplu după **Reset Demo**. Dacă browserul nu poate reda videoclipul (de exemplu HEVC/H.265), sub **Upload Feed** apare un mesaj care recomandă conversia în MP4 (H.264) sau WebM. Pentru o cameră fără poziție și acoperire pe hartă, eticheta feed-ului indică pașii lipsă.
- Captura periodică a cadrelor video la aproximativ **650 ms** rămâne neschimbată.

### Versiunea 8.0 — Frontend și backend separate (Python / FastAPI)

- **Structură.** `frontend/index.html` conține interfața: harta 2D/3D, heatmap-ul, calibrarea, upload-ul și simularea demo. `backend/` conține API-ul FastAPI, detecția YOLO, filtrele, proiecția, calibrarea, agregarea și salvarea configurației. Pornire: `uvicorn main:app --port 8001`, din `backend/`, pentru a evita conflictul cu backend-ul BEACH pe portul `8000`. Instrucțiunile complete sunt în `README.md`.
- **Detecția pe server.** COCO-SSD și detectorul geometric P2P-Blob din browser au fost eliminate. Serverul folosește YOLO (Ultralytics, implicit `yolo11n.pt`) în patru moduri: **Automat** (cadru complet + decupaje 2×2), **Cadru complet**, **SAHI 3×3** și **SAHI 4×4**. Detecțiile din decupaje se adaugă doar dacă nu dublează o persoană găsită în cadrul complet. Pragul de încredere rămâne reglabil per cameră.
- **Ritmul de 650 ms se păstrează.** Pentru fiecare cameră video activă, browserul trimite un cadru JPEG 960×640 la cel puțin 650 ms, cu cel mult o cerere în curs per cameră. O imagine statică se trimite o singură dată și din nou doar la schimbarea setărilor detectorului. Camerele demo trimit casetele simulate la `/detections`, fără imagini.
- **Configurația stă pe server.** Browserul încarcă camerele și setările la pornire și trimite fiecare modificare (verificare la 400 ms). Serverul validează datele, le salvează în `data/state.json` și recalculează ultimele detecții după orice schimbare de contur sau de acoperire, fără cadru nou. Reperele de calibrare se trimit odată cu camera. Serverul rezolvă calibrarea și întoarce poziția, direcția, înclinarea, înălțimea, FOV-ul și acoperirea.
- **Telemetria în timp real.** Serverul transmite telemetria prin WebSocket (`/ws/telemetry`) după fiecare actualizare. Dacă WebSocket-ul cade, frontend-ul o citește prin `GET /api/telemetry` și se reconectează automat.
- **Integrare.** `create_router()` se poate include într-o altă aplicație FastAPI, cu prefix. Frontend-ul primește adresa backend-ului prin `window.FCI_API_BASE`. Un detector extern poate trimite casetele direct la `/api/cameras/{id}/detections`.
- **Contractul hărții.** `GET /api/map` servește proiectul canonic. În `/api/telemetry`, obiectul `map` declară dimensiunile, scara, originea stânga-sus și `coordinate_system: canonical_map_pixel`; `cameras_map`, `cameras_summary`, `points_2d`, `queues.map_center`, `hotspot` și coordonatele alertelor sunt în pixeli canonici 1400×920. Casetele și coordonatele imaginii (`tracks[].bbox`, `foot_point`, ROI-urile și reperele `align_pairs[].img`) rămân în spațiul cadrului FCI 960×640. Stările salvate înaintea acestei integrări sunt migrate o singură dată din spațiul vechi 960×640.
- **Stare.** Badge-ul din antet arată conexiunea cu backend-ul. Panoul detectorului arată timpul de inferență pe server sau eroarea, de exemplu „Ultralytics nu este instalat”.

## 3. Arhitectura & Pipeline-ul Matematic Curent

**Redare și eșantionare video**

În browser, `mainLoop` randează preview-ul la 30 FPS, iar `feedCameras` trimite periodic cadrul curent al fiecărei camere active la `POST /api/cameras/{id}/frame` (cel puțin 650 ms între cadre, o cerere în curs per cameră). Playerul continuă redarea cât timp serverul analizează. În pauză nu se trimit cadre noi. Rezultatul ajunge înapoi prin WebSocket.

Fluxul de mai jos rulează pe server (`backend/fci/`).


**Detecția persoanelor** (`detector.py` → `YoloDetector.detect`)

Serverul citește modelul și pragul din setările camerei. YOLO rulează pe cadrul complet și, în funcție de mod, pe decupaje suprapuse. Persoanele tăiate de marginile interne ale decupajelor sunt preluate din cadrul complet, iar dublurile sunt eliminate după suprapunere.

**Filtrarea zonei mulțimii** (`video_include_polygon`, în `pipeline.py` → `process_camera`)

Când filtrul ROI este activ și există un contur salvat, aplicația verifică mai întâi dacă punctul de contact cu solul al detecției se află în poligonul trasat pe feed.

Filtrare Manuală a Structurilor (`exclusion_zones`):

Verifică prin algoritmul Ray-Casting (pointInPolygon) dacă foot_point sau centrul bbox se află într-un poligon de excepție definit de operator. Dacă da, detecția este ignorată.

Proiecție pe hartă (`geometry.py` → `Projector.to_map`):

După calibrarea prin repere, punctul de contact este proiectat prin modelul fizic al camerei (poziție, azimut, înclinare, înălțime, FOV), cu limită la distanța maximă. Fără repere se folosește omografia. Pentru un fișier încărcat, matricea este calculată automat din colțurile cadrului și dreptunghiul care încadrează acoperirea trasată pe hartă. Camerele presetate folosesc proiecția inițială până când operatorul salvează un nou contur. Transformă punctul de contact cu solul $(x_{\text{foot}}, y_{\text{foot}})$ în coordonate pe harta 2D prin matricea $3 \times 3$ a camerei:


$$\begin{bmatrix} u' \\ v' \\ w \end{bmatrix} = H \cdot \begin{bmatrix} x_{\text{foot}} \\ y_{\text{foot}} \\ 1 \end{bmatrix}, \quad X_{\text{map}} = \frac{u'}{w}, \quad Y_{\text{map}} = \frac{v'}{w}$$

Filtrare Limite Hartă (FOV Clipping):

Verifică dacă $(X_{\text{map}}, Y_{\text{map}})$ aparține poligonului `fov_polygon_map`.

Agregare Globală (server, `pipeline.py` → `aggregate`) & Randare Heatmap (browser, `drawThermalHeatmap`):

Serverul agregă detecțiile proiectate ale camerelor active în telemetria globală. În browser, heatmap-ul însumează detecțiile din jurul fiecărei celule, apoi netezește contururile printr-un filtru Gaussian separabil. Culorile folosesc maximul global al cadrului și o referință minimă de 12 detecții pentru capătul roșu al paletei.

### Urmărirea mișcării și punctele de presiune

FCI asociază detecțiile valide din cadre succesive ale aceleiași camere prin distanța proiectată
pe harta canonică. ID-urile sunt efemere, iar fiecare punct raportează `speed_mps` și
`direction_deg` (azimut în grade, nord = 0°, sens orar). `trajectories` păstrează până la opt
poziții recente pentru fiecare persoană urmărită; urmele dispar după ce track-ul nu mai este
detectat în cadre succesive. `tracked_people_count` și `mean_speed_mps` rezumă măsurătorile de
mișcare valide.

`pressure_points` marchează celulele dense în care deplasarea este lentă sau direcțiile sunt
opuse/convergente. Alertele `CROWD_PRESSURE` se emit doar când densitatea locală atinge pragul
configurat. Acestea sunt indicii vizuale pentru verificarea operatorului, nu măsurători ale
presiunii fizice din mulțime. Webapp-ul afișează traiectoriile și celulele pe harta live.

### Exemplu de telemetrie globală

Exemplul include un singur punct reprezentativ din lista de detecții.

```json
{
  "map": {
    "width_px": 1400,
    "height_px": 920,
    "meters_per_map_pixel": 0.35,
    "gps_bounds": {
      "top_left": [43.9438, 28.6322],
      "top_right": [43.9438, 28.6383],
      "bottom_right": [43.9409, 28.6383],
      "bottom_left": [43.9409, 28.6322]
    }
  },
  "frame_idx": 360,
  "timestamp_sec": 12.0,
  "active_cameras_count": 1,
  "cameras_summary": [
    {
      "camera_id": "CAM-02",
      "name": "CAM-02: Bar Nord Close-Up",
      "location": "Sector Vest / Bar Nord",
      "valid_people": 48,
      "clipped_out_of_fov": 12,
      "map_position": [365, 350],
      "fov_polygon_map": [[375, 335], [495, 295], [495, 415], [375, 365]],
      "direction_deg": 0,
      "fov_angle_deg": 65
    }
  ],
  "total_people_in_bounds": 48,
  "excluded_out_of_fov": 12,
  "tracked_people_count": 41,
  "mean_speed_mps": 0.72,
  "max_density_sqm": 1.32,
  "points_2d": [
    {
      "id": "CAM-02-14",
      "track_id": 14,
      "camera_id": "CAM-02",
      "x": 425.0,
      "y": 350.0,
      "dwell_sec": 11.4,
      "speed_mps": 0.72,
      "direction_deg": 92.4
    }
  ],
  "trajectories": [
    {
      "id": "CAM-02-14",
      "track_id": 14,
      "camera_id": "CAM-02",
      "points": [[423.2, 350.5], [425.0, 350.0]],
      "speed_mps": 0.72,
      "direction_deg": 92.4
    }
  ],
  "pressure_points": [
    {
      "x": 430,
      "y": 355,
      "density_sqm": 1.4,
      "mean_speed_mps": 0.28,
      "direction_deg": null,
      "level": "MODERATE",
      "reason": "flux lent"
    }
  ],
  "queues": [
    {
      "zone_id": "Bar Nord",
      "count": 48,
      "est_wait_min": 10.7,
      "status": "HIGH",
      "map_center": [425, 350]
    }
  ],
  "alerts": [
    {
      "type": "QUEUE_BOTTLENECK",
      "severity": "MEDIUM",
      "x": 425,
      "y": 350,
      "message": "Coadă critică la Bar Nord: 48 pers (~10.7 min).",
      "action": "Deschide casă suplimentară la Bar Nord și trimite notificare push către zonele libere."
    }
  ]
}
```

## 4. Ghid Rapid de Utilizare pentru Operator

0. **Pornește backend-ul** (`uvicorn main:app --port 8001`, din `backend/`) și deschide `http://localhost:8001` în browser. Badge-ul din antet trebuie să arate „Backend conectat”.

1. **Alege sau adaugă camera.** Apasă **Adaugă Cameră**, apoi dă click pe locul unde este montată, direct pe Harta Main Festival. Pentru o cameră existentă, selectează-i tabul și apasă **Plasează camera** deasupra hărții.
2. **Trasează acoperirea.** După plasarea unei camere noi, marchează minimum trei puncte pe conturul zonei vizibile și apasă **Salvează acoperirea**. Pentru a edita acest contur ulterior, selectează camera și apasă **Desenează acoperirea**.
3. **Încarcă imaginea sau videoclipul.** Apasă **Upload Feed**. Aplicația proiectează automat colțurile cadrului în zona configurată pe hartă. Dacă sub buton apare un avertisment de codec, convertește videoclipul în MP4 (H.264) sau WebM și încarcă-l din nou. Pentru video, eticheta **analiză la … s** indică momentul la care au fost calculate punctele și numărătoarea afișate.
4. **Delimitează mulțimea pe feed.** În **Zonă de interes (ROI) → Desenează limitele**, marchează cel puțin trei puncte pe conturul mulțimii și apasă **Salvează**. Folosește **Șterge limitele** pentru a elimina conturul sau debifează **Activ** pentru a suspenda filtrul ROI.
5. **Configurează excepțiile sau cozile, dacă ai nevoie.** Folosește **Desenează Excepție** pentru obstacole și **+ Zonă de coadă** pentru monitorizarea unei cozi.
6. **Ajustează detectorul camerei selectate.** Pentru mulțimi îndepărtate, alege **SAHI 3×3** sau **SAHI 4×4**. Pentru persoane apropiate, **Cadru complet** e mai rapid. Pragul de încredere se reglează separat pentru fiecare cameră. Panoul arată timpul de inferență pe server.
7. **Verifică heatmap-ul.** Activează **Limite camere și ROI** ca să vezi contururile pe harta globală. Reglează **Rază numărare** și **Intensitate** după nevoie.
