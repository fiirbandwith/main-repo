# BEACH, PLEASE! — Aplicație festival Costinești

## Varianta activă

Proiectul păstrează o singură aplicație: `beach-please-ops`. Este varianta mai nouă, în care experiența publică și panoul organizatorilor folosesc același backend FastAPI.

- `http://localhost:3000/` — ghidul public pentru participanți
- `http://localhost:3000/harta` — harta publică
- `http://localhost:3000/live-lyrics` — versurile live EN/RO
- `http://localhost:3000/ops` — panoul organizatorilor
- Backend comun: `http://localhost:8000`

`beach_please_costinesti_ui_synced.html` este o versiune separată, într-un singur fișier, a interfeței pentru participanți (program, ghid, zone, hartă). Se deschide direct în browser și nu include versurile live.

Varianta veche `beach-please/` a fost eliminată. Endpoint-ul `/api/festival` transformă datele CMS și coordonatele heatmap din backend în formatul cerut de pagina publică; `/api/v1/cms` este folosit de panoul organizatorilor.

## Structura repo-ului

```text
beach-please-ops/
├── backend/       FastAPI, CMS, hărți/heatmap, WebSockets și module AI
├── desktop-web/   Aplicația Next.js pentru participanți și organizatori
├── mobile-app/    Aplicația React Native + Expo pentru echipele din teren
├── shared/        Contracte de integrare și date inițiale
└── supabase/      Migrarea schemei și date inițiale pentru Supabase
```

## Pornire locală

Pornește backend-ul într-un terminal:

```powershell
cd beach-please-ops\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Pornește interfața web într-un alt terminal:

```powershell
cd beach-please-ops\desktop-web
npm install
npm run dev
```

Deschide `http://localhost:3000`. Pentru a conecta aplicația mobilă, urmează instrucțiunile din [README-ul proiectului](beach-please-ops/README.md).

Backend-ul poate rula cu stocare locală JSON; Supabase este opțional și se configurează prin fișierele `.env.example`.
