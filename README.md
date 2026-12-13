# Projects

Each project belongs in its own top-level directory:

- [`machine-vision/`](machine-vision/README.md) — Festival Crowd Intelligence.
- [`live-music-translation/`](live-music-translation/docs/ARCHITECTURE_AND_PLAN.md) — real-time live music lyrics, track identification, and English/Romanian translation.
- `webapp/` — Beach Please festival web application.

## Run the integrated webapp on Windows 10/11

The integrated Next.js application uses three separate Python services:

- Main BEACH, PLEASE! API: `http://localhost:8000`
- Festival Crowd Intelligence (FCI): `http://localhost:8001`
- Live Lyrics and shared organizer music queue: `http://localhost:8090`
- Next.js webapp: `http://localhost:3000`

Live Lyrics can additionally use a local LLM server on port `8080`. Supabase is optional; the main backend can use local JSON storage.

### Prerequisites

- Git for Windows
- Node.js 20 LTS (npm is included)
- Python 3.11
- PowerShell and internet access for installing dependencies and downloading model weights

An NVIDIA GPU is recommended for computer-vision and audio inference, but is not required to start the webapp and test the service interfaces. The first FCI inference may download YOLO weights. The mobile app is not required for the webapp.

### Install Python dependencies

Use a separate virtual environment for each Python backend. These commands do not require PowerShell script activation:

```powershell
# Main BEACH, PLEASE! backend
Set-Location C:\Users\<you>\main-repo\webapp\beach-please-ops\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt

# FCI backend
Set-Location C:\Users\<you>\main-repo\machine-vision\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt

# Live Lyrics backend
Set-Location C:\Users\<you>\main-repo\live-music-translation\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt
```

