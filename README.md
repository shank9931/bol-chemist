# Bol Chemist

A voice-first outpatient dispensing assistant for busy Tier 2/3 government hospital dispensaries.

The pharmacist holds **Push-to-Talk** and speaks the prescription in code-mixed English and Hindi:

> *"Token 47. Paracetamol 500, one TDS, five days. Pantoprazole 40, one OD, ten days."*

Bol Chemist then:

1. Parses the prescription and computes quantities: `required = dose × frequency/day × days`.
2. Checks the facility stock and reads the result back: *"Paracetamol available. Pantoprazole, six in stock, four short."*
3. Waits for an explicit **confirm** (*"give six"*, *"give available"*, *"confirm"* or the button). Only then does it deduct stock, write the ledger and flag shortages.
4. Unlocks a printable dosing slip in five languages (English, Hindi, Odia, Telugu, Marathi) and a large-print **Counter view** for the patient.

Built for the Wispr Flow hackathon. The core needs **only the Python standard library**. Wispr Flow, `SpeechRecognition` and `pyttsx3` are optional add-ons, and the demo works fully offline with typed text and one-click samples.

---

## Quick start

### Option A: plain Python (no installs needed)

```bash
python -m app                      # Counter UI on http://localhost:8000
python tests/test_bol_chemist.py   # 28 tests, exits 0
```

Requires Python 3.10 or later. For voice input, install the optional extras with `pip install -r requirements.txt`, or set `WISPRFLOW_API_KEY` (see below).

### Option B: Docker Compose

```bash
cp .env.example .env          # optionally add WISPRFLOW_API_KEY
docker compose up --build     # Counter UI on http://localhost:8000
docker compose run --rm bol-chemist python -m pytest
docker compose run --rm bol-chemist python tests/test_bol_chemist.py
```

`./data` is mounted into the container and holds `state.json`. On Linux hosts, make the folder writable by UID 1000 (`sudo chown 1000 data`) if the container can't save.

### Option C: no Docker on your machine (e.g. no admin rights)

- **GitHub Actions** ([.github/workflows/ci.yml](.github/workflows/ci.yml)): every push runs the tests on plain Python 3.10 and 3.12. It also runs `docker compose build`, both test runners inside the container, `docker compose up`, and an HTTP smoke test of the golden path.
- **GitHub Codespaces** ([.devcontainer/devcontainer.json](.devcontainer/devcontainer.json)): on the repo page, choose **Code → Codespaces → Create codespace**. Docker is preinstalled there, so run `docker compose up --build` and port 8000 opens the Counter UI in your browser.

---

## Demo script (about 2 minutes)

1. Open http://localhost:8000. The state is **IDLE** and nothing is recording.
2. Tap the first sample, or hold PTT and speak it. The review card shows Paracetamol 15/120 OK and Pantoprazole 10 needed, 6 in stock, 4 short.
3. Check the transcript and quantities on screen. **🔊 Read back** is optional: at a busy counter the pharmacist reads the screen and keeps listening to the patient.
4. Type or say **`give six`**. The state becomes **COMMITTED**: stock drops, a ledger entry appears and Pantoprazole appears under shortage flags.
5. The **Patient slip** shows a Morning/Afternoon/Night grid. Switch the language to हिन्दी / ଓଡ଼ିଆ / తెలుగు / मराठी, then **Print**.
6. **Counter view** shows the same instructions as a high-contrast, large-type display to turn toward the patient.
7. **Counter cards** cover hard-of-hearing patients, unclear speech and dosing questions. Each opens full screen in the chosen language.
8. To show the guardrail, type `Token 8 paracetamol 500 one tablet`. Frequency and days are missing, so confidence falls below 80%, the row turns red and **Confirm** is blocked. Fill in /day = 3 and days = 5, click **Save**, then confirm.

Use **Reset demo data** in the header to reseed the stock.

---

## How it works

```
IDLE ──PTT down──▶ LISTENING ──PTT up──▶ PARSING ──▶ REVIEW_READOUT ──confirm──▶ COMMITTED
  ▲      (typed text / sample goes straight to PARSING)    │  re-speak / clear        │
  └────────────────────────────────────────────────────────┴──────────────────────────┘
```

