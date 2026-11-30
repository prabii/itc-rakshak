"""Agent 2 - Reconciliation. Pass 1: exact match on GSTIN + normalised invoice no, values compared with
tolerance. Pass 2: fuzzy match of leftovers within the same GSTIN. Only genuinely ambiguous pairs go to Gemini."""
from __future__ import annotations

import datetime as dt
import difflib
import json

from .. import gemini

TOLERANCE = 10.0  # rupees of ITC difference treated as rounding


def _days_apart(a: str, b: str) -> int:
    try:
        return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)
    except ValueError:
        return 999


def _score(b: dict, g: dict) -> float:
    inv = difflib.SequenceMatcher(None, b["invoice_key"], g["invoice_key"]).ratio()
    big = max(b["taxable_value"], g["taxable_value"], 1)
    val = 1 - min(abs(b["taxable_value"] - g["taxable_value"]) / big, 1)
    date = 1 - min(_days_apart(b["invoice_date"], g["invoice_date"]) / 30, 1)
    return round(0.5 * inv + 0.35 * val + 0.15 * date, 3)


def _row(status, b, g, method, confidence=1.0, note=""):
    itc_b = b["itc"] if b else 0.0
    itc_g = g["itc"] if g else 0.0
    return {"status": status, "books": b, "g2b": g, "method": method, "confidence": confidence, "note": note,
            "itc_books": itc_b, "itc_2b": itc_g, "itc_diff": round(itc_b - itc_g, 2)}


PICK_SCHEMA = {
    "type": "object",
    "properties": {"decisions": {"type": "array", "items": {
        "type": "object",
        "properties": {"books_id": {"type": "string"}, "g2b_id": {"type": "string"}, "reason": {"type": "string"}},
        "required": ["books_id", "g2b_id", "reason"]}}},
    "required": ["decisions"],
}


def run(intake: dict, emit) -> dict:
    books, g2b = intake["books"], intake["gstr2b"]
    by_key = {(g["gstin"], g["invoice_key"]): g for g in g2b}
    used, results, left = set(), [], []

    for b in books:
        g = by_key.get((b["gstin"], b["invoice_key"]))
        if g and g["id"] not in used:
            used.add(g["id"])
            same = abs(b["itc"] - g["itc"]) <= TOLERANCE and abs(b["taxable_value"] - g["taxable_value"]) <= TOLERANCE * 10
            results.append(_row("MATCHED" if same else "VALUE_MISMATCH", b, g, "exact"))
        else:
            left.append(b)
    exact = sum(1 for r in results if r["status"] == "MATCHED")
    emit(f"Pass 1 (exact GSTIN + invoice no): {exact} matched, "
         f"{len(results) - exact} value mismatches, {len(left)} left over")

    ambiguous, still = [], []
    for b in left:
        cands = sorted(((_score(b, g), g) for g in g2b if g["id"] not in used and g["gstin"] == b["gstin"]),
                       key=lambda x: -x[0])
        if cands and cands[0][0] >= 0.75 and (len(cands) == 1 or cands[0][0] - cands[1][0] >= 0.1):
            s, g = cands[0]
            used.add(g["id"])
            results.append(_row("INVOICE_NO_MISMATCH", b, g, "fuzzy", s,
                                f"Books '{b['invoice_no']}' vs GSTR-2B '{g['invoice_no']}'"))
        elif cands and cands[0][0] >= 0.6:
            ambiguous.append((b, [g for s, g in cands[:3] if s >= 0.6]))
        else:
            still.append(b)

    if ambiguous:
        emit(f"{len(ambiguous)} ambiguous fuzzy candidates, asking Gemini to decide")
        try:
            payload = [{"books": {k: b[k] for k in ("id", "invoice_no", "invoice_date", "taxable_value", "itc")},
                        "candidates": [{k: g[k] for k in ("id", "invoice_no", "invoice_date", "taxable_value", "itc")}
                                       for g in cands]} for b, cands in ambiguous]
            data, _ = gemini.generate_json(
                "You reconcile Indian GST invoices. For each books invoice pick the GSTR-2B candidate that is the same "
                "invoice, or g2b_id='NONE' if none is. Prefer invoice-number similarity, then value, then date.",
                json.dumps(payload), PICK_SCHEMA, hard=True)
            picks = {d["books_id"]: d for d in data["decisions"]}
        except gemini.GeminiUnavailable as e:
            emit(f"Gemini unavailable ({e}); leaving ambiguous items unmatched for CA review", level="warn")
            picks = {}
        for b, cands in ambiguous:
            d = picks.get(b["id"])
            g = next((c for c in cands if d and c["id"] == d["g2b_id"] and c["id"] not in used), None)
            if g:
                used.add(g["id"])
                results.append(_row("INVOICE_NO_MISMATCH", b, g, "gemini", 0.7, d["reason"]))
            else:
                still.append(b)

    # Same invoice + value filed under a different GSTIN?
    for b in still:
        g = next((g for g in g2b if g["id"] not in used and g["invoice_key"] == b["invoice_key"]
                  and abs(g["itc"] - b["itc"]) <= TOLERANCE), None)
        if g:
            used.add(g["id"])
            results.append(_row("GSTIN_MISMATCH", b, g, "cross-gstin", 0.8, f"Filed under {g['gstin']}"))
        else:
            results.append(_row("MISSING_IN_2B", b, None, "none"))
    for g in g2b:
        if g["id"] not in used:
            results.append(_row("NOT_IN_BOOKS", None, g, "none"))

    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    emit("Result: " + ", ".join(f"{k.replace('_', ' ').lower()} {v}" for k, v in sorted(counts.items())))
    return {"results": results, "counts": counts}
