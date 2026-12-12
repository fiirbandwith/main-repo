"""TranslatorWorker: llama-server (OpenAI-compatible) EN/RO translation.

Falls back to offline Argos Translate (en_ro.argosmodel, CPU) when the LLM
server is unreachable or returns malformed JSON.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
from typing import List, Optional

import httpx

from app.config import ARGOS_MODEL_PATH, LLAMA_SERVER_URL

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a real-time festival lyric transcriber and translator. "
    "You receive noisy speech-to-text output from live music vocals along with "
    "the detected song title and artist.\n"
    "1. Clean up obvious phonetic transcription errors using the song context, "
    "without inventing new verses.\n"
    "2. Output natural, singable English (`en`) and Romanian (`ro`) translations.\n"
    '3. Respond ONLY with valid JSON: {"en": "...", "ro": "..."}.'
)


class Translator:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(base_url=LLAMA_SERVER_URL, timeout=15.0)
        self._argos_lock = threading.Lock()
        self._argos_ready = False
        self.llama_ok: bool = False

    # ------------------------------------------------------------------
    async def check_llama(self) -> bool:
        """Ping the llama-server health endpoint."""
        try:
            resp = await self._client.get("/health", timeout=2.0)
            self.llama_ok = resp.status_code == 200
        except Exception:
            self.llama_ok = False
        return self.llama_ok

    # ------------------------------------------------------------------
    async def translate_line(
        self,
        raw_text: str,
        title: str,
        artist: str,
        prev_lines: Optional[List[str]] = None,
    ) -> dict:
        """Returns {"en": str, "ro": str} for one lyric line."""
        context = ""
        if prev_lines:
            context = "Previous lines for context:\n" + "\n".join(prev_lines[-2:]) + "\n"

        user_msg = (
            f"Song: {title} by {artist}\n"
            f"{context}"
            f"Noisy transcript line: {raw_text}\n"
            'Return ONLY JSON: {"en": "...", "ro": "..."}'
        )

        try:
            resp = await self._client.post(
                "/v1/chat/completions",
                json={
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "max_tokens": 300,
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            en = str(parsed.get("en", "")).strip()
            ro = str(parsed.get("ro", "")).strip()
            if en and ro:
                self.llama_ok = True
                return {"en": en, "ro": ro}
            raise ValueError("LLM returned empty translations")
        except Exception as exc:
            log.warning("llama translation failed (%s), using Argos fallback", exc)
            self.llama_ok = False
            return await asyncio.to_thread(self._argos_translate, raw_text)

    # ------------------------------------------------------------------
    def _ensure_argos(self) -> bool:
        if self._argos_ready:
            return True
        with self._argos_lock:
            if not self._argos_ready:
                import argostranslate.package

                argostranslate.package.install_from_path(str(ARGOS_MODEL_PATH))
                self._argos_ready = True
                log.info("Argos en->ro translation package installed")
        return True

    def _argos_translate(self, text: str) -> dict:
        """Offline CPU fallback: pass-through EN + Argos RO translation."""
        ro = text
        try:
            self._ensure_argos()
            import argostranslate.translate

            ro = argostranslate.translate.translate(text, "en", "ro")
        except Exception as exc:
            log.error("Argos fallback failed: %s", exc)
        return {"en": text, "ro": ro}


# Process-wide singleton shared by all booth stages.
translator = Translator()