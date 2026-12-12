"""TranscriberWorker: faster-whisper wrapper with VAD (local CTranslate2 weights)."""
from __future__ import annotations

import logging
import os
import tempfile
import threading

import numpy as np
import soundfile as sf

from app.config import WHISPER_MODEL_PATH

log = logging.getLogger(__name__)


class Transcriber:
    """Lazy-loading, thread-safe faster-whisper wrapper."""

    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()
        self._device: str | None = None
        self.loaded = False
        self.last_error: str | None = None

    # ------------------------------------------------------------------
    def _ensure_loaded(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                try:
                    self._model = WhisperModel(
                        str(WHISPER_MODEL_PATH),
                        device="cuda",
                        compute_type="float16",
                        local_files_only=True,
                    )
                    self._device = "cuda"
                except Exception as exc:
                    log.warning("CUDA whisper load failed (%s), falling back to CPU", exc)
                    self.last_error = str(exc)
                    self._model = WhisperModel(
                        str(WHISPER_MODEL_PATH),
                        device="cpu",
                        compute_type="int8",
                        local_files_only=True,
                    )
                    self._device = "cpu"
                self.loaded = True
                log.info(
                    "faster-whisper model loaded from %s on %s",
                    WHISPER_MODEL_PATH,
                    self._device,
                )
        return self._model

    # ------------------------------------------------------------------
    def transcribe(self, audio_16k_mono: np.ndarray, sr: int = 16_000) -> list[dict]:
        """Blocking. Returns [{"start", "end", "text"}, ...] for detected speech."""
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="booth_stt_")
        os.close(fd)
        try:
            sf.write(path, audio_16k_mono, sr)
            model = self._ensure_loaded()
            try:
                return self._transcribe_file(model, path)
            except Exception as exc:
                if "cublas64_12.dll" not in str(exc).lower():
                    raise
                log.warning("Whisper CUDA inference failed (%s); retrying on CPU", exc)
                self.last_error = str(exc)
                from faster_whisper import WhisperModel

                with self._lock:
                    if self._device == "cuda":
                        self._model = WhisperModel(
                            str(WHISPER_MODEL_PATH),
                            device="cpu",
                            compute_type="int8",
                            local_files_only=True,
                        )
                        self._device = "cpu"
                    model = self._model
                return self._transcribe_file(model, path)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    @staticmethod
    def _transcribe_file(model, path: str) -> list[dict]:
        segments, _info = model.transcribe(path, vad_filter=True)
        return [
            {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments
            if s.text and s.text.strip()
        ]


# Process-wide singleton shared by all booth stages.
transcriber = Transcriber()