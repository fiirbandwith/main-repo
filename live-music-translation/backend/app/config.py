"""Central configuration for booth-translator-service.

All local AI assets live under C:\\AI_Portable (see ARCHITECTURE_AND_PLAN.md).
"""
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Ports / URLs
# ---------------------------------------------------------------------------
API_HOST = "0.0.0.0"
API_PORT = 8090
LLAMA_SERVER_URL = os.getenv("LLAMA_SERVER_URL", "http://localhost:8080")
# llama-server --api-key: sent as Bearer token; empty means no auth header.
LLAMA_API_KEY = os.getenv("LLAMA_API_KEY", "")

# ---------------------------------------------------------------------------
# Local AI assets (C:\AI_Portable)
# ---------------------------------------------------------------------------
AI_PORTABLE = Path(r"C:\AI_Portable")

# Multilingual model: a local CTranslate2 folder, or a faster-whisper name it downloads once.
_TURBO_DIR = AI_PORTABLE / "models" / "models" / "whisper-large-v3-turbo"
WHISPER_MODEL = os.getenv("WHISPER_MODEL") or (
    str(_TURBO_DIR) if _TURBO_DIR.is_dir() else "large-v3-turbo"
)
WHISPER_FALLBACK_MODEL = str(AI_PORTABLE / "models" / "models" / "whisper-base-en")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cuda")
UVR_MODEL_PATH = AI_PORTABLE / "models" / "UVR-MDX-NET-Voc_FT.onnx"
LLM_MODEL_PATH = Path(
    os.getenv("LLM_MODEL_PATH") or AI_PORTABLE / "models" / "gemma-4-E2B-it-Q4_K_M.gguf"
)
ARGOS_MODEL_PATH = AI_PORTABLE / "models" / "en_ro.argosmodel"

# ---------------------------------------------------------------------------
# Audio pipeline settings
# ---------------------------------------------------------------------------
SAMPLE_RATE = 44_100          # DJ booth stream rate
WHISPER_SAMPLE_RATE = 16_000  # faster-whisper input rate
CHUNK_SEC = float(os.getenv("CHUNK_SEC", "10.0"))    # sliding window length (longer = better text, more lag)
OVERLAP_SEC = float(os.getenv("OVERLAP_SEC", "2.0"))  # window overlap for dedup safety
STRIDE_SEC = CHUNK_SEC - OVERLAP_SEC  # 8s between window starts
UVR_PAD_SEC = 0.5             # extra audio around a window for vocal separation
TRACK_SNIPPET_SEC = 12.0      # raw-mix snippet used for song identification
# The ASR producer runs UVR+Whisper ahead of the playhead by at most this much,
# so lyric lines can be emitted at their timestamps instead of after they were
# heard. Lower it (or raise CHUNK_SEC) on slower GPUs; behavior degrades to
# emit-as-soon-as-ready rather than failing.
PROCESS_AHEAD_SEC = float(os.getenv("PROCESS_AHEAD_SEC", "20.0"))
# Playback never waits longer than this for Shazam/LRCLIB identification;
# identification keeps running and can still switch the stage to synced lyrics
# before the first transcribed line is emitted.
ID_WAIT_SEC = float(os.getenv("ID_WAIT_SEC", "3.0"))
MAX_RECENT_SEGMENTS = 50      # kept in-memory for GET /state hydration

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BACKEND_DIR = Path(__file__).resolve().parents[1]
TEMP_UI_DIR = BACKEND_DIR.parent / "temp-ui"
MUSIC_QUEUE_DIR = Path(
    os.getenv("MUSIC_QUEUE_DIR") or BACKEND_DIR / "data" / "music_queue"
).expanduser().resolve()