| Path | Role |
|---|---|
| `app/parser.py` | Phonetic and code-mixed parser: aliases, English and Hindi numbers, OD/BD/TDS/QID/HS, `subah/dopahar/shaam/raat`, `khane ke pehle/baad`, `khali pet`, fuzzy drug matching, confidence scoring, readout and voice commands |
| `app/session.py` | State machine, confirmation rules (`give N`, `give available`) and the clarification block |
| `app/store.py` | `stockData`, `dispensingLedger` and `shortageFlags` stored in `data/state.json`, written atomically |
| `app/voice.py` | Speech adapters: Wispr Flow, then `speech_recognition` (en-IN), then text. Also optional `pyttsx3` read-back |
| `app/slips.py` | `slipTemplates` (5 languages) and `counterPrompts`, rendered as printable HTML |
| `app/server.py` | Standard-library HTTP server with a JSON API and the slip, counter and card views |
| `app/static/` | Counter UI in plain HTML/CSS/JS with no build step |
| `tests/test_bol_chemist.py` | Non-interactive tests that run under pytest or standalone |

### Speech pipeline

- The **browser** captures the mic only while PTT is held (mouse, touch or the <kbd>Space</kbd> key). It downsamples to **16 kHz mono WAV** in memory and posts it once. The container doesn't need mic hardware.
- **Wispr Flow** is used when `WISPRFLOW_API_KEY` is set. The app sends `POST https://platform-api.wisprflow.ai/api/v1/dash/api` with `Authorization: Bearer <key>` and a body of `{audio, language: ["en"], context: {app, dictionary_context}}`. `dictionary_context` holds every seeded drug name, alias and dosing term. `GET /warmup_dash` is called when PTT starts and re-warmed after 60 seconds. The transcript is read from `text`.
- **Fallbacks:** if the key is missing, the API returns an error or the network is down, the app tries `speech_recognition` (en-IN). If that is also unavailable, the UI says so and the pharmacist continues with typed text or samples.
- **Read-back** uses the browser's `speechSynthesis` (en-IN), or `pyttsx3` when `BOL_TTS=pyttsx3`.

### Quantity rules

- `required_qty = ceil(dose_units × frequency_per_day × days)`, and `shortfall_qty = max(0, required − available)`.
- `confirm` and `give available` dispense `min(required, available)` for every item.
- `give six` applies to the single short item, and `give six pantoprazole` applies to the named item. The app rejects a request for more than the stock or more than the prescribed quantity.
- A shortage flag is written when `dispensed_qty < required_qty` or `available_qty == 0`.

### Guardrails

- **No raw audio stored.** Audio exists only in browser memory and the request body, and is discarded after transcription. `data/` contains only `state.json`.
- **Tokens only.** No field exists for patient names.
- **No auto-record.** The app starts in IDLE and records only while PTT is held. Releasing, losing focus or losing the pointer stops recording.
- **No changes before confirmation.** Parsing is pure, and the store changes only in `Store.commit()`.
- **Clarification gate.** Any item with `confidence < 0.80`, a missing frequency or duration, a strength that doesn't match stock or an unrecognised drug sets `needs_clarification: true`. Commit stays blocked until the pharmacist fixes the item, removes it or re-speaks.
- **No improvised advice.** Slips and cards use only fixed template strings. If no food relation was dictated, the slip says *"As directed by pharmacist"*.
- A token that isn't spoken defaults to the next number and is flagged *"assumed, please check"*.

> ⚠️ **Translations:** the Hindi, Odia, Telugu and Marathi strings in `app/slips.py` are prototype translations. They are marked `translation pending pharmacist review` on every slip. A pharmacist or native speaker must approve them before patients see them.

---

## API (for integration)

| Method | Path | Body |
|---|---|---|
| GET | `/api/state` | |
| POST | `/api/ptt/start`, `/api/ptt/cancel` | `{}` |
| POST | `/api/ptt/stop` | `{"audio_wav_b64": "..."}` |
| POST | `/api/utterance` | `{"text": "..."}` for a prescription or a command |
| POST | `/api/confirm` | `{"mode": "available"}` or `{"mode": "qty", "qty": 6, "stock_id": "pantoprazole_40"}` |
| POST | `/api/resolve` | `{"index": 0, "fields": {"frequency_per_day": 3, "days": 5}}` |
| POST | `/api/remove_item`, `/api/respeak`, `/api/clear`, `/api/reset_demo` | |
| GET | `/slip/<ledger_id>?lang=hi`, `/intermediary/<ledger_id>?lang=te`, `/prompt/<id>?lang=or` | |

## Seed stock

| Medicine | Stock | Aliases |
|---|---|---|
| Paracetamol 500mg | 120 | paracetamol, pcm, para, calpol, dolo |
| Pantoprazole 40mg | 6 | pantoprazole, pantop, pan, pan 40 |
| Amoxicillin 500mg | 8 | amoxicillin, amox, amoxy, mox |
| Metformin 500mg | 60 | metformin, met, glycomet |
| Atorvastatin 10mg | 0 | atorvastatin, atorva, lipitor |
| Cetirizine 10mg | 45 | cetirizine, cet, cetzine, avil |
