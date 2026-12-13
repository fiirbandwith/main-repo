#!/bin/bash

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SCRIPT_PATH="$SCRIPT_DIR/$(basename "${BASH_SOURCE[0]}")"

find_repository_root() {
    local current_path="$SCRIPT_DIR"

    while true; do
        if [[ -f "$current_path/webapp/beach-please-ops/backend/run.py" &&
              -f "$current_path/webapp/beach-please-ops/desktop-web/package.json" &&
              -f "$current_path/machine-vision/backend/main.py" &&
              -f "$current_path/live-music-translation/backend/app/main.py" ]]; then
            printf '%s\n' "$current_path"
            return 0
        fi

        [[ "$current_path" == "/" ]] && break
        current_path="$(dirname "$current_path")"
    done

    printf '%s\n' "Could not find the repository root above '$SCRIPT_DIR'. Keep this script inside the repository's scripts folder." >&2
    return 1
}

REPOSITORY_ROOT="$(find_repository_root)" || exit 1
OPS_ROOT="$REPOSITORY_ROOT/webapp/beach-please-ops"
MAIN_BACKEND="$OPS_ROOT/backend"
FCI_BACKEND="$REPOSITORY_ROOT/machine-vision/backend"
LYRICS_BACKEND="$REPOSITORY_ROOT/live-music-translation/backend"
DESKTOP_WEB="$OPS_ROOT/desktop-web"

MAIN_PYTHON="$MAIN_BACKEND/.venv/bin/python"
FCI_PYTHON="$FCI_BACKEND/.venv/bin/python"
LYRICS_PYTHON="$LYRICS_BACKEND/.venv/bin/python"
LOG_DIRECTORY="${TMPDIR:-/tmp}/start-webapp-logs"

run_service() {
    case "$1" in
        main)
            cd "$MAIN_BACKEND" || exit 1
            exec "$MAIN_PYTHON" run.py
            ;;
        fci)
            cd "$FCI_BACKEND" || exit 1
            exec "$FCI_PYTHON" -m uvicorn main:app --host 127.0.0.1 --port 8001
            ;;
        lyrics)
            cd "$LYRICS_BACKEND" || exit 1
            exec "$LYRICS_PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8090
            ;;
        web)
            cd "$DESKTOP_WEB" || exit 1
            exec npm run dev
            ;;
        *)
            printf '%s\n' "Unknown service: $1" >&2
            exit 2
            ;;
    esac
}

if [[ "${1:-}" == "--service" ]]; then
    [[ $# -eq 2 ]] || {
        printf '%s\n' "Usage: $0 --service <main|fci|lyrics|web>" >&2
        exit 2
    }
    run_service "$2"
fi

port_is_listening() {
    command -v lsof >/dev/null 2>&1 &&
        lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
}

start_service() {
    local service_id="$1"
    local service_name="$2"
    local port="$3"
    local executable=""

    if port_is_listening "$port"; then
        printf '%s\n' "Port $port is already listening; skipping $service_name."
        return 0
    fi

    case "$service_id" in
        main) executable="$MAIN_PYTHON" ;;
        fci) executable="$FCI_PYTHON" ;;
        lyrics) executable="$LYRICS_PYTHON" ;;
        web)
            if ! command -v npm >/dev/null 2>&1; then
                printf '%s\n' "Cannot start $service_name: npm was not found on PATH." >&2
                return 1
            fi
            ;;
    esac

    if [[ -n "$executable" && ! -x "$executable" ]]; then
        printf '%s\n' "Cannot start $service_name: Python environment not found at $executable." >&2
        printf '%s\n' "Set up this backend's .venv as described in README.md, then run this script again." >&2
        return 1
    fi

    mkdir -p "$LOG_DIRECTORY"
    local log_file="$LOG_DIRECTORY/$service_id.log"
    nohup /bin/bash "$SCRIPT_PATH" --service "$service_id" >"$log_file" 2>&1 </dev/null &
    local process_id=$!
    sleep 2

    if kill -0 "$process_id" 2>/dev/null; then
        printf '%s\n' "Started $service_name in the background (PID $process_id)."
        printf '%s\n' "Log: $log_file"
        return 0
    fi

    printf '%s\n' "Could not start $service_name. Startup output:" >&2
    if [[ -f "$log_file" ]]; then
        sed -n '1,40p' "$log_file" >&2
    fi
    return 1
}

printf '%s\n' "Repository: $REPOSITORY_ROOT"
printf '%s\n' "Starting services in the background."

failed=0
start_service main "Main BEACH, PLEASE! API (8000)" 8000 || failed=1
start_service fci "Festival Crowd Intelligence (8001)" 8001 || failed=1
start_service lyrics "Live Lyrics API (8090)" 8090 || failed=1
start_service web "Next.js webapp (3000)" 3000 || failed=1

printf '\n'
printf '%s\n' "Webapp:       http://localhost:3000"
printf '%s\n' "Main API:     http://localhost:8000/health"
printf '%s\n' "FCI API:      http://localhost:8001/api/health"
printf '%s\n' "Live Lyrics:  http://localhost:8090/healthz"
printf '%s\n' "This script does not install dependencies, start the optional local LLM, or launch the mobile app."

exit "$failed"
