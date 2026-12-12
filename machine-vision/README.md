# Festival Crowd Intelligence — frontend + backend

```
machine-vision/
├── backend/                 Python · FastAPI
│   ├── main.py              server de sine stătător (API + frontend static)
│   ├── fci/
│   │   ├── api.py           REST + WebSocket; create_router() se include în altă aplicație
│   │   ├── store.py         camere, setări, validare, salvare în data/state.json
│   │   ├── pipeline.py      filtre (ROI, excepții, acoperire), proiecție, cozi, densitate, alerte
│   │   ├── geometry.py      omografie, model fizic al camerei, calibrare prin repere
│   │   ├── detector.py      YOLO (Ultralytics) pe cadru complet + decupaje SAHI; metoda combinată
│   │   └── p2pnet.py        numărarea mulțimilor dense (un punct pe cap)
│   ├── tests/test_backend.py
│   └── requirements.txt
└── frontend/
    └── index.html           harta, heatmap, 3D, calibrare, upload; trimite cadre la ~650 ms
```

## Pornire

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8001
```

Deschide http://localhost:8001. Portul `8001` este implicit recomandat în repository-ul unificat pentru a evita conflictul cu backend-ul BEACH pe portul `8000`. La prima detecție, Ultralytics descarcă modelul `yolo11n.pt` (~6 MB).

Teste: `python tests/test_backend.py` (nu au nevoie de YOLO).

## Cine ce face

| Browser (frontend) | Server (backend) |
|---|---|
| Redă video/imagine/demo, harta 2D/3D, heatmap-ul | Detectează persoanele cu YOLO |
| Capturează un cadru la ~650 ms (cel mult unul în curs per cameră) și îl trimite | Aplică ROI-ul, excepțiile, proiecția și acoperirea |
| Desenează contururi, plasează camera, alege repere | Rezolvă calibrarea din repere |
| Trimite configurația când se schimbă (verificare la 400 ms) | Salvează configurația, calculează cozi, densitate, alerte |
| Primește telemetria prin WebSocket | Transmite telemetria tuturor clienților |

Simularea demo nu trimite imagini. Trimite casetele persoanelor simulate la `/detections`, iar serverul le tratează ca pe orice detecție.

## Mulțimi foarte dense: P2PNet

Din unghiurile înalte, în centrul unei mulțimi dense se văd doar capete de câțiva pixeli, iar YOLO nu le detectează.
Pentru asta există metoda **P2PNet**, un model de numărare a mulțimilor care pune un punct pe fiecare cap.

În panoul de detecție, la **Metodă**:

| Metodă | Când |
|---|---|
| Detector YOLO | persoane vizibile întregi: cozi, intrări, mulțimi rare |
| Numărare mulțime P2PNet | mulțimi foarte dense văzute de sus |
| Combinat | ambele: YOLO pentru persoanele mari, P2PNet pentru restul; un cap aflat în caseta YOLO nu se numără de două ori |

Cea mai simplă cale este presetarea **„Mulțime foarte densă (P2PNet + YOLO)”**, după ce ai desenat 🎯 Limite mulțime.
P2PNet rulează doar în zona aceea.

- **Prag P2PNet**: implicit 0.5. Coboară-l (0.35–0.45) dacă rămân capete nemarcate; urcă-l dacă apar puncte pe iarbă sau pe structuri.
- **Mărire zonă**: lasă ×1. Mărește doar dacă un cap are sub ~8 px în sursă. Modelul e antrenat pe capete de mărime medie, așa că mărirea excesivă scade numărul.
- Greutățile (`p2pnet_SHTechA.pth`, ~86 MB) se descarcă automat în `backend/models/` la prima folosire. Fără internet, descarcă manual
  https://github.com/TencentYoutuResearch/CrowdCounting-P2PNet/raw/main/weights/SHTechA.pth și salvează-l ca `backend/models/p2pnet_SHTechA.pth`.
- Viteză: cu placă video NVIDIA durează sub o secundă pe cadru. Pe procesor, câteva secunde la o zonă de ~1900×900 px.
  Cadrele se trimit tot la ~650 ms, dar serverul ține cel mult unul în lucru per cameră, deci numărătoarea se actualizează când termină.
- Punctele sunt capete, iar aplicația le folosește ca poziții pe sol. La unghiuri înalte diferența e neglijabilă.
  Alerta „posibilă cădere” funcționează doar pe casetele YOLO.

Pe placă video NVIDIA, instalează PyTorch cu suport CUDA (vezi https://pytorch.org) înainte de `pip install -r requirements.txt`.

## Reglarea detecției (pagina ⚙️ Calibrare camere)

Fiecare cameră are setările ei. Panoul arată după fiecare cadru ce s-a întâmplat: rezoluția primită, modelul,
câte persoane au venit din trecerea completă și câte din decupaje, zoom-ul efectiv și înălțimea casetelor.

| Setare | Ce face | Pentru mulțimi îndepărtate |
|---|---|---|
| Presetări | Persoane apropiate / Mulțime medie / Mulțime densă | „Mulțime densă / îndepărtată” |
| Model YOLO | `yolo11n` … `yolo11x`, plus orice fișier pus în `backend/models/` | `yolo11s` sau `yolo11m` |
| Rezoluție cadru trimis | Browserul trimite cadrul la rezoluția sursei (limitată), nu micșorat la 960×640 | 1920 sau Nativă |
| imgsz | Rezoluția la care rulează YOLO | 960–1280 |
| Prag încredere | Mai mic = mai multe persoane (și mai multe false) | 0.12–0.2 |
| Decupaje | Fără / 2×2 / 3×3 / 4×4 / personalizat (1–8 coloane × 1–8 rânduri) | 4×3 sau mai mult |
| Suprapunere | Cât se suprapun decupajele vecine | 20–30% |
| Concentrează pe ROI | Decupajele acoperă doar dreptunghiul „🎯 Limite mulțime”, nu tot cadrul | pornit |
| Trecere completă | Încă o trecere pe toată regiunea, pentru persoanele mari | pornit |
| NMS IoU | Mai mare = păstrează persoanele lipite una de alta | 0.65–0.75 |
| Max. detecții | Limita pe trecere (YOLO are implicit 300) | 2000+ |
| Casetă min./max. | Elimină casetele prea mici (zgomot) sau prea mari, în pixelii feed-ului | după caz |
| TTA | Augmentare la inferență: ~3× mai lent | opțional |

„Afișează decupajele” desenează exact decupajele folosite de server; „Arată și detecțiile excluse” desenează punctat
persoanele găsite de YOLO, dar eliminate de ROI, excepții sau acoperire.

Un model propriu (de ex. antrenat pe CrowdHuman) se pune în `backend/models/` și apare în listă. Detecția folosește clasa 0.

## API

| Metodă | Rută | Ce face |
|---|---|---|
| GET | `/api/health` | starea serverului și a detectorului |
| GET | `/api/detector/weights` | modelele YOLO care se pot alege per cameră |
| GET | `/api/map` | proiectul hărții canonice, inclusiv limitele GPS și POI-uri |
| GET / PUT | `/api/settings` | `meters_per_map_pixel`, `density_threshold`, `service_rate_per_min` |
| GET | `/api/cameras` | toate camerele |
| GET / PUT / DELETE | `/api/cameras/{id}` | o cameră; PUT creează sau actualizează. Când `align_pairs` se schimbă, serverul recalibrează și întoarce `{camera, align_solved, align_errors}` |
| POST | `/api/cameras/{id}/frame?media_time=&source_rev=` | corp: JPEG/PNG; detecție YOLO + filtre |
| POST | `/api/cameras/{id}/detections` | `{detections: [{bbox:[x1,y1,x2,y2], score, fallen?, kind?}], media_time?, source_rev}`, pentru un detector extern |
| GET | `/api/telemetry?tracks=false` | ultima telemetrie globală |
| WS | `/ws/telemetry?tracks=false` | telemetria la fiecare actualizare |

Cadrul trimis la `/frame` poate avea orice rezoluție (până la 3840 px); casetele și toate coordonatele de imagine rămân în spațiul cadrului FCI 960×640. Toate pozițiile de hartă — camere și FOV, puncte de persoane, centre de cozi și alerte/hotspot — folosesc coordonatele canonice `canonical_map_pixel` ale hărții festivalului (1400×920, cu originea în stânga-sus), iar `meters_per_map_pixel` pornește de la 0,35. `/api/telemetry` include dimensiunile, scara și limitele GPS în `map`, precum și pozițiile/FOV-urile camerelor în `cameras_map`; `/api/map` servește proiectul canonic complet.

Interfața FCI standalone păstrează canvasul istoric 960×640: randarea și evenimentele pointer aplică adaptoare independente X/Y între canvas și coordonatele canonice. Coordonatele trimise către API sunt întotdeauna 1400×920; canvasurile feed-ului, ROI-urile și casetele rămân 960×640.

Cu `tracks=true`, telemetria include și `camera_results` (casetele fiecărei camere, cu motivul excluderii). Frontend-ul îl folosește ca să deseneze casetele peste feed. O aplicație care are nevoie doar de hartă îl poate omite.

`source_rev` crește când o cameră își schimbă sursa sau setările de detecție. Serverul ignoră rezultatele întârziate de la o sursă veche.

## Integrare într-o aplicație mai mare

**Ca modul FastAPI** (același proces):

```python
from fci.api import create_router
from fci.store import Store

