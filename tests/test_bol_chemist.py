"""Non-interactive test suite for Bol Chemist.

Runs under pytest (`python -m pytest`) or standalone
(`python tests/test_bol_chemist.py`), exiting 0 only if every test passes.
No network, microphone or paid API is used.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import threading
import traceback
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["BOL_DISABLE_SR"] = "1"
os.environ.pop("WISPRFLOW_API_KEY", None)

from app import parser, slips  # noqa: E402
from app.seed import SAMPLE_UTTERANCES, dictionary_context, seed_stock  # noqa: E402
from app.session import COMMITTED, IDLE, LISTENING, REVIEW_READOUT, Session, SessionError  # noqa: E402
from app.store import Store  # noqa: E402
from app.voice import TranscriptionUnavailable, VoiceService, WisprFlowAdapter  # noqa: E402

GOLDEN = "Token 47. Paracetamol 500, one TDS, five days. Pantoprazole 40, one OD, ten days."


def mem_session() -> Session:
    return Session(Store(persist=False))


def item(parsed, name):
    return next(i for i in parsed["items"] if i["drug_name"] == name)


# ----------------------------------------------------------------------- parser
def test_golden_parse():
    p = parser.parse_utterance(GOLDEN, seed_stock(), 1)
    assert p["token"] == "Token 47"
    assert not p["needs_clarification"]
    para, pan = item(p, "Paracetamol"), item(p, "Pantoprazole")
    assert (para["dose_units"], para["frequency_per_day"], para["days"]) == (1, 3, 5)
    assert para["required_qty"] == 15 and para["shortfall_qty"] == 0 and para["available_qty"] == 120
    assert pan["required_qty"] == 10 and pan["available_qty"] == 6 and pan["shortfall_qty"] == 4
    assert para["strength"] == "500mg" and pan["strength"] == "40mg"
    assert para["timing_slots"] == ["morning", "afternoon", "night"]
    assert all(i["confidence"] >= 0.95 for i in p["items"])


def test_parse_output_schema():
    p = parser.parse_utterance(GOLDEN, seed_stock(), 1)
    assert {"token", "items", "needs_clarification"} <= set(p)
    keys = {"raw_text", "drug_name", "strength", "frequency_per_day", "dose_units", "days",
            "required_qty", "available_qty", "shortfall_qty", "confidence"}
    for it in p["items"]:
        assert keys <= set(it)
    json.dumps(p)


def test_golden_readout():
    p = parser.parse_utterance(GOLDEN, seed_stock(), 1)
    r = parser.build_readout(p)
    assert "Paracetamol available." in r
    assert "Pantoprazole, six in stock, four short." in r


def test_aliases_normalise():
    st = seed_stock()
    for alias, name in [("pcm", "Paracetamol"), ("pantop", "Pantoprazole"), ("amox", "Amoxicillin"),
                        ("met", "Metformin"), ("atorva", "Atorvastatin"), ("cet", "Cetirizine"),
                        ("dolo", "Paracetamol"), ("glycomet", "Metformin"), ("avil", "Cetirizine")]:
        p = parser.parse_utterance(f"Token 3 {alias} one OD five days", st, 1)
        assert [i["drug_name"] for i in p["items"]] == [name], alias


def test_hindi_and_english_numbers():
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
             "nine": 9, "ten": 10, "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
             "saat": 7, "aath": 8, "nau": 9, "das": 10}
    for w, n in words.items():
        assert parser.word_to_int(w) == n, w
        p = parser.parse_utterance(f"Token 5 cet 10 one OD {w} days", seed_stock(), 1)
        assert p["items"][0]["days"] == n, w
    assert parser.word_to_int("forty seven") == 47


def test_frequency_shorthand():
    for code, f in [("OD", 1), ("BD", 2), ("TDS", 3), ("QID", 4)]:
        p = parser.parse_utterance(f"Token 9 metformin 500 one {code} two days", seed_stock(), 1)
        it = p["items"][0]
        assert it["frequency_per_day"] == f and it["required_qty"] == f * 2, code
        assert len(it["timing_slots"]) == f


def test_code_mixed_cues():
    p = parser.parse_utterance("Token 51. Pan 40 subah khali pet, das din. PCM 500 do goli shaam, teen din.",
                               seed_stock(), 1)
    pan, pcm = item(p, "Pantoprazole"), item(p, "Paracetamol")
    assert pan["timing_slots"] == ["morning"] and pan["food_relation"] == "before_food" and pan["days"] == 10
    assert pcm["dose_units"] == 2 and pcm["timing_slots"] == ["evening"] and pcm["required_qty"] == 6
    p2 = parser.parse_utterance("Token 2 amox 500 ek goli teen baar paanch din khane ke baad", seed_stock(), 1)
    a = p2["items"][0]
    assert (a["frequency_per_day"], a["days"], a["food_relation"], a["required_qty"]) == (3, 5, "after_food", 15)
    p3 = parser.parse_utterance("Token 2 cet subah shaam, khane ke pehle, paanch din", seed_stock(), 1)
    assert p3["items"][0]["frequency_per_day"] == 2 and p3["items"][0]["food_relation"] == "before_food"


def test_default_token_flagged():
    p = parser.parse_utterance("Cet 10 one OD five days", seed_stock(), 52)
    assert p["token"] == "Token 52" and p["token_assumed"]
    assert any("assumed" in n for n in p["notes"])


def test_low_confidence_needs_clarification():
    p = parser.parse_utterance("Token 8 paracetamol 500 one tablet", seed_stock(), 1)
    assert p["needs_clarification"]
    assert p["items"][0]["confidence"] < parser.CLARIFY_THRESHOLD
    assert p["items"][0]["required_qty"] is None
    p2 = parser.parse_utterance("Token 8 paracetamol 650 one TDS five days", seed_stock(), 1)
    assert p2["needs_clarification"], "strength mismatch must be flagged"
    p3 = parser.parse_utterance("Token 8 hello there", seed_stock(), 1)
    assert p3["needs_clarification"] and not p3["items"]


def test_frequency_timing_conflict_blocks():
    # "Twice a day" but only an evening slot: quantity and slip would disagree.
    p = parser.parse_utterance("Token 52 Metformin 500 one BD shaam khane ke baad thirty days",
                               seed_stock(), 1)
    it = p["items"][0]
    assert p["needs_clarification"]
    assert it["confidence"] < parser.CLARIFY_THRESHOLD
    assert any(i.startswith("Conflict:") for i in it["issues"])
    s = mem_session()
    s.handle_utterance("Token 52 Metformin 500 one BD shaam khane ke baad thirty days")
    try:
        s.confirm("available")
        raise AssertionError("conflict must block confirm")
    except SessionError:
        pass
    s.resolve(0, {"frequency_per_day": 1})
    it = s.parsed["items"][0]
    assert it["timing_slots"] == ["evening"] and it["required_qty"] == 30
    assert s.snapshot()["can_commit"]


def test_fuzzy_phonetic_match():
    p = parser.parse_utterance("Token 4 paracetmol 500 one BD three days", seed_stock(), 1)
    assert p["items"][0]["drug_name"] == "Paracetamol"
    assert p["items"][0]["confidence"] < 1.0


def test_asr_forty_as_4d():
    # Real Google STT output for the golden utterance read by a Windows TTS voice
    heard = "token 47 Paracetamol 500 1 TDS 5 days pantoprazole 4D 1 OD 10 days"
    p = parser.parse_utterance(heard, seed_stock(), 1)
    assert not p["needs_clarification"]
    assert item(p, "Pantoprazole")["required_qty"] == 10 and item(p, "Pantoprazole")["shortfall_qty"] == 4
    p2 = parser.parse_utterance("token 2 paracetamol 4D 1 TDS 5 days", seed_stock(), 1)
    assert p2["needs_clarification"], "4D must not silently become 500"


def test_out_of_stock_readout():
    p = parser.parse_utterance("Token 49 atorva 10 one HS thirty days", seed_stock(), 1)
    it = p["items"][0]
    assert it["available_qty"] == 0 and it["shortfall_qty"] == 30 and it["timing_slots"] == ["night"]
    assert "out of stock" in parser.build_readout(p)


def test_commands():
    st = seed_stock()
    assert parser.parse_command("confirm", st) == {"command": "confirm"}
    assert parser.parse_command("give six", st) == {"command": "give_qty", "qty": 6, "stock_id": None}
    assert parser.parse_command("Give 6.", st)["qty"] == 6
    assert parser.parse_command("give six pantoprazole", st)["stock_id"] == "pantoprazole_40"
    assert parser.parse_command("give available", st) == {"command": "give_available"}
    assert parser.parse_command("re-speak", st) == {"command": "respeak"}
    assert parser.parse_command("clear", st) == {"command": "clear"}
    assert parser.parse_command(GOLDEN, st) is None


def test_all_samples_parse():
    s = mem_session()
    for u in SAMPLE_UTTERANCES:
        if parser.parse_command(u, s.store.stock):
            continue
        p = parser.parse_utterance(u, s.store.stock, 1)
        assert p["items"] and not p["needs_clarification"], u


# ----------------------------------------------------------------------- state machine
def test_golden_path_commit():
    s = mem_session()
    assert s.state == IDLE
    s.handle_utterance(GOLDEN)
    assert s.state == REVIEW_READOUT
    assert s.store.stock["pantoprazole_40"]["available_qty"] == 6, "no mutation before confirm"
    assert s.store.ledger == [] and s.store.shortages == []
    s.handle_utterance("give six")
    assert s.state == COMMITTED
    st = s.store.stock
    assert st["paracetamol_500"]["available_qty"] == 105
    assert st["pantoprazole_40"]["available_qty"] == 0
    rec = s.store.ledger[-1]
    assert rec["token"] == "Token 47" and rec["id"] == s.last_record_id and rec["confirmed_at_iso"]
    pan = next(i for i in rec["items"] if i["drug_name"] == "Pantoprazole")
    assert (pan["required_qty"], pan["dispensed_qty"], pan["shortfall_qty"]) == (10, 6, 4)
    assert pan["timing_slots"] == ["morning"] and pan["days"] == 10 and "food_relation" in pan
    assert len(s.store.shortages) == 1
    flag = s.store.shortages[0]
    assert flag["drug_name"] == "Pantoprazole" and flag["shortfall_qty"] == 4 and flag["token"] == "Token 47"


def test_ptt_states_and_no_autorecord():
    s = mem_session()
    assert s.state == IDLE, "never listening on load"
    s.ptt_start()
    assert s.state == LISTENING
    s.ptt_cancel()
    assert s.state == IDLE
    s.ptt_start()
    s.handle_utterance(GOLDEN)
    assert s.state == REVIEW_READOUT
    s.ptt_start()                      # speak a command during review
    s.handle_utterance("give available")
    assert s.state == COMMITTED


def test_confirm_blocked_until_resolved():
    s = mem_session()
    s.handle_utterance("Token 8 paracetamol 500 one tablet")
    assert s.parsed["needs_clarification"]
    try:
        s.confirm("available")
        raise AssertionError("commit should be blocked")
    except SessionError:
        pass
    assert s.store.ledger == [] and s.store.stock["paracetamol_500"]["available_qty"] == 120
    s.resolve(0, {"frequency_per_day": 3, "days": 5})
    assert not s.parsed["needs_clarification"]
    assert s.parsed["items"][0]["required_qty"] == 15
    s.confirm("available")
    assert s.state == COMMITTED and s.store.stock["paracetamol_500"]["available_qty"] == 105


def test_out_of_stock_flagged_on_commit():
    s = mem_session()
    s.handle_utterance("Token 49 atorva 10 one HS thirty days")
    s.handle_utterance("confirm")
    flag = s.store.shortages[-1]
    assert flag["reason"] == "out_of_stock" and flag["dispensed_qty"] == 0 and flag["shortfall_qty"] == 30


def test_give_qty_validation():
    s = mem_session()
    s.handle_utterance(GOLDEN)
    for bad in (7, 50):
        try:
            s.confirm("qty", qty=bad)
            raise AssertionError("over-dispense must be rejected")
        except SessionError:
            pass
    assert s.state == REVIEW_READOUT and s.store.ledger == []
    s.confirm("qty", qty=3)
    assert s.store.ledger[-1]["items"][1]["dispensed_qty"] == 3


def test_respeak_and_clear():
    s = mem_session()
    s.handle_utterance(GOLDEN)
    s.handle_utterance("re-speak")
    assert s.state == IDLE and s.parsed is None and s.store.ledger == []
    s.handle_utterance(GOLDEN)
    s.clear()
    assert s.state == IDLE and s.parsed is None


def test_next_token_increments():
    s = mem_session()
    s.handle_utterance(GOLDEN)
    s.handle_utterance("confirm")
    s.handle_utterance("Cet 10 one OD five days")
    assert s.parsed["token"] == "Token 48" and s.parsed["token_assumed"]


# ----------------------------------------------------------------------- store / privacy
def test_persistence_and_privacy():
    with tempfile.TemporaryDirectory() as d:
        s = Session(Store(d))
        s.handle_utterance(GOLDEN)
        s.handle_utterance("give six")
        files = sorted(p.name for p in Path(d).rglob("*") if p.is_file())
        assert files == ["state.json"], files
        data = json.loads((Path(d) / "state.json").read_text(encoding="utf-8"))
        assert set(data) == {"stockData", "dispensingLedger", "shortageFlags"}
        assert data["stockData"]["pantoprazole_40"]["available_qty"] == 0
        blob = json.dumps(data).lower()
        for forbidden in ("audio", "wav", "patient_name", "name\": \"mr"):
            assert forbidden not in blob
        reloaded = Store(d)
        assert len(reloaded.ledger) == 1 and len(reloaded.shortages) == 1


# ----------------------------------------------------------------------- slips
def test_slips_all_languages():
    s = mem_session()
    s.handle_utterance(GOLDEN)
    s.handle_utterance("give six")
    rec = s.store.ledger[-1]
    required = {"title", "token", "medicine", "morning", "afternoon", "evening", "night", "tablets",
                "days", "before_food", "after_food", "with_food", "unspecified", "given", "short", "food",
                "footer", "review_status"}
    for lang in ("en", "hi", "or", "te", "mr"):
        assert required <= set(slips.SLIP_TEMPLATES[lang]), lang
        html_ = slips.render_slip_html(rec, lang)
        assert "Pantoprazole 40mg" in html_ and "47" in html_
        assert slips.SLIP_TEMPLATES[lang]["short"].format(n=4) in html_
        assert slips.SLIP_TEMPLATES[lang]["morning"] in html_
        inter = slips.render_intermediary_html(rec, lang)
        assert slips.COUNTER_PROMPTS["shortage"][lang] in inter
        for pid in slips.COUNTER_PROMPTS:
            assert slips.COUNTER_PROMPTS[pid][lang]
            slips.render_prompt_html(pid, lang)


def test_slip_escapes_html():
    rec = {"token": "Token 1", "confirmed_at_iso": "2026-01-01T00:00:00", "items": [{
        "drug_name": "<script>x</script>", "strength": "1mg", "required_qty": 1, "dispensed_qty": 1,
        "shortfall_qty": 0, "timing_slots": ["morning"], "food_relation": "unspecified", "days": 1,
        "dose_units": 1}]}
    assert "<script>x" not in slips.render_slip_html(rec, "en")


# ----------------------------------------------------------------------- voice
def test_voice_fallback_chain():
    v = VoiceService(adapters=[])
    assert v.engines == ["text"]
    try:
        v.transcribe(base64.b64encode(b"RIFF").decode())
        raise AssertionError("expected TranscriptionUnavailable")
    except TranscriptionUnavailable:
        pass

    class Broken:
        name = "wisprflow"
        def warmup(self): return False
        def transcribe(self, *_): raise TranscriptionUnavailable("down")

    class Works:
        name = "fake"
        def warmup(self): return True
        def transcribe(self, *_): return GOLDEN

    text, engine = VoiceService(adapters=[Broken(), Works()]).transcribe("AAAA")
    assert text == GOLDEN and engine == "fake"


def test_wispr_request_shape():
    captured = {}

    class FakeResp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"text": "Token 47 pcm one TDS five days"}).encode()

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["auth"] = req.get_header("Authorization")
        captured["body"] = json.loads(req.data)
        return FakeResp()

    import app.voice as voice_mod
    orig = voice_mod.urllib.request.urlopen
    voice_mod.urllib.request.urlopen = fake_urlopen
    try:
        text = WisprFlowAdapter("test-key", ["en", "hi"]).transcribe("UklGRg==", seed_stock())
    finally:
        voice_mod.urllib.request.urlopen = orig
    assert text.startswith("Token 47")
    assert captured["url"].endswith("/api/v1/dash/api")
    assert captured["auth"] == "Bearer test-key"
    b = captured["body"]
    assert b["audio"] == "UklGRg==" and b["language"] == ["en", "hi"]
    dc = b["context"]["dictionary_context"]
    for w in ("Paracetamol", "Pantoprazole", "Amoxicillin", "Metformin", "Atorvastatin", "Cetirizine",
              "OD", "BD", "TDS", "subah", "shaam", "pcm"):
        assert w in dc, w
    assert dc == dictionary_context(seed_stock())


# ----------------------------------------------------------------------- HTTP server
def test_http_end_to_end():
    from http.server import ThreadingHTTPServer
    from app.server import App, make_handler

    app_ = App(store=Store(persist=False), voice=VoiceService(adapters=[]))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app_))
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    def call(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    try:
        code, html_ = call("/")
        assert code == 200 and "Bol Chemist" in html_
        code, body = call("/api/state")
        st = json.loads(body)
        assert st["session"]["state"] == "IDLE" and st["engines"] == ["text"]
        code, body = call("/api/confirm", {"mode": "available"})
        assert code == 409
        code, body = call("/api/utterance", {"text": GOLDEN})
        assert json.loads(body)["session"]["state"] == "REVIEW_READOUT"
        code, body = call("/api/utterance", {"text": "give six"})
        st = json.loads(body)
        rid = st["session"]["last_record_id"]
        assert st["session"]["state"] == "COMMITTED" and rid
        assert st["stockData"]["pantoprazole_40"]["available_qty"] == 0
        assert len(st["shortageFlags"]) == 1
        for path in (f"/slip/{rid}?lang=hi", f"/intermediary/{rid}?lang=te", "/prompt/wait?lang=or"):
            code, html_ = call(path)
            assert code == 200, path
        assert call("/slip/deadbeef00")[0] == 404
        code, body = call("/api/ptt/start", {})
        assert json.loads(body)["session"]["state"] == "LISTENING"
        code, body = call("/api/ptt/stop", {"audio_wav_b64": "UklGRg=="})
        st = json.loads(body)
        assert "stt_error" in st and st["session"]["state"] == "COMMITTED"
        assert call("/static/../server.py")[0] == 404
    finally:
        httpd.shutdown()
        httpd.server_close()


# ----------------------------------------------------------------------- standalone runner
def _run_all() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {name}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(_run_all())
