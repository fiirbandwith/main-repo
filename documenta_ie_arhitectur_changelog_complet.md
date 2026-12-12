



scoate punctele de reper, pune automat reperele in coltul pozei. alege utilizatorul zona cu multimea din limitele de la cateogria de "zona de interes"
Am eliminat reperele manuale. Când încarci o poză sau un video, proiecția pe hartă folosește automat cele patru colțuri ale cadrului. Camerele demo își folosesc proiecția preconfigurată. 
festival_crowd_heatmap_fix.html

În Zonă de interes (ROI) → Desenează limitele, marchezi cel puțin trei puncte pe conturul mulțimii și apeși Salvează. Heatmap-ul folosește doar detecțiile din interiorul conturului, iar limita trasată apare și pe hartă.

Am verificat proiecția și filtrarea heatmap-ului cu detecții de test.


festival_crowd_heatmap_fix.html
HTML
si md ul
Am actualizat documentația până la V7.2. Include corecțiile heatmap-ului, proiecția automată din colțurile cadrului și pașii pentru delimitarea mulțimii din Zonă de interes (ROI). Am actualizat și exemplul JSON ca să corespundă telemetriei din aplicație.


festival_crowd_intelligence.md
Document
in momentul in care adaug o camera noua, eu nu pot sa aleg pe harta festivalului unde ar veni de fapt aceasta camera, si nici zona delimitata care ar fi de fapt zona ei de actiune. repara asta si genereaza si update ul pentru md
Acum poți plasa camera și trasa zona ei de acoperire direct pe Harta Main Festival.

Apasă Adaugă Cameră și dă click pe locul unde este montată.
Marchează cel puțin trei puncte pe conturul zonei vizibile și apasă Salvează acoperirea.
Pentru camerele existente, folosește Plasează camera sau Desenează acoperirea deasupra hărții. Am verificat cu detecții de test că, atunci când filtrul de acoperire este activ, punctele din afara conturului sunt excluse din heatmap.

festival_crowd_intelligence.md
 · documentația V7.3

festival_crowd_heatmap_fix.html
HTML

festival_crowd_intelligence.md
Document
problema actuala este ca pe heatmap apare cu rosu zona unde este densitatea de oameni mai mare, dar noi vrem unde sunt cei mai multi oameni, nu daca sunt cativa oameni intr-o zona foarte mica
Heatmap-ul colorează acum zonele după numărul de persoane detectate în jurul fiecărui punct. În test, un grup de 20 de persoane răspândite a apărut roșu, iar un grup de 5 persoane strânse a rămas albastru-cyan.

Poți schimba mărimea zonei comparate din Rază numărare. Valoarea implicită este de 68 px pe hartă, iar roșul maxim cere cel puțin 12 detecții în zonă.


festival_crowd_heatmap_fix.html
HTML
nu mai face heatmapul sa depinda de maximul de persoane detectate. creeaza un threshhold pentru camere ca sa creasca concentratia pe heatmap, nu in functie de cat de aglomerate sunt celalalte camere
Fiecare cameră are acum propriul Prag roșu heatmap, reglabil din panoul camerei. Cu pragul setat la 12, zona ajunge la roșu maxim când camera detectează 12 persoane în raza de numărare. Poți mări pragul pentru camerele cu trafic mai intens.

Am verificat că modificarea numărului de detecții într-o cameră nu schimbă culorile celeilalte în zonele distincte. Unde camerele se suprapun, harta afișează contribuția cea mai caldă, fără să adune detecțiile.


festival_crowd_heatmap_fix.html
HTML
ok lasa ideea asta, revenim la versiunea anterioara
Am restaurat versiunea anterioară. Heatmap-ul folosește din nou numărul de persoane detectate în raza de numărare, cu o scară comună pentru toate camerele.


