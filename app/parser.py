"""Phonetic / code-mixed (English + Hindi) prescription parser.

Turns a pharmacist's spoken (or typed) utterance such as

    "Token 47. Paracetamol 500, one TDS, five days. Pantoprazole 40, one OD, ten days."

into structured items with computed quantities. Pure functions only: nothing
here mutates stock or writes to disk.
"""

from __future__ import annotations

import difflib
import math
import re
from typing import Any

CLARIFY_THRESHOLD = 0.80

# --------------------------------------------------------------------------- #
# Vocabulary
# --------------------------------------------------------------------------- #

ENGLISH_UNITS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
ENGLISH_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
HINDI_NUMBERS = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4,
    "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "che": 6, "chah": 6,
    "saat": 7, "sat": 7, "aath": 8, "ath": 8, "nau": 9, "das": 10, "dus": 10,
    "pandrah": 15, "bees": 20, "tees": 30,
}
FRACTIONS = {"half": 0.5, "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5}

FREQ_SHORTHAND = {
    "od": 1, "qd": 1, "hs": 1, "bd": 2, "bid": 2, "tds": 3, "tid": 3, "qid": 4,
}
FREQ_WORDS = {"once": 1, "twice": 2, "thrice": 3}
TIMES_WORDS = {"times", "time", "baar", "bar", "bari"}
DAY_WORDS = {"day", "days", "din", "dino", "dinon", "dinn"}
WEEK_WORDS = {"week", "weeks", "hafta", "hafte", "hafton"}
MONTH_WORDS = {"month", "months", "mahina", "mahine"}
UNIT_WORDS = {
    "tab", "tabs", "tablet", "tablets", "goli", "goliyan", "goliyaan",
    "cap", "caps", "capsule", "capsules", "pill", "pills",
}
SLOT_WORDS = {
    "subah": "morning", "subha": "morning", "savere": "morning", "morning": "morning",
    "dopahar": "afternoon", "dopehar": "afternoon", "afternoon": "afternoon", "noon": "afternoon",
    "shaam": "evening", "sham": "evening", "evening": "evening",
    "raat": "night", "rat": "night", "night": "night", "bedtime": "night",
}
SLOT_ORDER = ["morning", "afternoon", "evening", "night"]
DEFAULT_SLOTS = {
    1: ["morning"],
    2: ["morning", "night"],
    3: ["morning", "afternoon", "night"],
    4: ["morning", "afternoon", "evening", "night"],
}

FOOD_PATTERNS = [
    (r"\b(khane|khaane|khana|khaana)\s+(ke|se)\s+(pehle|pahle|pehele|phele)\b", "before_food"),
    (r"\bbefore\s+(food|meals?|breakfast|lunch|dinner|eating)\b", "before_food"),
    (r"\b(khali|khaali)\s+pet\b", "before_food"),
    (r"\bempty\s+stomach\b", "before_food"),
    (r"\b(khane|khaane|khana|khaana)\s+(ke|se)\s+(baad|bad)\b", "after_food"),
    (r"\bafter\s+(food|meals?|breakfast|lunch|dinner|eating)\b", "after_food"),
    (r"\bwith\s+(food|meals?|milk)\b", "with_food"),
    (r"\b(khane|khaane|khana)\s+ke\s+saath\b", "with_food"),
]

FILLER_WORDS = {
    "token", "number", "no", "mg", "milligram", "milligrams", "ko", "ke", "ki",
    "se", "and", "aur", "for", "a", "the", "of", "per", "daily", "roz", "rozana",
    "mein", "me", "tak", "then", "phir", "baad", "bad", "pehle", "pahle", "khane",
    "khaane", "khana", "food", "meal", "meals", "after", "before", "with", "empty",
    "stomach", "khali", "pet", "saath", "give", "confirm", "available", "times",
} | DAY_WORDS | WEEK_WORDS | MONTH_WORDS | UNIT_WORDS | TIMES_WORDS


# --------------------------------------------------------------------------- #
# Normalisation helpers
# --------------------------------------------------------------------------- #

def normalize(text: str) -> str:
    t = text.lower()
    t = t.replace("-", " ")
    t = re.sub(r"(\d)\s*(mg|ml)\b", r"\1 \2", t)          # 500mg -> 500 mg
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)               # 5days -> 5 days
    t = re.sub(r"([a-z])(\d)", r"\1 \2", t)               # pan40 -> pan 40
    t = re.sub(r"[^a-z0-9.\s]", " ", t)                   # drop punctuation
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)             # keep decimals only
    return re.sub(r"\s+", " ", t).strip()


