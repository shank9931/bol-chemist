"""Seed facility stock and the speech dictionary context."""

from __future__ import annotations

import copy

SEED_STOCK: dict[str, dict] = {
    "paracetamol_500": {
        "drug_name": "Paracetamol",
        "strength": "500mg",
        "available_qty": 120,
        "aliases": ["paracetamol", "pcm", "para", "calpol", "dolo"],
    },
    "pantoprazole_40": {
        "drug_name": "Pantoprazole",
        "strength": "40mg",
        "available_qty": 6,
        "aliases": ["pantoprazole", "pantop", "pan", "pan 40"],
    },
    "amoxicillin_500": {
        "drug_name": "Amoxicillin",
        "strength": "500mg",
        "available_qty": 8,
        "aliases": ["amoxicillin", "amox", "amoxy", "mox"],
    },
    "metformin_500": {
        "drug_name": "Metformin",
        "strength": "500mg",
        "available_qty": 60,
        "aliases": ["metformin", "met", "glycomet"],
    },
    "atorvastatin_10": {
        "drug_name": "Atorvastatin",
        "strength": "10mg",
        "available_qty": 0,
        "aliases": ["atorvastatin", "atorva", "lipitor"],
    },
    "cetirizine_10": {
        "drug_name": "Cetirizine",
        "strength": "10mg",
        "available_qty": 45,
        "aliases": ["cetirizine", "cet", "cetzine", "avil"],
    },
}

DOSING_TERMS = [
    "OD", "BD", "TDS", "QID", "HS", "SOS",
    "subah", "dopahar", "shaam", "raat",
    "khane ke pehle", "khane ke baad", "khali pet",
    "tablet", "goli", "days", "din",
    "Token", "confirm", "give available",
]

SAMPLE_UTTERANCES = [
    "Token 47. Paracetamol 500, one TDS, five days. Pantoprazole 40, one OD, ten days.",
    "Token 48. Amox 500 ek goli teen baar, paanch din, khane ke baad.",
    "Token 49. Metformin 500 one BD after food thirty days. Atorva 10 one HS thirty days.",
    "Token 50. Cet 10, ek goli raat ko, saat din.",
    "Token 51. Pan 40 subah khali pet, das din. PCM 500 do goli shaam, teen din.",
    "give six",
    "give available",
    "confirm",
]


def seed_stock() -> dict[str, dict]:
    return copy.deepcopy(SEED_STOCK)


def dictionary_context(stock: dict[str, dict] | None = None) -> list[str]:
    """Words Wispr Flow should bias towards: drug names, aliases, dosing terms."""
    stock = stock or SEED_STOCK
    words: list[str] = []
    for item in stock.values():
        words.append(item["drug_name"])
        words.extend(a for a in item["aliases"] if a not in words)
    words.extend(DOSING_TERMS)
    seen: set[str] = set()
    out = []
    for w in words:
        if w.lower() not in seen:
            seen.add(w.lower())
            out.append(w)
    return out
