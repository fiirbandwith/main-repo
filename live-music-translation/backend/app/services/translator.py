"""TranslatorWorker: llama-server (OpenAI-compatible) translation to EN and RO.

Falls back to offline Argos Translate (en_ro.argosmodel, CPU, English sources
only) when the LLM server is unreachable or returns malformed JSON. Every
result says which path produced it: "llm", "argos" or "none".
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from typing import List, Optional

import httpx

from app.config import ARGOS_MODEL_PATH, LLAMA_API_KEY, LLAMA_SERVER_URL

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You translate song lyrics, sung in any language, into English (`en`) and "
    "Romanian (`ro`).\n"
    "- Translate the meaning naturally; do not invent or add lines.\n"
    "- If the lyric is already English or Romanian, that field is the cleaned original.\n"
    "- Speech-to-text input may be noisy: fix obvious mishearings using the song context.\n"
    "- Respond ONLY with valid JSON in the requested shape."
)

_COMMON_ENGLISH = {
    "the", "you", "and", "i", "to", "me", "my", "it", "of", "is", "your", "that",
    "we", "be", "so", "with", "what", "when", "can", "this", "dont", "im",
}


def looks_english(text: str) -> bool:
    """Rough guess, used only when nothing else says what language lyrics are in."""
    words = re.findall(r"[a-z]+", text.lower().replace("'", ""))
    return bool(words) and sum(w in _COMMON_ENGLISH for w in words) / len(words) > 0.2


def parse_json(content: str):
    """First JSON object/array in an LLM reply, ignoring fences and chatter."""
    match = re.search(r"[\[{]", content or "")
    if not match:
        raise ValueError(f"no JSON in LLM reply: {content!r:.120}")
    return json.JSONDecoder().raw_decode(content, match.start())[0]


def _pair(item) -> Optional[dict]:
    if not isinstance(item, dict):
        return None
    en = str(item.get("en") or "").strip()
    ro = str(item.get("ro") or "").strip()
    return {"en": en, "ro": ro, "source": "llm"} if en and ro else None


class Translator:
    def __init__(self) -> None:
        headers = {"Authorization": f"Bearer {LLAMA_API_KEY}"} if LLAMA_API_KEY else {}
        self._client = httpx.AsyncClient(
            base_url=LLAMA_SERVER_URL, timeout=15.0, headers=headers
        )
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
    async def _chat(self, user_msg: str, max_tokens: int, timeout: float):
        resp = await self._client.post(
            "/v1/chat/completions",
            json={
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.2,
                "max_tokens": max_tokens,
                # Reasoning models otherwise spend max_tokens thinking and reply empty.
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        return parse_json(resp.json()["choices"][0]["message"]["content"])

    async def translate_line(
        self,
        raw_text: str,
        title: str,
        artist: str,
        prev_lines: Optional[List[str]] = None,
        language: str = "und",
    ) -> dict:
        """Returns {"en", "ro", "source"} for one lyric line."""
        context = ""
        if prev_lines:
            context = "Previous lines for context:\n" + "\n".join(prev_lines[-2:]) + "\n"

        user_msg = (
            f"Song: {title} by {artist}\n"
            f"Lyric language code: {language}\n"
            f"{context}"
            f"Lyric line: {raw_text}\n"
            'Return ONLY JSON: {"en": "...", "ro": "..."}'
        )

        try:
            result = _pair(await self._chat(user_msg, max_tokens=300, timeout=10.0))
            if result is None:
                raise ValueError("LLM returned empty translations")
            self.llama_ok = True
            return result
        except Exception as exc:
            log.warning("llama translation failed (%r), using fallback", exc)
            self.llama_ok = False
            return await asyncio.to_thread(self._fallback, raw_text, language)

    async def translate_batch(
        self, lines: List[str], title: str, artist: str
    ) -> tuple[Optional[str], dict[int, dict]]:
        """Returns (language code, {line index: translation}); missing lines are omitted."""
        numbered = "\n".join(f"{i}. {line}" for i, line in enumerate(lines))
        user_msg = (
            f"Song: {title} by {artist}\n"
            f"Lyric lines:\n{numbered}\n"
            'Return ONLY JSON: {"language": "<ISO 639-1 code of the lyrics>", '
            '"lines": [{"i": 0, "en": "...", "ro": "..."}]} with one entry per line.'
        )
        try:
            data = await self._chat(user_msg, max_tokens=1800, timeout=40.0)
            done = {}
            for item in data["lines"]:
                result = _pair(item)
                if result and 0 <= int(item["i"]) < len(lines):
                    done[int(item["i"])] = result
            return str(data.get("language") or "").lower() or None, done
        except Exception as exc:
            log.warning("llama batch translation failed (%r); translating per line", exc)
            return None, {}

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

    def _fallback(self, text: str, language: str) -> dict:
        """Offline CPU fallback: Argos en->ro. Never fakes a translation."""
        if language == "ro":
            return {"en": "", "ro": text, "source": "none"}
        if language != "en":
            return {"en": "", "ro": "", "source": "none"}
        try:
            self._ensure_argos()
            import argostranslate.translate

            ro = argostranslate.translate.translate(text, "en", "ro")
            return {"en": text, "ro": ro, "source": "argos"}
        except Exception as exc:
            log.error("Argos fallback failed: %s", exc)
            return {"en": text, "ro": "", "source": "none"}


# Process-wide singleton shared by all booth stages.
translator = Translator()