def tokenize(text: str) -> list[str]:
    return normalize(text).split()


def parse_number_at(tokens: list[str], i: int) -> tuple[float | None, int]:
    """Parse a number starting at tokens[i]. Returns (value, tokens_consumed)."""
    if i >= len(tokens):
        return None, 0
    tok = tokens[i]
    if re.fullmatch(r"\d+(\.\d+)?", tok):
        v = float(tok)
        return (int(v) if v.is_integer() else v), 1
    if tok in FRACTIONS:
        return FRACTIONS[tok], 1
    if tok in HINDI_NUMBERS:
        return HINDI_NUMBERS[tok], 1
    if tok in ENGLISH_UNITS:
        return ENGLISH_UNITS[tok], 1
    if tok in ENGLISH_TENS:
        v = ENGLISH_TENS[tok]
        if i + 1 < len(tokens) and tokens[i + 1] in ENGLISH_UNITS and 0 < ENGLISH_UNITS[tokens[i + 1]] < 10:
            return v + ENGLISH_UNITS[tokens[i + 1]], 2
        return v, 1
    return None, 0


def word_to_int(text: str) -> int | None:
    toks = tokenize(text)
    v, n = parse_number_at(toks, 0)
    if v is None or n != len(toks) or not float(v).is_integer():
        return None
    return int(v)


# --------------------------------------------------------------------------- #
# Drug matching
# --------------------------------------------------------------------------- #

def _alias_index(stock: dict[str, dict]) -> list[tuple[list[str], str]]:
    """(alias tokens, stock_id) sorted longest alias first."""
    idx = []
    for sid, item in stock.items():
        names = {item["drug_name"].lower(), *[a.lower() for a in item["aliases"]]}
        for a in names:
            idx.append((normalize(a).split(), sid))
    idx.sort(key=lambda x: -len(x[0]))
    return idx


def _is_vocab(tok: str) -> bool:
    return (
        tok in FILLER_WORDS or tok in FREQ_SHORTHAND or tok in FREQ_WORDS
        or tok in SLOT_WORDS or tok in HINDI_NUMBERS or tok in ENGLISH_UNITS
        or tok in ENGLISH_TENS or tok in FRACTIONS or tok.replace(".", "").isdigit()
    )


def find_drug_mentions(tokens: list[str], stock: dict[str, dict]) -> list[dict]:
    """Locate drug mentions. Exact alias first, then fuzzy (phonetic slips)."""
    index = _alias_index(stock)
    all_aliases = {" ".join(a): sid for a, sid in index}
    mentions = []
    i = 0
    while i < len(tokens):
        hit = None
        for alias_toks, sid in index:
            n = len(alias_toks)
            if tokens[i:i + n] == alias_toks:
                hit = {"start": i, "end": i + n, "stock_id": sid, "fuzzy": False,
                       "alias_tokens": alias_toks}
                break
        if hit is None and len(tokens[i]) >= 5 and not _is_vocab(tokens[i]):
            close = difflib.get_close_matches(tokens[i], list(all_aliases), n=1, cutoff=0.8)
            if close:
                hit = {"start": i, "end": i + 1, "stock_id": all_aliases[close[0]],
                       "fuzzy": True, "alias_tokens": [tokens[i]], "heard": tokens[i]}
        if hit:
            mentions.append(hit)
            i = hit["end"]
        else:
            i += 1
    return mentions