festival_crowd_heatmap_fix.html
HTML
fa setarile precum sensibilitatea si pixeli per persoana sa fie individuali pentru fiecare camera si updateaza si md ul
Fiecare cameră are acum propriul model de detecție, prag de sensibilitate, dimensiune medie a persoanei în pixeli și contrast minim. Le reglezi din panoul Detectorul camerei selectate, iar valorile se păstrează în sesiunea curentă când schimbi tabul sau feedul.

Am verificat că modificarea setărilor unei camere recalculează doar detecțiile ei.

festival_crowd_intelligence.md
 · documentația V7.4

festival_crowd_heatmap_fix.html
HTML

festival_crowd_intelligence.md
Document

Outputs

festival_crowd_heatmap_fix.html
HTML

festival_crowd_intelligence.md
Doc

Sources

festival_crowd_intelligence_multi_camera_ai_machine_vision_sandbox.html

image.png

image(1).png

Pasted text.txt

festival_crowd_heatmap_fix.html

festival_crowd_intelligence.md
Festival Crowd Intelligence — Documentație Arhitecturală & Istoric Dezvoltare
Acest document centralizează arhitectura actualizată a platformei Festival Crowd Intelligence (festival_crowd_heatmap_fix.html) — un sistem 100% web-based de Machine Vision, Spatial Analytics și Crowd Control pentru monitorizarea în timp real a festivalurilor, precum și evoluția completă a versiunilor (V1.0 → V7.4).

1. Scopul Sistemului & Modulele Operaționale Acoperite
Platforma procesează fluxuri video (.mp4, .webm) și imagini aeriene/statice (.png, .jpg, .webp) direct în browser, acoperind următoarele funcționalități:

