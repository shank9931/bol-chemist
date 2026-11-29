"""Counter UI server. Python standard library only (http.server)."""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import slips
from .seed import SAMPLE_UTTERANCES
from .session import Session, SessionError
from .store import Store
from .voice import ReadBack, TranscriptionUnavailable, VoiceService

log = logging.getLogger("bol_chemist")
STATIC_DIR = Path(__file__).parent / "static"
MAX_BODY = 30 * 1024 * 1024  # 6 min of 16 kHz WAV, base64


class App:
    """Everything the HTTP layer needs, constructed once (and in tests)."""

    def __init__(self, store: Store | None = None, voice: VoiceService | None = None):
        self.store = store or Store()
        self.session = Session(self.store)
        self.voice = voice or VoiceService()
        self.readback = ReadBack()

    def state(self) -> dict:
        return {
            "session": self.session.snapshot(),
            "stockData": self.store.stock,
            "dispensingLedger": list(reversed(self.store.ledger[-25:])),
            "shortageFlags": list(reversed(self.store.shortages[-25:])),
            "next_token": self.store.next_token_number(),
            "engines": self.voice.engines,
            "server_tts": self.readback.available,
            "samples": SAMPLE_UTTERANCES,
            "languages": slips.LANGUAGES,
            "counterPrompts": {k: {"use": v["use"], "icon": v["icon"], "en": v["en"]}
                               for k, v in slips.COUNTER_PROMPTS.items()},
        }


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "BolChemist/0.1"

        def log_message(self, fmt, *args):  # quieter logs, never log bodies (audio)
            log.info("%s %s", self.command, self.path.split("?")[0])

        # -------------------------------------------------------- helpers
        def _send(self, status: int, body: bytes, ctype: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, payload, status: int = 200) -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _html(self, text: str, status: int = 200) -> None:
            self._send(status, text.encode("utf-8"), "text/html; charset=utf-8")

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("Request too large")
            raw = self.rfile.read(n) if n else b"{}"
            return json.loads(raw or b"{}")

        def _error(self, msg: str, status: int = 400) -> None:
            self._json({"error": msg, **app.state()}, status)

        # -------------------------------------------------------- GET
        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            q = parse_qs(url.query)
            lang = (q.get("lang") or ["en"])[0]
            path = url.path

            if path in ("/", "/index.html"):
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/api/state":
                return self._json(app.state())
            if path == "/healthz":
                return self._json({"ok": True})

            m = re.fullmatch(r"/(slip|intermediary)/([0-9a-f]{6,32})", path)
            if m:
                rec = app.store.find_ledger(m.group(2))
                if not rec:
                    return self._html("<h1>Locked</h1><p>Slip unlocks only after confirmation.</p>", 404)
                if m.group(1) == "slip":
                    return self._html(slips.render_slip_html(rec, lang))
                return self._html(slips.render_intermediary_html(rec, lang))
            m = re.fullmatch(r"/prompt/([a-z_]+)", path)
            if m:
                try:
                    return self._html(slips.render_prompt_html(m.group(1), lang))
                except KeyError:
                    return self._html("<h1>Unknown card</h1>", 404)
            return self._html("<h1>Not found</h1>", 404)

        def _static(self, rel: str) -> None:
            target = (STATIC_DIR / rel).resolve()
            if STATIC_DIR.resolve() not in target.parents or not target.is_file():
                return self._html("<h1>Not found</h1>", 404)
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript",):
                ctype += "; charset=utf-8"
            self._send(200, target.read_bytes(), ctype)

        # -------------------------------------------------------- POST
        def do_POST(self):  # noqa: N802
            path = urlparse(self.path).path
            try:
                body = self._body()
            except (ValueError, json.JSONDecodeError) as e:
                return self._error(f"Bad request: {e}")
            s = app.session
            try:
                if path == "/api/ptt/start":
                    s.ptt_start()
                    threading.Thread(target=app.voice.warmup, daemon=True).start()
                elif path == "/api/ptt/stop":
                    audio = body.get("audio_wav_b64") or ""
                    if not audio:
                        s.ptt_cancel("No audio captured. Type or tap a sample.")
                    else:
                        try:
                            text, engine = app.voice.transcribe(audio, app.store.stock)
                        except TranscriptionUnavailable as e:
                            s.ptt_cancel(f"Speech engine unavailable ({e}). Use typed text or samples.")
                            return self._json({"stt_error": str(e), **app.state()})
                        finally:
                            audio = body = None  # drop raw audio immediately
                        s.handle_utterance(text)
                        return self._json({"engine": engine, "transcript": text, **app.state()})
                elif path == "/api/ptt/cancel":
                    s.ptt_cancel()
                elif path == "/api/utterance":
                    s.handle_utterance(str(body.get("text", ""))[:2000])
                elif path == "/api/confirm":
                    qty = body.get("qty")
                    s.confirm(body.get("mode", "available"),
                              qty=int(qty) if qty not in (None, "") else None,
                              stock_id=body.get("stock_id") or None)
                elif path == "/api/resolve":
                    s.resolve(int(body.get("index", -1)), body.get("fields") or {})
                elif path == "/api/remove_item":
                    s.remove_item(int(body.get("index", -1)))
                elif path == "/api/respeak":
                    s.respeak()
                elif path == "/api/clear":
                    s.clear()
                elif path == "/api/readback":
                    app.readback.say(s.readout or s.message)
                elif path == "/api/reset_demo":
                    app.store.reset()
                    s.clear()
                else:
                    return self._error("Unknown endpoint", 404)
            except SessionError as e:
                return self._error(str(e), 409)
            except (TypeError, ValueError) as e:
                return self._error(f"Invalid input: {e}")
            return self._json(app.state())

    return Handler


def serve(host: str | None = None, port: int | None = None, app: App | None = None) -> None:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(message)s")
    host = host or os.environ.get("HOST", "127.0.0.1")
    port = int(port or os.environ.get("PORT", "8000"))
    app = app or App()
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    shown = "localhost" if host in ("0.0.0.0", "127.0.0.1") else host
    log.info("Bol Chemist Counter UI on http://%s:%d  (speech engines: %s)", shown, port, ", ".join(app.voice.engines))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