# --------------------------------------------------------------------------- #
# Item parsing
# --------------------------------------------------------------------------- #

def _strength_number(strength: str) -> float | None:
    m = re.search(r"\d+(\.\d+)?", strength)
    return float(m.group()) if m else None


def parse_item_segment(seg_tokens: list[str], mention: dict, stock_item: dict) -> dict:
    issues: list[str] = []
    confidence = 1.0
    if mention["fuzzy"]:
        confidence -= 0.15
        issues.append(f"Heard '{mention['heard']}', matched to {stock_item['drug_name']}")

    stock_strength_num = _strength_number(stock_item["strength"])
    strength = stock_item["strength"]
    alias_nums = [t for t in mention["alias_tokens"] if t.isdigit()]

    i = 0
    if alias_nums:
        said = float(alias_nums[0])
        if stock_strength_num is not None and said != stock_strength_num:
            confidence -= 0.3
            issues.append(f"Strength {alias_nums[0]} differs from stock {stock_item['strength']}")
    elif (len(seg_tokens) >= 2 and re.fullmatch(r"\d", seg_tokens[0]) and seg_tokens[1] == "d"
          and stock_strength_num == float(seg_tokens[0]) * 10):
        # Common ASR slip: "forty" transcribed as "4D". Only accepted when it matches stock.
        i = 2
        confidence -= 0.05
        issues.append(f"Heard '{seg_tokens[0]}D', read as {stock_item['strength']}")
    elif i < len(seg_tokens) and re.fullmatch(r"\d+(\.\d+)?", seg_tokens[i]):
        nxt = seg_tokens[i + 1] if i + 1 < len(seg_tokens) else ""
        if nxt not in UNIT_WORDS and nxt not in DAY_WORDS and nxt not in FREQ_SHORTHAND \
                and nxt not in TIMES_WORDS and nxt not in WEEK_WORDS:
            said = float(seg_tokens[i])
            i += 1
            if i < len(seg_tokens) and seg_tokens[i] in ("mg", "milligram", "milligrams"):
                i += 1
            if stock_strength_num is not None and said != stock_strength_num:
                confidence -= 0.3
                said_txt = str(int(said)) if said.is_integer() else str(said)
                issues.append(f"Strength {said_txt}mg said, stock is {stock_item['strength']}")
        else:
            confidence -= 0.02
    else:
        confidence -= 0.02  # strength not spoken, assumed stocked strength

    dose = None
    freq = None
    days = None
    slots: list[str] = []
    stray: list[str] = []

    while i < len(seg_tokens):
        tok = seg_tokens[i]
        val, used = parse_number_at(seg_tokens, i)
        if val is not None:
            j = i + used
            nxt = seg_tokens[j] if j < len(seg_tokens) else ""
            if nxt in DAY_WORDS:
                days = int(val); i = j + 1; continue
            if nxt in WEEK_WORDS:
                days = int(val * 7); i = j + 1; continue
            if nxt in MONTH_WORDS:
                days = int(val * 30); i = j + 1; continue
            if nxt in TIMES_WORDS:
                freq = int(val); i = j + 1; continue
            if nxt in UNIT_WORDS:
                dose = val; i = j + 1; continue
            if nxt in FREQ_SHORTHAND or nxt in SLOT_WORDS:
                if dose is None:
                    dose = val
                i = j; continue
            if nxt in ("a", "per") and j + 1 < len(seg_tokens) and seg_tokens[j + 1] in DAY_WORDS:
                freq = int(val); i = j + 2; continue
            stray.append(" ".join(seg_tokens[i:j]))
            i = j
            continue
        if tok in FREQ_SHORTHAND:
            freq = FREQ_SHORTHAND[tok]
            if tok == "hs" and "night" not in slots:
                slots.append("night")
        elif tok in FREQ_WORDS:
            freq = FREQ_WORDS[tok]
        elif tok in SLOT_WORDS:
            s = SLOT_WORDS[tok]
            if s not in slots:
                slots.append(s)
        elif tok == "sos":
            issues.append("SOS / as-needed dosing: confirm quantity manually")
            confidence -= 0.3
        i += 1

    seg_text = " ".join(seg_tokens)
    food = "unspecified"
    for pattern, rel in FOOD_PATTERNS:
        if re.search(pattern, seg_text):
            food = rel
            break

    if dose is None:
        dose = 1
        confidence -= 0.05
        issues.append("Dose not spoken, assumed 1 tablet")
    if freq is None and slots:
        freq = len(slots)
    if freq is not None and slots and len(slots) != freq:
        # Quantity follows the frequency but the slip follows the timing slots, so a
        # mismatch would hand over the wrong count. Always block until resolved.
        confidence = min(confidence - 0.15, CLARIFY_THRESHOLD - 0.05)
        issues.append(f"Conflict: {freq}/day said, but timing is only "
                      f"{', '.join(slots)}. Confirm how many times a day")
    if freq is None:
        confidence -= 0.4
        issues.append("Frequency missing (say OD / BD / TDS or subah / shaam)")
    if days is None:
        confidence -= 0.4
        issues.append("Duration missing (say 'five days' / 'paanch din')")
    if stray:
        confidence -= 0.1
        issues.append(f"Unplaced number(s): {', '.join(stray)}")
    if not slots and freq in DEFAULT_SLOTS:
        slots = list(DEFAULT_SLOTS[freq])
    slots = sorted(slots, key=SLOT_ORDER.index)

    return {
        "stock_id": mention["stock_id"],
        "drug_name": stock_item["drug_name"],
        "strength": strength,
        "dose_units": dose,
        "frequency_per_day": freq,
        "days": days,
        "timing_slots": slots,
        "food_relation": food,
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "issues": issues,
    }