Replace `<you>` with your Windows account folder. If your repository is elsewhere, use its actual path. PyTorch/CUDA setup varies by GPU and installed driver; for NVIDIA acceleration, install a compatible CUDA-enabled PyTorch build as described by the [PyTorch install selector](https://pytorch.org/get-started/locally/) before installing the relevant requirements.

### Install and configure the webapp

```powershell
Set-Location C:\Users\<you>\main-repo\webapp\beach-please-ops\desktop-web
npm ci
Copy-Item .env.example .env.local
```

The example environment file points to the local backend URLs above. Keep those defaults for a single-PC setup. If `.env.local` already exists, review it rather than overwriting it. The public map uses an OpenStreetMap background by default, so map tiles require internet access; an optional georeferenced map image can be configured with `NEXT_PUBLIC_FESTIVAL_MAP_IMAGE_URL`.

### Start all services

After installing the dependencies above, change back to the repository root and run the startup script (you can also invoke it by its full path from another working directory):

```powershell
.\scripts\Start-WebApp.ps1
```

The script is at [`scripts/Start-WebApp.ps1`](scripts/Start-WebApp.ps1). It discovers the repository root relative to its own location, so it does not depend on the current working directory or a hard-coded checkout path. It opens separate PowerShell windows for the main API, FCI, Live Lyrics API, the local LLM, and Next.js; leave those windows open while using the app. If a service port is already in use, that service is skipped with a warning.

The local LLM uses `C:\AI_Portable\engine\llama-server.exe` with `C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf` by default; set `LLM_MODEL_PATH` if the model is elsewhere. If either asset is missing, the script warns and continues starting the other services, but lyric translations will be unavailable until a compatible LLM is running at `http://localhost:8080`. This is llama.cpp's `llama-server`, not Ollama. The script starts already-installed services; it does not install dependencies or launch the mobile app. Follow the setup steps above first. You can also use `-WhatIf` to check the detected repository and planned service windows without starting them.

On macOS, use the Bash launcher after installing the same project dependencies:

```bash
chmod +x ./scripts/Start-WebApp.sh
./scripts/Start-WebApp.sh
```

It starts services directly in the background, without relying on Terminal.app. Logs are written to `$TMPDIR/start-webapp-logs/`. Services whose Python virtual environments are missing are reported while the remaining services are still started.

To start services manually instead, open five PowerShell terminals and leave each command running:

```powershell
# Terminal 1: main backend (8000)
Set-Location C:\Users\<you>\main-repo\webapp\beach-please-ops\backend
.\.venv\Scripts\python.exe run.py
```

```powershell
# Terminal 2: FCI (8001)
Set-Location C:\Users\<you>\main-repo\machine-vision\backend
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 3: local LLM for Live Lyrics (8080)
& "C:\AI_Portable\engine\llama-server.exe" -m "C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf" --n-gpu-layers 99 -c 8192 --port 8080 --parallel 2
```

```powershell
# Terminal 4: Live Lyrics API and music queue (8090)
Set-Location C:\Users\<you>\main-repo\live-music-translation\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8090
```

```powershell
# Terminal 5: Next.js webapp (3000)
Set-Location C:\Users\<you>\main-repo\webapp\beach-please-ops\desktop-web
npm run dev
```

Open:

- `http://localhost:3000/` — attendee site
- `http://localhost:3000/harta` — public festival map
- `http://localhost:3000/live-lyrics` — attendee live lyrics
- `http://localhost:3000/ops` — organizer dashboard, music queue, live feedback, and Crowd Intelligence

### Enable full Live Lyrics transcription and translation

The Live Lyrics API and queue can be started without the AI assets, but actual audio transcription/translation needs additional local components. The provided [`start_all.bat`](live-music-translation/backend/start_all.bat) expects:

- `C:\AI_Portable\engine\llama-server.exe`
- `C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf` (or set `LLM_MODEL_PATH`)
- FFmpeg available on `PATH` (the script also checks a specific WinGet install location)
- Whisper and UVR models; see [`ARCHITECTURE_AND_PLAN.md`](live-music-translation/docs/ARCHITECTURE_AND_PLAN.md) for the model paths and options

Once these are configured, run the script instead of the manual Live Lyrics API command:

```powershell
Set-Location C:\Users\<you>\main-repo\live-music-translation\backend
.\start_all.bat
```

The script starts/checks the local LLM on port `8080`, then launches the API on `8090`. It polls the LLM health endpoint without a timeout, so it can wait indefinitely if the executable, model, or server is unavailable. The audio service warms Whisper and UVR in the background; missing models appear as errors in that terminal. You can still use the organizer queue when running the API directly, but lyric inference will not be fully available.

### Verify and test

Check that these endpoints respond:

| Service | Check |
|---|---|
| Main backend | `http://localhost:8000/health` |
| FCI | `http://localhost:8001/api/health` |
| Live Lyrics API | `http://localhost:8090/healthz` |
| Local LLM (when configured) | `http://localhost:8080/health` |
| Webapp | `http://localhost:3000` |

Then test the public pages, the music queue (upload, reorder, play, stop, skip, remove), and Crowd Intelligence (camera selection, image/video analysis, map placement, and FOV drawing). Test `/live-lyrics` while audio is playing to check track and lyric updates; turn on **♫ Muzică** there to hear the stage in sync with the lyrics (mute the `/ops` preview to avoid hearing it twice). For a production frontend build, stop the development server and run:

```powershell
Set-Location C:\Users\<you>\main-repo\webapp\beach-please-ops\desktop-web
npm run build
```

Optional backend tests that do not require running inference models:

```powershell
Set-Location C:\Users\<you>\main-repo\machine-vision\backend
.\.venv\Scripts\python.exe tests\test_backend.py

Set-Location C:\Users\<you>\main-repo\live-music-translation\backend
.\.venv\Scripts\python.exe -m unittest tests.test_music_queue tests.test_pipeline
```

The organizer panel and service APIs do not have authentication. Run them on localhost or a trusted private network only; do not expose them directly to the public internet.

## Repository maintenance and feature integration

- [`docs/REPO_MAP_AND_INTEGRATION.md`](docs/REPO_MAP_AND_INTEGRATION.md) — repository layout, current service boundaries, and feature contracts.
- [`docs/CLAUDE_PARALLEL_WORKFLOW.md`](docs/CLAUDE_PARALLEL_WORKFLOW.md) — phased, conflict-avoiding workflow for the two Claude agents.
- Run `.\scripts\Update-Repositories.ps1` in PowerShell to fetch updates and fast-forward clean repository checkouts.
