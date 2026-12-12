@echo off
REM Launches llama-server (port 8080) + booth-translator-service FastAPI (port 8090)
setlocal

rem Make the winget FFmpeg install visible to audio-separator.
set "FFMPEG_BIN=C:\Users\ASUS\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
if exist "%FFMPEG_BIN%\ffmpeg.exe" set "PATH=%FFMPEG_BIN%;%PATH%"

if not defined LLM_MODEL_PATH set "LLM_MODEL_PATH=C:\AI_Portable\models\gemma-4-E2B-it-Q4_K_M.gguf"

rem Reuse an already-running llama-server; otherwise launch a new one.
powershell -NoProfile -Command "try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health' -TimeoutSec 2 -ErrorAction Stop; exit 0 } catch { exit 1 }" 2>nul
if errorlevel 1 (
  start "llama-server" "C:\AI_Portable\engine\llama-server.exe" ^
    -m "%LLM_MODEL_PATH%" ^
    --n-gpu-layers 99 -c 8192 --port 8080 --parallel 2
)

echo Waiting for llama-server health on port 8080...
:wait_loop
timeout /t 2 /nobreak >nul
powershell -NoProfile -Command "try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8080/health' -TimeoutSec 2 -ErrorAction Stop; if ($r.status -eq 'ok') { exit 0 }; exit 1 } catch { exit 1 }" 2>nul
if errorlevel 1 goto wait_loop

echo llama-server is ready.
cd /d "%~dp0"

rem Reuse an already-running FastAPI process on port 8090.
powershell -NoProfile -Command "try { $r=Invoke-RestMethod -Uri 'http://127.0.0.1:8090/healthz' -TimeoutSec 2 -ErrorAction Stop; exit 0 } catch { exit 1 }" 2>nul
if not errorlevel 1 (
  echo booth-translator-service is already running on port 8090.
  goto done
)

echo Starting booth-translator-service on port 8090...
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8090

:done
endlocal