"""Speech adapters: Wispr Flow (primary) -> speech_recognition (fallback) -> text.

Audio arrives from the browser as a base64 16 kHz mono WAV. It is held in
memory only for the duration of the request and is never written to disk.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import time
import urllib.error
import urllib.request

from .seed import dictionary_context

log = logging.getLogger("bol_chemist.voice")

WISPR_BASE = os.environ.get("WISPRFLOW_API_BASE", "https://platform-api.wisprflow.ai/api/v1/dash")


class TranscriptionUnavailable(Exception):
    pass


class WisprFlowAdapter:
    """Wispr Flow Voice Interface REST API.

    POST {base}/api   {"audio": <b64 16kHz WAV>, "language": ["en", ...],
                       "context": {"app": {...}, "dictionary_context": [...]}}
    -> {"text": "...", "detected_language": "en", ...}
    GET  {base}/warmup_dash -> {"status": "warmed"}
    """

    name = "wisprflow"
    WARM_TTL = 60.0

    def __init__(self, api_key: str, languages: list[str] | None = None, timeout: float = 20.0):
        self.api_key = api_key
        self.languages = languages or ["en"]
        self.timeout = timeout
        self._warmed_at = 0.0

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def warmup(self) -> bool:
        if time.time() - self._warmed_at < self.WARM_TTL:
            return True
        try:
            req = urllib.request.Request(f"{WISPR_BASE}/warmup_dash", headers=self._headers(), method="GET")
            with urllib.request.urlopen(req, timeout=5) as r:
                ok = r.status == 200
            if ok:
                self._warmed_at = time.time()
            return ok
        except (urllib.error.URLError, OSError) as e:
            log.info("Wispr warmup failed: %s", e)
            return False

    def transcribe(self, wav_b64: str, stock: dict | None = None) -> str:
        body = {
            "audio": wav_b64,
            "language": self.languages,
            "context": {
                "app": {"name": "Bol Chemist", "type": "other"},
                "dictionary_context": dictionary_context(stock),
            },
        }
        req = urllib.request.Request(f"{WISPR_BASE}/api", data=json.dumps(body).encode(),
                                     headers=self._headers(), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise TranscriptionUnavailable(f"Wispr Flow HTTP {e.code}") from e
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise TranscriptionUnavailable(f"Wispr Flow unreachable: {e}") from e
        text = (data.get("text") or "").strip()
        if not text:
            raise TranscriptionUnavailable("Wispr Flow returned no text")
        return text


class SpeechRecognitionAdapter:
    """Fallback via the `speech_recognition` package (Google Web Speech, en-IN)."""

    name = "speech_recognition"

    def __init__(self, language: str = "en-IN"):
        import speech_recognition as sr  # noqa: F401  (raises ImportError if absent)
        self.language = language

    def warmup(self) -> bool:
        return True

    def transcribe(self, wav_b64: str, stock: dict | None = None) -> str:
        import speech_recognition as sr
        rec = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(base64.b64decode(wav_b64))) as src:
            audio = rec.record(src)
        try:
            return rec.recognize_google(audio, language=self.language)
        except sr.UnknownValueError as e:
            raise TranscriptionUnavailable("Speech not understood") from e
        except sr.RequestError as e:
            raise TranscriptionUnavailable(f"speech_recognition offline: {e}") from e


class VoiceService:
    """Tries adapters in order; the UI always keeps typed text / samples as final fallback."""

    def __init__(self, adapters: list | None = None):
        if adapters is None:
            adapters = []
            key = os.environ.get("WISPRFLOW_API_KEY", "").strip()
            if key:
                langs = [x.strip() for x in os.environ.get("WISPRFLOW_LANGUAGES", "en").split(",") if x.strip()]
                adapters.append(WisprFlowAdapter(key, langs))
            if os.environ.get("BOL_DISABLE_SR", "") != "1":
                try:
                    adapters.append(SpeechRecognitionAdapter(os.environ.get("SR_LANGUAGE", "en-IN")))
                except ImportError:
                    log.info("speech_recognition not installed; skipping fallback")
        self.adapters = adapters

    @property
    def engines(self) -> list[str]:
        return [a.name for a in self.adapters] + ["text"]

    def warmup(self) -> None:
        for a in self.adapters:
            try:
                a.warmup()
            except Exception:  # noqa: BLE001 - warmup is best effort
                pass

    def transcribe(self, wav_b64: str, stock: dict | None = None) -> tuple[str, str]:
        errors = []
        for a in self.adapters:
            try:
                return a.transcribe(wav_b64, stock), a.name
            except TranscriptionUnavailable as e:
                errors.append(f"{a.name}: {e}")
            except Exception as e:  # noqa: BLE001 - never crash the counter on STT
                errors.append(f"{a.name}: {e}")
        raise TranscriptionUnavailable(
            "; ".join(errors) or "No speech engine configured. Type the prescription or tap a sample.")


class ReadBack:
    """Optional server-side read-back via pyttsx3 (the UI also offers browser speech)."""

    def __init__(self):
        self.engine = None
        if os.environ.get("BOL_TTS", "") == "pyttsx3":
            try:
                import pyttsx3
                self.engine = pyttsx3.init()
            except Exception:  # noqa: BLE001
                self.engine = None

    @property
    def available(self) -> bool:
        return self.engine is not None

    def say(self, text: str) -> bool:
        if not self.engine:
            return False
        self.engine.say(text)
        self.engine.runAndWait()
        return True