def compute_quantities(item: dict, available_qty: int) -> dict:
    """required_qty = dose_units * frequency_per_day * days; shortfall vs stock."""
    d, f, n = item.get("dose_units"), item.get("frequency_per_day"), item.get("days")
    if d is None or f is None or n is None:
        item["required_qty"] = None
        item["shortfall_qty"] = None
    else:
        item["required_qty"] = int(math.ceil(d * f * n))
        item["shortfall_qty"] = max(0, item["required_qty"] - available_qty)
    item["available_qty"] = available_qty
    return item


def _extract_token(tokens: list[str]) -> tuple[str | None, list[str]]:
    for i, tok in enumerate(tokens):
        if tok == "token":
            j = i + 1
            if j < len(tokens) and tokens[j] in ("no", "number", "num"):
                j += 1
            val, used = parse_number_at(tokens, j)
            if val is not None and float(val).is_integer():
                rest = tokens[:i] + tokens[j + used:]
                return f"Token {int(val)}", rest
    return None, tokens


def parse_utterance(text: str, stock: dict[str, dict], next_token: int) -> dict[str, Any]:
    tokens = tokenize(text)
    token, tokens = _extract_token(tokens)
    token_assumed = token is None
    if token_assumed:
        token = f"Token {next_token}"

    mentions = find_drug_mentions(tokens, stock)
    items = []
    seen: dict[str, int] = {}
    for k, m in enumerate(mentions):
        end = mentions[k + 1]["start"] if k + 1 < len(mentions) else len(tokens)
        seg = tokens[m["end"]:end]
        item = parse_item_segment(seg, m, stock[m["stock_id"]])
        raw_toks = tokens[m["start"]:end]
        item["raw_text"] = " ".join(raw_toks)
        if m["stock_id"] in seen:
            item["confidence"] = round(max(0.0, item["confidence"] - 0.3), 2)
            item["issues"].append("Drug mentioned twice in one prescription")
        seen[m["stock_id"]] = k
        compute_quantities(item, stock[m["stock_id"]]["available_qty"])
        items.append(item)

    notes = []
    if token_assumed:
        notes.append(f"Token not spoken: assumed {token}, please check")
    if not items:
        notes.append("No stocked medicine recognised. Re-speak or type the prescription.")

    needs_clarification = (not items) or any(
        it["confidence"] < CLARIFY_THRESHOLD or it["required_qty"] is None for it in items
    )
    ordered = []
    for it in items:
        ordered.append({
            "raw_text": it["raw_text"], "drug_name": it["drug_name"], "strength": it["strength"],
            "frequency_per_day": it["frequency_per_day"], "dose_units": it["dose_units"],
            "days": it["days"], "required_qty": it["required_qty"],
            "available_qty": it["available_qty"], "shortfall_qty": it["shortfall_qty"],
            "confidence": it["confidence"], "timing_slots": it["timing_slots"],
            "food_relation": it["food_relation"], "stock_id": it["stock_id"],
            "issues": it["issues"],
        })
    return {
        "token": token,
        "token_assumed": token_assumed,
        "transcript": text,
        "items": ordered,
        "needs_clarification": needs_clarification,
        "notes": notes,
    }


