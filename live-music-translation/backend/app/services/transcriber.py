"""TranscriberWorker: faster-whisper wrapper tuned for sung vocals, any language."""
from __future__ import annotations

import logging
import re
import threading

import numpy as np

from app.config import WHISPER_DEVICE, WHISPER_FALLBACK_MODEL, WHISPER_MODEL

log = logging.getLogger(__name__)

# Phrases Whisper invents over music.
JUNK_PHRASES = (
    "thank you for watching",
    "thanks for watching",
    "please subscribe",
    "subtitles by",
    "amara.org",
)


def is_hallucination(segment) -> bool:
    text = segment.text.strip().lower()
    words = re.findall(r"\w+", text)
    return (
        getattr(segment, "avg_logprob", 0.0) < -1.0
        or getattr(segment, "compression_ratio", 1.0) > 2.4
        or any(phrase in text for phrase in JUNK_PHRASES)
        or (len(words) >= 4 and len(set(words)) == 1)
    )


class Transcriber:
    """Lazy-loading, thread-safe faster-whisper wrapper."""

    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()
        self._device: str | None = None
        self._model_name = WHISPER_MODEL
        self.loaded = False
        self.last_error: str | None = None

    # ------------------------------------------------------------------
    def _load(self, device: str):
        """Try the configured model, then the small local one (e.g. offline)."""
        from faster_whisper import WhisperModel

        compute_type = "float16" if device == "cuda" else "int8"
        try:
            model = WhisperModel(self._model_name, device=device, compute_type=compute_type)
        except Exception as exc:
            if self._model_name == WHISPER_FALLBACK_MODEL:
                raise
            log.warning("could not load %s on %s: %s", self._model_name, device, exc)
            self.last_error = str(exc)
            model = WhisperModel(
                WHISPER_FALLBACK_MODEL,
                device=device,
                compute_type=compute_type,
                local_files_only=True,
            )
            self._model_name = WHISPER_FALLBACK_MODEL
        self._device = device
        log.info("faster-whisper %s loaded on %s", self._model_name, device)
        return model

    def _ensure_loaded(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                try:
                    self._model = self._load(WHISPER_DEVICE)
                except Exception as exc:
                    if WHISPER_DEVICE == "cpu":
                        raise
                    log.warning("%s whisper load failed (%s), falling back to CPU", WHISPER_DEVICE, exc)
                    self.last_error = str(exc)
                    self._model = self._load("cpu")
                self.loaded = True
        return self._model

    # ------------------------------------------------------------------
    def transcribe(self, audio_16k_mono: np.ndarray, prompt: str = "") -> tuple[list[dict], str]:
        """Blocking. Returns ([{"start", "end", "text"}, ...], language code)."""
        model = self._ensure_loaded()
        try:
            return self._run(model, audio_16k_mono, prompt)
        except Exception as exc:
            if "cublas64_12.dll" not in str(exc).lower():
                raise
            log.warning("Whisper CUDA inference failed (%s); retrying on CPU", exc)
            self.last_error = str(exc)
            with self._lock:
                if self._device == "cuda":
                    self._model = self._load("cpu")
                model = self._model
            return self._run(model, audio_16k_mono, prompt)

    @staticmethod
    def _run(model, audio: np.ndarray, prompt: str) -> tuple[list[dict], str]:
        segments, info = model.transcribe(
            audio,
            language=None,
            beam_size=5,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
            # Default VAD is tuned for speech and drops singing.
            vad_filter=True,
            vad_parameters={"threshold": 0.3, "min_silence_duration_ms": 500},
            no_speech_threshold=0.5,
            word_timestamps=True,
        )
        lines = [
            {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments
            if s.text and s.text.strip() and not is_hallucination(s)
        ]
        return lines, getattr(info, "language", None) or "und"


# Process-wide singleton shared by all booth stages.
transcriber = Transcriber()
