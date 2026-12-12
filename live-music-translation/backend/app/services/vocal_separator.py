"""VocalSeparatorWorker: UVR-MDX-NET-Voc_FT.onnx wrapper (audio-separator)."""
from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

import numpy as np
import soundfile as sf

from app.config import UVR_MODEL_PATH

log = logging.getLogger(__name__)


def _to_mono(audio: np.ndarray) -> np.ndarray:
    if audio.ndim > 1:
        return audio.mean(axis=tuple(range(1, audio.ndim)))
    return audio


class VocalSeparator:
    """Lazy-loading, thread-safe wrapper around audio-separator."""

    def __init__(self) -> None:
        self._sep = None
        self._lock = threading.Lock()
        self.loaded = False
        self.last_error: str | None = None

    # ------------------------------------------------------------------
    def _ensure_loaded(self):
        if self._sep is not None:
            return self._sep
        with self._lock:
            if self._sep is None:
                import inspect

                from audio_separator.separator import Separator

                model_name = "UVR-MDX-NET-Voc_FT.onnx"
                common = dict(
                    output_format="wav",
                    output_single_stem="Vocals",
                    output_dir=str(Path(tempfile.gettempdir()) / "booth_vocals"),
                )
                params = inspect.signature(Separator.__init__).parameters
                if "model_file_dir" in params:
                    # audio-separator >= 0.4x: point at the local model dir.
                    self._sep = Separator(
                        model_file_dir=str(UVR_MODEL_PATH.parent), **common
                    )
                    self._sep.load_model(model_name)
                else:
                    # Older versions: resolve/download the model by name.
                    self._sep = Separator(model_file_name=model_name, **common)
                self.loaded = True
                log.info("UVR vocal separator loaded")
        return self._sep

    # ------------------------------------------------------------------
    def separate(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """Blocking. Returns the isolated vocal stem (mono) at input `sr`."""
        sep = self._ensure_loaded()
        fd, path = tempfile.mkstemp(suffix=".wav", prefix="booth_mix_")
        os.close(fd)
        try:
            frame_major = audio.T if audio.ndim == 2 else audio
            sf.write(path, frame_major, sr)
            result = sep.separate(path)

            # audio-separator returns either a list of output paths or a
            # (np.ndarray, sample_rate) tuple depending on version.
            if isinstance(result, tuple) and len(result) == 2:
                data, out_sr = result
                vocals = _to_mono(np.asarray(data, dtype=np.float32))
            else:
                output_dir = getattr(sep, "output_dir", None)
                files = []
                for output in result or []:
                    file_path = Path(output)
                    if (
                        not file_path.is_absolute()
                        and not file_path.exists()
                        and output_dir
                    ):
                        file_path = Path(output_dir) / file_path
                    files.append(file_path)
                if not files:
                    raise RuntimeError("vocal separator returned no stems")
                vocal_file = next(
                    (f for f in files if "vocal" in f.name.lower()), files[0]
                )
                vocals, out_sr = sf.read(str(vocal_file), dtype="float32")
                vocals = _to_mono(vocals)
                for f in files:
                    try:
                        f.unlink()
                    except OSError:
                        pass

            # Resample back to the stream rate if the model changed it.
            if out_sr != sr:
                n = int(round(len(vocals) * sr / out_sr))
                x_old = np.linspace(0.0, 1.0, len(vocals), endpoint=False)
                x_new = np.linspace(0.0, 1.0, n, endpoint=False)
                vocals = np.interp(x_new, x_old, vocals).astype(np.float32)
            return vocals.astype(np.float32)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass


# Process-wide singleton shared by all booth stages.
vocal_separator = VocalSeparator()