app.include_router(create_router(Store("date/festival.json"), prefix="/crowd"))
```

Toate rutele primesc prefixul (`/crowd/api/...`, `/crowd/ws/telemetry`). În frontend, setează adresa înainte de scriptul paginii:

```html
<script>window.FCI_API_BASE = 'https://server-ul-tau/crowd';</script>
```

**Ca serviciu separat:** pornește `uvicorn main:app --host 0.0.0.0 --port 8001`, iar aplicația ta consumă REST-ul și WebSocket-ul. CORS e deschis implicit. Restrânge-l cu `FCI_CORS_ORIGINS=https://app.ta`.

Variabile de mediu:

| Variabilă | Implicit | |
|---|---|---|
| `FCI_DATA_FILE` | `backend/data/state.json` | unde se salvează configurația |
| `FCI_YOLO_WEIGHTS` | `yolo11n.pt` | alt model YOLO (de ex. `yolo11s.pt`, mai precis, mai lent) |
| `FCI_CORS_ORIGINS` | `*` | originile permise, separate prin virgulă |
| `FCI_PORT` | `8001` | portul pentru pornirea `python main.py`; comanda Uvicorn de mai sus setează explicit portul |

## Limite cunoscute

- Starea de rulare (ultimele detecții, timpii de staționare) stă în memoria unui singur proces. Rulează un singur worker uvicorn.
- API-ul nu are autentificare. Pune-l în spatele autentificării aplicației gazdă.
- Fișierele încărcate nu se salvează pe server. După reîncărcarea paginii, camerele pornesc din nou pe simularea demo, cu configurația păstrată.
- Proiecția imagine → hartă există de două ori: în Python (pentru numărare) și în JS (doar pentru desen). Dacă schimbi modelul camerei, schimbă-l în ambele (`geometry.py` și `camToMap` din `index.html`).
