from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "BEACH, PLEASE! — Panou Organizatori API"
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: List[str] = ["*"]

    # Supabase Free
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""

    # OpenCV + YOLO
    YOLO_MODEL_PATH: str = "yolov8n.pt"
    YOLO_CONFIDENCE: float = 0.35
    ENABLE_BACKGROUND_CV_WORKER: bool = True
    CV_TICK_SECONDS: float = 3.0

    # LLM opțional pentru Alertă AI (Fereastra 6)
    LLM_API_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"

    # Cheie integrare inter-module pentru proiectul final
    MODULE_INTEGRATION_KEY: str = "bp-dev-module-key-2026"

    # Căi locale
    BASE_DIR: Path = Path(__file__).resolve().parents[2]
    LOCAL_DB_PATH: Path = BASE_DIR / "data" / "local_state.json"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
