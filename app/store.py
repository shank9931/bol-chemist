"""Stock / ledger / shortage store, persisted as structured JSON.

Only structured data is stored. Raw audio is never written anywhere, and
records identify patients by token only, never by name.
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .seed import seed_stock


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: str | os.PathLike | None = None, persist: bool = True):
        self.persist = persist
        self.path = Path(data_dir or os.environ.get("BOL_DATA_DIR", "data")) / "state.json"
        self._lock = threading.RLock()
        self.state = self._load()

    # ------------------------------------------------------------------ io
    def _fresh(self) -> dict:
        return {"stockData": seed_stock(), "dispensingLedger": [], "shortageFlags": []}

    def _load(self) -> dict:
        if self.persist and self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if {"stockData", "dispensingLedger", "shortageFlags"} <= set(data):
                    return data
            except (OSError, ValueError):
                pass
        state = self._fresh()
        self._state_to_disk(state)
        return state

    def _state_to_disk(self, state: dict) -> None:
        if not self.persist:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def reset(self) -> None:
        with self._lock:
            self.state = self._fresh()
            self._state_to_disk(self.state)

    # ------------------------------------------------------------------ reads
    @property
    def stock(self) -> dict[str, dict]:
        return self.state["stockData"]

    @property
    def ledger(self) -> list[dict]:
        return self.state["dispensingLedger"]

    @property
    def shortages(self) -> list[dict]:
        return self.state["shortageFlags"]

    def next_token_number(self) -> int:
        nums = []
        for rec in self.ledger:
            m = re.search(r"\d+", rec.get("token", ""))
            if m:
                nums.append(int(m.group()))
        return (max(nums) + 1) if nums else 1

    def find_ledger(self, ledger_id: str) -> dict | None:
        return next((r for r in self.ledger if r["id"] == ledger_id), None)

    # ------------------------------------------------------------------ write
    def commit(self, token: str, lines: list[dict]) -> dict:
        """Atomically deduct stock, append ledger record and shortage flags.

        Each line: stock_id, drug_name, strength, required_qty, dispensed_qty,
        timing_slots, food_relation, days, dose_units, frequency_per_day.
        """
        with self._lock:
            for ln in lines:
                avail = self.stock[ln["stock_id"]]["available_qty"]
                if ln["dispensed_qty"] < 0 or ln["dispensed_qty"] > avail:
                    raise ValueError(
                        f"Cannot dispense {ln['dispensed_qty']} {ln['drug_name']}: {avail} in stock")
                if ln["dispensed_qty"] > ln["required_qty"]:
                    raise ValueError(f"Cannot dispense more {ln['drug_name']} than prescribed")

            ts = _now_iso()
            record = {"id": uuid.uuid4().hex[:12], "token": token, "confirmed_at_iso": ts, "items": []}
            for ln in lines:
                stock_item = self.stock[ln["stock_id"]]
                available_before = stock_item["available_qty"]
                stock_item["available_qty"] = available_before - ln["dispensed_qty"]
                shortfall = ln["required_qty"] - ln["dispensed_qty"]
                record["items"].append({
                    "drug_name": ln["drug_name"],
                    "strength": ln["strength"],
                    "required_qty": ln["required_qty"],
                    "dispensed_qty": ln["dispensed_qty"],
                    "shortfall_qty": shortfall,
                    "timing_slots": ln["timing_slots"],
                    "food_relation": ln["food_relation"],
                    "days": ln["days"],
                    "dose_units": ln.get("dose_units"),
                    "frequency_per_day": ln.get("frequency_per_day"),
                })
                if ln["dispensed_qty"] < ln["required_qty"] or available_before == 0:
                    self.shortages.append({
                        "id": uuid.uuid4().hex[:12],
                        "ledger_id": record["id"],
                        "token": token,
                        "drug_name": ln["drug_name"],
                        "strength": ln["strength"],
                        "required_qty": ln["required_qty"],
                        "dispensed_qty": ln["dispensed_qty"],
                        "shortfall_qty": shortfall,
                        "available_qty_before": available_before,
                        "reason": "out_of_stock" if available_before == 0 else "partial_supply",
                        "flagged_at_iso": ts,
                    })
            self.ledger.append(record)
            self._state_to_disk(self.state)
            return record
