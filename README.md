# Festival Crowd Intelligence — frontend + backend

```
fci/
├── backend/                 Python · FastAPI
│   ├── main.py              server de sine stătător (API + frontend static)
│   ├── fci/
│   │   ├── api.py           REST + WebSocket; create_router() se include în altă aplicație
│   │   ├── store.py         camere, setări, validare, salvare în data/state.json
│   │   ├── pipeline.py      filtre (ROI, excepții, acoperire), proiecție, cozi, densitate, alerte
│   │   ├── geometry.py      omografie, model fizic al camerei, calibrare prin repere
│   │   └── detector.py      YOLO (Ultralytics) pe cadru complet + decupaje SAHI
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
uvicorn main:app --port 8000
```

Deschide http://localhost:8000. La prima detecție, Ultralytics descarcă modelul `yolo11n.pt` (~6 MB).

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

## API

| Metodă | Rută | Ce face |
|---|---|---|
| GET | `/api/health` | starea serverului și a detectorului |
| GET / PUT | `/api/settings` | `meters_per_map_pixel`, `density_threshold`, `service_rate_per_min` |
| GET | `/api/cameras` | toate camerele |
| GET / PUT / DELETE | `/api/cameras/{id}` | o cameră; PUT creează sau actualizează. Când `align_pairs` se schimbă, serverul recalibrează și întoarce `{camera, align_solved, align_errors}` |
| POST | `/api/cameras/{id}/frame?media_time=&source_rev=` | corp: JPEG/PNG; detecție YOLO + filtre |
| POST | `/api/cameras/{id}/detections` | `{detections: [{bbox:[x1,y1,x2,y2], score, fallen?}], media_time?, source_rev}`, pentru un detector extern |
| GET | `/api/telemetry?tracks=false` | ultima telemetrie globală |
| WS | `/ws/telemetry?tracks=false` | telemetria la fiecare actualizare |

Toate coordonatele de imagine sunt în spațiul 960×640, iar cele de hartă în pixeli de hartă. Schema completă a camerei apare în `/docs` (Swagger), generat automat de FastAPI.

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

**Ca serviciu separat:** pornește `uvicorn main:app`, iar aplicația ta consumă REST-ul și WebSocket-ul. CORS e deschis implicit. Restrânge-l cu `FCI_CORS_ORIGINS=https://app.ta`.

Variabile de mediu:

| Variabilă | Implicit | |
|---|---|---|
| `FCI_DATA_FILE` | `backend/data/state.json` | unde se salvează configurația |
| `FCI_YOLO_WEIGHTS` | `yolo11n.pt` | alt model YOLO (de ex. `yolo11s.pt`, mai precis, mai lent) |
| `FCI_CORS_ORIGINS` | `*` | originile permise, separate prin virgulă |

## Limite cunoscute

- Starea de rulare (ultimele detecții, timpii de staționare) stă în memoria unui singur proces. Rulează un singur worker uvicorn.
- API-ul nu are autentificare. Pune-l în spatele autentificării aplicației gazdă.
- Fișierele încărcate nu se salvează pe server. După reîncărcarea paginii, camerele pornesc din nou pe simularea demo, cu configurația păstrată.
- Proiecția imagine → hartă există de două ori: în Python (pentru numărare) și în JS (doar pentru desen). Dacă schimbi modelul camerei, schimbă-l în ambele (`geometry.py` și `camToMap` din `index.html`).
