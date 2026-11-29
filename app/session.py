"""Counter session state machine.

    IDLE -> LISTENING -> PARSING -> REVIEW_READOUT -> COMMITTED

Typed text and sample utterances skip LISTENING and go straight to PARSING.
Nothing in the store changes until an explicit confirmation in REVIEW_READOUT.
"""

from __future__ import annotations

import threading

from . import parser
from .store import Store

IDLE = "IDLE"
LISTENING = "LISTENING"
PARSING = "PARSING"
REVIEW_READOUT = "REVIEW_READOUT"
COMMITTED = "COMMITTED"


class SessionError(Exception):
    pass


class Session:
    def __init__(self, store: Store):
        self.store = store
        self._lock = threading.RLock()
        self.state = IDLE
        self.parsed: dict | None = None
        self.readout: str = ""
        self.message: str = "Ready. Hold Push-to-Talk or tap a sample."
        self.last_transcript: str = ""
        self.last_record_id: str | None = None
        self._before_listen = IDLE

    # ------------------------------------------------------------------ view
    def snapshot(self) -> dict:
        with self._lock:
            return {
                "state": self.state,
                "parsed": self.parsed,
                "readout": self.readout,
                "message": self.message,
                "last_transcript": self.last_transcript,
                "last_record_id": self.last_record_id,
                "can_commit": self._can_commit(),
            }

    def _can_commit(self) -> bool:
        return (self.state == REVIEW_READOUT and self.parsed is not None
                and not self.parsed["needs_clarification"])

    # ------------------------------------------------------------------ PTT
    def ptt_start(self) -> None:
        with self._lock:
            if self.state in (LISTENING, PARSING):
                raise SessionError(f"Already {self.state.lower()}")
            self._before_listen = self.state
            self.state = LISTENING
            self.message = "Listening... release to stop."

    def ptt_cancel(self, message: str = "Listening stopped.") -> None:
        with self._lock:
            if self.state == LISTENING:
                self.state = self._before_listen
            self.message = message

    # ------------------------------------------------------------------ input
    def handle_utterance(self, text: str) -> dict:
        with self._lock:
            text = (text or "").strip()
            from_listen = self.state == LISTENING
            context_state = self._before_listen if from_listen else self.state
            if not text:
                self.state = context_state
                self.message = "Did not catch that. Re-speak or type it."
                return self.snapshot()
            self.last_transcript = text

            cmd = parser.parse_command(text, self.store.stock)
            if cmd:
                self.state = context_state
                return self._apply_command(cmd)

            self.state = PARSING
            parsed = parser.parse_utterance(text, self.store.stock, self.store.next_token_number())
            self.parsed = parsed
            self.readout = parser.build_readout(parsed)
            self.state = REVIEW_READOUT
            self.last_record_id = None
            self.message = ("Needs clarification: fix highlighted items, then confirm."
                            if parsed["needs_clarification"] else "Review the readout, then confirm.")
            return self.snapshot()

    def _apply_command(self, cmd: dict) -> dict:
        c = cmd["command"]
        if c == "respeak":
            self.respeak()
        elif c == "clear":
            self.clear()
        elif c == "confirm":
            self.confirm("available")
        elif c == "give_available":
            self.confirm("available")
        elif c == "give_qty":
            self.confirm("qty", qty=cmd["qty"], stock_id=cmd.get("stock_id"))
        return self.snapshot()

    # ------------------------------------------------------------------ edit
    def resolve(self, index: int, fields: dict) -> dict:
        """Pharmacist corrects an item. Corrected items count as verified."""
        with self._lock:
            if self.state != REVIEW_READOUT or not self.parsed:
                raise SessionError("Nothing under review")
            items = self.parsed["items"]
            if not 0 <= index < len(items):
                raise SessionError("No such item")
            it = items[index]
            for key in ("dose_units", "frequency_per_day", "days"):
                if key in fields and fields[key] not in (None, ""):
                    v = float(fields[key])
                    if v <= 0:
                        raise SessionError(f"{key} must be positive")
                    it[key] = int(v) if v.is_integer() and key != "dose_units" else (
                        int(v) if v.is_integer() else v)
            if "food_relation" in fields and fields["food_relation"] in (
                    "before_food", "after_food", "with_food", "unspecified"):
                it["food_relation"] = fields["food_relation"]
            if "timing_slots" in fields and isinstance(fields["timing_slots"], list):
                slots = [s for s in parser.SLOT_ORDER if s in fields["timing_slots"]]
                if slots:
                    it["timing_slots"] = slots
            if "token" in fields and fields["token"]:
                n = parser.word_to_int(str(fields["token"]))
                if n is None:
                    raise SessionError("Token must be a number")
                self.parsed["token"] = f"Token {n}"
                self.parsed["token_assumed"] = False
            if it["frequency_per_day"] and len(it["timing_slots"]) != it["frequency_per_day"]:
                it["timing_slots"] = list(parser.DEFAULT_SLOTS.get(it["frequency_per_day"], it["timing_slots"]))
            parser.compute_quantities(it, self.store.stock[it["stock_id"]]["available_qty"])
            if it["required_qty"] is not None:
                it["confidence"] = 1.0
                it["issues"] = ["Verified by pharmacist"]
            self.parsed["needs_clarification"] = any(
                x["confidence"] < parser.CLARIFY_THRESHOLD or x["required_qty"] is None
                for x in items) or not items
            self.readout = parser.build_readout(self.parsed)
            self.message = "Updated. " + ("Still needs clarification." if self.parsed["needs_clarification"]
                                          else "Ready to confirm.")
            return self.snapshot()

    def remove_item(self, index: int) -> dict:
        with self._lock:
            if self.state != REVIEW_READOUT or not self.parsed:
                raise SessionError("Nothing under review")
            items = self.parsed["items"]
            if not 0 <= index < len(items):
                raise SessionError("No such item")
            items.pop(index)
            self.parsed["needs_clarification"] = (not items) or any(
                x["confidence"] < parser.CLARIFY_THRESHOLD or x["required_qty"] is None for x in items)
            self.readout = parser.build_readout(self.parsed)
            return self.snapshot()

    def respeak(self) -> None:
        with self._lock:
            self.parsed = None
            self.readout = ""
            self.state = IDLE
            self.message = "Discarded. Hold Push-to-Talk and speak the prescription again."

    def clear(self) -> None:
        with self._lock:
            self.parsed = None
            self.readout = ""
            self.last_transcript = ""
            self.last_record_id = None
            self.state = IDLE
            self.message = "Cleared. Ready for the next token."

    # ------------------------------------------------------------------ commit
    def confirm(self, mode: str = "available", qty: int | None = None,
                stock_id: str | None = None) -> dict:
        with self._lock:
            if self.state != REVIEW_READOUT or not self.parsed:
                self.message = "Nothing to confirm yet."
                raise SessionError(self.message)
            if self.parsed["needs_clarification"]:
                self.message = "Blocked: resolve the flagged items before confirming."
                raise SessionError(self.message)

            items = self.parsed["items"]
            dispense = {i: min(it["required_qty"], it["available_qty"]) for i, it in enumerate(items)}

            if mode == "qty":
                if qty is None:
                    raise SessionError("Quantity missing")
                if stock_id:
                    targets = [i for i, it in enumerate(items) if it["stock_id"] == stock_id]
                else:
                    targets = [i for i, it in enumerate(items) if it["shortfall_qty"]]
                    if not targets and len(items) == 1:
                        targets = [0]
                if len(targets) != 1:
                    self.message = ("Which medicine? Say e.g. 'give six pantoprazole'."
                                    if len(targets) > 1 else "That medicine is not in this prescription.")
                    raise SessionError(self.message)
                it = items[targets[0]]
                if qty > it["available_qty"]:
                    self.message = f"Only {it['available_qty']} {it['drug_name']} in stock."
                    raise SessionError(self.message)
                if qty > it["required_qty"]:
                    self.message = f"Prescribed quantity for {it['drug_name']} is {it['required_qty']}."
                    raise SessionError(self.message)
                dispense[targets[0]] = qty
            elif mode != "available":
                raise SessionError(f"Unknown confirm mode {mode}")

            lines = []
            for i, it in enumerate(items):
                lines.append({**it, "dispensed_qty": dispense[i]})
            try:
                record = self.store.commit(self.parsed["token"], lines)
            except ValueError as e:
                self.message = str(e)
                raise SessionError(self.message) from e
            self.last_record_id = record["id"]
            self.state = COMMITTED
            short = [x for x in record["items"] if x["shortfall_qty"]]
            self.message = (f"Committed {record['token']}."
                            + (f" Shortage flagged for {', '.join(x['drug_name'] for x in short)}." if short else "")
                            + " Slip and counter view unlocked.")
            return self.snapshot()