Monitorizarea Cozilor la Baruri și Magazine (#1 — Queue Intelligence):

Contorizează în timp real persoanele aflate în poligoanele ROI (Region of Interest) definite în fața tejghelelor.

Estimează timpul de așteptare din numărul de persoane ($N$) și rata de servire ($R$). Versiunea curentă folosește o rată fixă de 4,5 persoane pe minut.

T
=
N
R
T= 
R
N
​
 

Detectarea Îmbulzelii în Timp Real (#2 — AI Crowd Density Tracking):

Proiectează detecțiile pe harta 2D și folosește scara metrică a hărții pentru a calcula densitatea. Versiunea curentă folosește celule nominale de 5 × 5 m, cu o lățime minimă de 15 px pe hartă.

Live Festival Heatmap (#3 — Global Command Center & Analytics):

Agregă în timp real toate camerele active într-o hartă termică globală continuă.

Calculează timpul de staționare (dwell time) în dreptul activărilor comerciale și al zonelor de interes.

Crowd Control Automatizat și Predictiv (#4):

Afișează recomandări pentru operator când densitatea maximă atinge pragul configurat sau când timpul estimat de așteptare la o coadă atinge 8 minute.

Alerte Automate la Detectarea Anomaliilor (#8):

Marchează posibile posturi orizontale pe baza proporțiilor detecției și afișează incidentul declanșat manual în demo. Staționarea rămâne o estimare în telemetrie.

2. Istoricul Actualizărilor și Evoluția Arhitecturală (V1.0 → V7.4)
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

Detector Multi-Scală cu Imagini Integrale ($O(1)$) & Gradient de Perspectivă: Adaptează automat dimensiunea țintei de la $0.50\times$ în plan îndepărtat (lângă Mainstage, $4\text{--}6,\text{px}$) până la $1.45\times$ în prim-plan (lângă poartă, $11\text{--}15,\text{px}$).

Versiunea 6.0 — Heatmap Continuu Float32 & Detector cu Izotropie pe 4 Axe
Heatmap Termic Catifelat (Float32 + Separable Gaussian Blur + THERMAL_LUT):

Înlocuirea punctelor radiale pe 8 biți (care saturau arena în roșu la mulțimi mari) cu o acumulare biliniară în virgulă mobilă (Float32Array), filtrată printr-un kernel Gaussian 1D separabil și mapată printr-o tabelă continuă de culori (Albastru → Cyan → Verde → Galben → Portocaliu → Roșu).

Adăugarea controalelor live pe Harta Main pentru Rază Heat ($14\text{--}65,\text{px}$) și Intensitate ($0.3\times\text{--}2.2\times$).

Detector cu Izotropie pe 4 Axe Opuse & Prag Adaptiv pe Scenă:

Evaluează contrastul RGB + luminanță pe 8 vecini organizați pe 4 axe (N-S, E-V, NV-SE, NE-SV) și extrage strict vârfurile locale 2D, eliminând grilele false și liniile drepte (cabluri, garduri, margini de corturi).

Calibrare adaptivă pe energia scenei (highEnergyRatio < 0.06): ridică automat pragul în scenele aerisite (puțini oameni pe iarbă/pământ) fără a afecta sensibilitatea în mulțimile compacte.

Filtrarea casetelor supradimensionate din COCO-SSD ($> 18%$ lățime / $> 25%$ înălțime) pentru a elimina alarmele false de tip ANOMALY.

Feed Video Curat: Eliminarea punctelor gri automate din afara limitelor FOV (de pe scenă, camioane, copaci sau backstage).

Versiunea 7.0 — Excepții Poligonale pe Bază de Linii & Pacing Stabil 30 FPS
Sistem de Excepții Poligonale pe Bază de Linii (✏️ Desenează Excepție / 🚫 + Excepție):

Funcționează identic cu instrumentul „Desenează Limite” de pe hartă: operatorul dă click pe colțurile oricărei structuri statice (turnul de sunet FOH, corturi, schele) direct pe feed-ul camerei pentru a trasa poligonul pas cu pas, cu linie de ghidaj punctată până la cursor.

Include bară flotantă rapidă peste video (↩ Undo, Salvează, Anulează), scurtături de tastatură (Enter = Salvează, Backspace/Z = Undo, Esc = Anulează) și listă de administrare cu ștergere individuală per cameră.

Detecțiile din interiorul poligoanelor de excepție sunt eliminate complet din contor, din Harta Main Festival, din heatmap și din alerte, iar zonele sunt proiectate omografic și pe harta de calibrare a camerei.

Optimizare Completă pentru Rulare Fluidă la 30 FPS:

Pacing strict la 30 FPS ($33.33,\text{ms}/\text{cadru}$): Elimină fluctuațiile de frame-time și sacadările interfeței.

SAHI Incremental (1 tile per tick): Distribuie inferența neuronală pe cadrele succesive fără a bloca firul principal de execuție.

Cache pe Imagini Statice & Heatmap: Imaginile încărcate (.png/.jpg) sunt procesate o singură dată (până la modificarea parametrilor CV), iar heatmap-ul și KPI-urile se redesenează doar când datele se schimbă efectiv.

Versiunea 7.1 — Heatmap actualizat din detecțiile curente
Heatmap-ul folosește pozițiile curente ale persoanelor detectate. Zonele calde urmează mulțimea, iar stratul termic se golește când nu mai există detecții valide. Randarea este reutilizată cât timp pozițiile, raza și intensitatea rămân identice.
Staționarea peste 45 de secunde nu mai declanșează automat o alertă. Estimarea rămâne disponibilă în câmpul dwell_sec.
În SAHI 4×4, fiecare subimagine își înlocuiește rezultatele la următoarea scanare, inclusiv atunci când devine goală. Cadrele sunt procesate pe rând.
În demo, participanții rămân în mișcare în interiorul arenei, iar coada de la Bar Est se recirculă.
Versiunea 7.2 — Proiecție automată din colțurile cadrului și zona de interes
Pentru imaginile și videoclipurile încărcate, aplicația folosește automat cele patru colțuri ale cadrului ca puncte sursă pentru proiecția pe hartă. Colțurile sunt asociate cu zona preconfigurată pentru cameră. Controlul de calibrare manuală și marcajele P1–P4 au fost eliminate din interfață. Camerele demo folosesc proiecțiile lor preconfigurate.
În Zonă de interes (ROI) → Desenează limitele, operatorul trasează conturul mulțimii pe imagine sau video. Cu filtrul activ, aplicația include în heatmap, densitate și telemetrie doar detecțiile al căror punct de contact cu solul se află în interiorul poligonului și trece de celelalte filtre ale camerei.
Conturul selectat este proiectat pe harta camerei și apare pe harta globală când stratul Limite camere și ROI este activ. Zonele de coadă se trasează cu + Zonă de coadă în același panou.
Fiecare cameră reține separat conturul mulțimii din demo și conturul folosit pentru fișierele încărcate.
Versiunea 7.3 — Poziția și acoperirea camerei pe Harta Main Festival
Adaugă Cameră selectează camera nouă și pornește configurarea pe harta principală. Primul click fixează poziția fizică a camerei. Aplicația trece apoi la desenarea zonei de acoperire.
Operatorul marchează cel puțin trei puncte pe conturul zonei vizibile și apasă Salvează acoperirea. Ultimul punct înapoi elimină ultimul punct adăugat. Anulează renunță la conturul nesalvat.
Aplicația proiectează colțurile cadrului încărcat pe dreptunghiul care încadrează conturul. Cu filtrul de acoperire activ, detecțiile proiectate în afara poligonului sunt excluse din heatmap și telemetrie. O cameră nouă contribuie la harta globală după stabilirea poziției și a acoperirii.
Pentru o cameră existentă, Plasează camera actualizează poziția marcajului, iar Desenează acoperirea actualizează atât conturul zonei vizibile, cât și proiecția detecțiilor. Conturul de pe hartă și ROI-ul trasat pe feed se aplică împreună când ambele filtre sunt active.
Versiunea 7.4 — Detector configurabil pentru fiecare cameră
În panoul Detectorul camerei selectate, operatorul poate alege modelul de detecție, pragul de încredere, dimensiunea medie a unei persoane în pixeli și contrastul minim. Dimensiunea și contrastul se aplică modurilor care folosesc detectorul geometric P2P-Blob.
Fiecare cameră reține valorile sale în sesiunea curentă, inclusiv atunci când operatorul schimbă tabul sau feed-ul. O cameră nouă pornește cu modelul hibrid, pragul de încredere de 0,24, dimensiunea de 8 px și contrastul minim de 20.
La modificarea parametrilor, aplicația recalculează detecțiile camerei respective. Rezultatele unei inferențe pornite cu setările vechi sunt ignorate. Pragul de alertă pentru densitate se aplică la nivelul festivalului.
Heatmap-ul global colorează zonele în funcție de numărul de detecții proiectate în Rază numărare. Paleta folosește o scară comună pentru toate camerele, cu rază implicită de 68 px pe hartă.
3. Arhitectura & Pipeline-ul Matematic Curent
La fiecare cadru procesat, fiecare cameră activă execută următorul flux:

Detecție Hibridă (processCameraFrame):

Procesarea citește modelul și parametrii din setările camerei care furnizează cadrul. În modul hibrid, combină detectorul P2P-Blob (izotropie pe 4 axe și gradient de perspectivă) cu inferența neuronală incrementală SAHI (COCO-SSD), cu fuziune prin NMS spațial.

Filtrarea zonei mulțimii (cam.videoIncludePolygon)

Când filtrul ROI este activ și există un contur salvat, aplicația verifică mai întâi dacă punctul de contact cu solul al detecției se află în poligonul trasat pe feed.

Filtrare Manuală a Structurilor (cam.exclusionZones):

Verifică prin algoritmul Ray-Casting (pointInPolygon) dacă foot_point sau centrul bbox se află într-un poligon de excepție definit de operator. Dacă da, detecția este ignorată.

Proiecție Omografică (applyHomography):

Pentru un fișier încărcat, matricea este calculată automat din colțurile cadrului și dreptunghiul care încadrează acoperirea trasată pe hartă. Camerele presetate folosesc proiecția inițială până când operatorul salvează un nou contur. Transformă punctul de contact cu solul $(x_{\text{foot}}, y_{\text{foot}})$ în coordonate pe harta 2D prin matricea $3 \times 3$ a camerei:

[
u
′
v
′
w
]
=
H
⋅
[
x
foot
y
foot
1
]
,
X
map
=
u
′
w
,
Y
map
=
v
′
w
​
  
u 
′
 
v 
′
 
w
​
  
​
 =H⋅ 
​
  
x 
foot
​
 
y 
foot
​
 
1
​
  
​
 ,X 
map
​
 = 
w
u 
′
 
​
 ,Y 
map
​
 = 
w
v 
′
 
​
 

Filtrare Limite Hartă (FOV Clipping):

Verifică dacă $(X_{\text{map}}, Y_{\text{map}})$ aparține poligonului cam.fovPolygonMap.

Agregare Globală & Randare Heatmap (aggregateGlobalTelemetry & drawThermalHeatmap):

Agregă detecțiile proiectate ale camerelor active în telemetria globală. Heatmap-ul însumează detecțiile din jurul fiecărei celule, apoi netezește contururile printr-un filtru Gaussian separabil. Culorile folosesc maximul global al cadrului și o referință minimă de 12 detecții pentru capătul roșu al paletei.

Exemplu de telemetrie globală
Exemplul include un singur punct reprezentativ din lista de detecții.

{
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
      "map_position": [
        145,
        495
      ],
      "direction_deg": 270
    }
  ],
  "total_people_in_bounds": 48,
  "excluded_out_of_fov": 12,
  "max_density_sqm": 1.32,
  "points_2d": [
    {
      "id": "CAM-02-14",
      "camera_id": "CAM-02",
      "x": 176.3,
      "y": 218.6,
      "dwell_sec": 11.4
    }
  ],
  "queues": [
    {
      "zone_id": "Bar Nord",
      "count": 48,
      "est_wait_min": 10.7,
      "status": "HIGH",
      "map_center": [
        160,
        340
      ]
    }
  ],
  "alerts": [
    {
      "type": "QUEUE_BOTTLENECK",
      "severity": "MEDIUM",
      "x": 160,
      "y": 340,
      "message": "Coadă critică la Bar Nord: 48 pers (~10.7 min).",
      "action": "Deschide casă suplimentară la Bar Nord și trimite notificare push către zonele libere."
    }
  ]
}
4. Ghid Rapid de Utilizare pentru Operator
Alege sau adaugă camera. Apasă Adaugă Cameră, apoi dă click pe locul unde este montată, direct pe Harta Main Festival. Pentru o cameră existentă, selectează-i tabul și apasă Plasează camera deasupra hărții.
Trasează acoperirea. După plasarea unei camere noi, marchează minimum trei puncte pe conturul zonei vizibile și apasă Salvează acoperirea. Pentru a edita acest contur ulterior, selectează camera și apasă Desenează acoperirea.
Încarcă imaginea sau videoclipul. Apasă Upload Feed. Aplicația proiectează automat colțurile cadrului în zona configurată pe hartă.
Delimitează mulțimea pe feed. În Zonă de interes (ROI) → Desenează limitele, marchează cel puțin trei puncte pe conturul mulțimii și apasă Salvează. Folosește Șterge limitele pentru a elimina conturul sau debifează Activ pentru a suspenda filtrul ROI.
Configurează excepțiile sau cozile, dacă ai nevoie. Folosește Desenează Excepție pentru obstacole și + Zonă de coadă pentru monitorizarea unei cozi.
Ajustează detectorul camerei selectate. Alege modelul și reglează sensibilitatea, dimensiunea în pixeli și contrastul după perspectiva camerei. Schimbă tabul pentru a configura altă cameră.
Verifică heatmap-ul. Activează Limite camere și ROI ca să vezi contururile pe harta globală. Reglează Rază numărare și Intensitate după nevoie.