# --------------------------------------------------------------------------- #
# Readout + confirmation commands
# --------------------------------------------------------------------------- #

def _say_num(n: int) -> str:
    words = {v: k for k, v in ENGLISH_UNITS.items()}
    words.update({v: k for k, v in ENGLISH_TENS.items()})
    if n in words:
        return words[n]
    if n < 100 and n // 10 * 10 in ENGLISH_TENS.values():
        return f"{words[n // 10 * 10]} {words[n % 10]}"
    return str(n)


def build_readout(parsed: dict) -> str:
    parts = [f"{parsed['token']}."]
    for it in parsed["items"]:
        name = it["drug_name"]
        if it["required_qty"] is None:
            parts.append(f"{name}, needs clarification.")
        elif it["available_qty"] == 0:
            parts.append(f"{name}, out of stock, {_say_num(it['required_qty'])} short.")
        elif it["shortfall_qty"]:
            parts.append(f"{name}, {_say_num(it['available_qty'])} in stock, "
                         f"{_say_num(it['shortfall_qty'])} short.")
        else:
            parts.append(f"{name} available.")
    if parsed["needs_clarification"]:
        parts.append("Please clarify before confirming.")
    else:
        parts.append("Say confirm, give available, or give a number.")
    return " ".join(parts)


def parse_command(text: str, stock: dict[str, dict] | None = None) -> dict | None:
    """Recognise review-stage voice commands. Returns None for a new prescription."""
    t = normalize(text)
    t = re.sub(r"^(ok|okay|haan|han|yes|theek hai|thik hai)\s+", "", t)
    if t in ("confirm", "confirmed", "confirm it", "dispense", "done", "haan confirm", "yes"):
        return {"command": "confirm"}
    if re.fullmatch(r"(give|de do|do) (all )?available( stock)?|jitna hai (utna )?(de )?do", t):
        return {"command": "give_available"}
    if t in ("re speak", "respeak", "speak again", "repeat", "dobara", "phir se"):
        return {"command": "respeak"}
    if t in ("clear", "cancel", "reset", "hatao"):
        return {"command": "clear"}
    m = re.fullmatch(r"give (.+)", t)
    if m:
        rest = m.group(1).split()
        val, used = parse_number_at(rest, 0)
        if val is not None and float(val).is_integer():
            tail = [w for w in rest[used:] if w not in ("of", "tablets", "tablet", "tabs", "goli")]
            drug_id = None
            if tail and stock:
                found = find_drug_mentions(tail, stock)
                if found:
                    drug_id = found[0]["stock_id"]
            if tail and drug_id is None:
                return None
            return {"command": "give_qty", "qty": int(val), "stock_id": drug_id}
    return None
