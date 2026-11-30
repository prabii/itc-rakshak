"""Agent 1 - Intake. Reads messy Tally/Excel/CSV purchase registers and GSTR-2B (CSV or portal JSON),
maps columns to a canonical schema (Gemini, with a deterministic synonym fallback), normalises
GSTINs / invoice numbers / amounts, and reports data-quality warnings."""
from __future__ import annotations

import csv
import io
import json
import re

from .. import gemini
from ..gst import gstin_is_valid, invoice_key, normalise_gstin, to_amount, to_date

FIELDS = {
    "gstin": "Supplier GSTIN (15 characters)",
    "vendor_name": "Supplier / party name",
    "invoice_no": "Supplier's invoice / bill number (NOT the buyer's voucher number)",
    "invoice_date": "Invoice date",
    "taxable_value": "Taxable value before GST",
    "igst": "Integrated tax amount",
    "cgst": "Central tax amount",
    "sgst": "State/UT tax amount",
    "rate": "GST rate in percent (optional)",
    "amended": "Whether the record is an amendment, Y/N (optional, GSTR-2B only)",
}
REQUIRED = ["gstin", "invoice_no", "taxable_value"]
SYNONYMS = {
    "gstin": ["gstin", "gstin uin", "party gstin", "supplier gstin", "gstin of supplier", "ctin", "gst no"],
    "vendor_name": ["particulars", "party name", "supplier name", "trade legal name", "vendor name", "trdnm", "name"],
    "invoice_no": ["supplier invoice no", "invoice number", "invoice no", "bill no", "inum", "supplier bill no"],
    "invoice_date": ["invoice date", "bill date", "date", "dt"],
    "taxable_value": ["taxable value", "taxable amount", "taxable", "assessable value", "txval"],
    "igst": ["integrated tax", "igst"],
    "cgst": ["central tax", "cgst"],
    "sgst": ["state ut tax", "sgst utgst", "sgst", "utgst"],
    "rate": ["rate", "gst rate", "rt"],
    "amended": ["amended", "amendment"],
}


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(h).lower())).strip()


def _read_table(name: str, data: bytes) -> tuple[list[str], list[list]]:
    lname = name.lower()
    if lname.endswith((".xlsx", ".xlsm")):
        import openpyxl

        ws = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        text = data.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(str(c or "").strip() for c in r)]
    # Tally exports often have title rows above the real header: take the first row with >=4 non-empty cells.
    for i, r in enumerate(rows):
        if sum(1 for c in r if str(c or "").strip()) >= 4:
            return [str(c or "").strip() for c in r], rows[i + 1:]
    raise ValueError(f"{name}: could not find a header row")


def _portal_json_rows(data: bytes) -> list[dict]:
    """Flatten GSTN portal GSTR-2B JSON (data.docdata.b2b / b2ba)."""
    doc = json.loads(data.decode("utf-8-sig"))
    docdata = (doc.get("data") or doc).get("docdata", {})
    out = []
    for section in ("b2b", "b2ba"):
        for sup in docdata.get(section, []) or []:
            for inv in sup.get("inv", []) or []:
                items = inv.get("items") or [inv]
                out.append({
                    "gstin": sup.get("ctin"), "vendor_name": sup.get("trdnm"), "invoice_no": inv.get("inum"),
                    "invoice_date": inv.get("dt"),
                    "taxable_value": sum(to_amount(it.get("txval")) for it in items),
                    "igst": sum(to_amount(it.get("igst")) for it in items),
                    "cgst": sum(to_amount(it.get("cgst")) for it in items),
                    "sgst": sum(to_amount(it.get("sgst")) for it in items),
                    "rate": items[0].get("rt", ""),
                    "amended": "Y" if section == "b2ba" else "N",
                })
    return out


def _synonym_mapping(headers: list[str]) -> dict:
    mapping, used = {}, set()
    normed = [_norm(h) for h in headers]
    for exact in (True, False):
        for field, syns in SYNONYMS.items():
            if field in mapping:
                continue
            for syn in syns:
                hit = next((i for i, h in enumerate(normed) if i not in used and
                            (h == syn if exact else re.search(rf"\b{re.escape(syn)}\b", h))), None)
                if hit is not None:
                    mapping[field] = headers[hit]
                    used.add(hit)
                    break
    return mapping


MAPPING_SCHEMA = {
    "type": "object",
    "properties": {
        "mapping": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string", "enum": list(FIELDS)}, "column": {"type": "string"}},
            "required": ["field", "column"]}},
        "notes": {"type": "string"},
    },
    "required": ["mapping", "notes"],
}


def _gemini_mapping(kind: str, headers: list[str], sample: list[list]) -> tuple[dict, dict]:
    prompt = (
        f"File type: {'GSTR-2B (supplier-reported purchases)' if kind == 'gstr2b' else 'buyer purchase register (Tally/Excel export)'}\n"
        f"Columns: {json.dumps(headers, ensure_ascii=False)}\n"
        f"First rows: {json.dumps([[str(c) for c in r] for r in sample], ensure_ascii=False)}\n\n"
        f"Canonical fields: {json.dumps(FIELDS)}\n"
        "Map each canonical field to exactly one column name from the list (copy it exactly). Omit fields with no column. "
        "Never map the total invoice value to taxable_value. notes: one short sentence on anything odd in the data."
    )
    data, usage = gemini.generate_json(
        "You map Indian GST spreadsheet columns to a schema. Output JSON only.", prompt, MAPPING_SCHEMA)
    mapping = {m["field"]: m["column"] for m in data["mapping"] if m["column"] in headers}
    return {"mapping": mapping, "notes": data.get("notes", "")}, usage


def run(files: dict, emit) -> dict:
    """files = {'books': (name, bytes), 'gstr2b': (name, bytes)}"""
    out = {"books": [], "gstr2b": [], "warnings": [], "mappings": {}, "llm_calls": []}
    for kind in ("books", "gstr2b"):
        name, data = files[kind]
        if name.lower().endswith(".json"):
            raw_rows = _portal_json_rows(data)
            out["mappings"][kind] = {"source": "GSTN portal JSON", "mapping": {}}
            emit(f"{name}: GSTR-2B portal JSON, {len(raw_rows)} invoices")
        else:
            headers, rows = _read_table(name, data)
            mapping, how, notes = _synonym_mapping(headers), "rules", ""
            try:
                g, usage = _gemini_mapping(kind, headers, rows[:3])
                out["llm_calls"].append(usage)
                if all(f in g["mapping"] for f in REQUIRED):
                    mapping, how, notes = g["mapping"], "gemini", g["notes"]
            except gemini.GeminiUnavailable as e:
                emit(f"Gemini unavailable for column mapping ({e}); using rule-based mapping", level="warn")
            missing = [f for f in REQUIRED if f not in mapping]
            if missing:
                raise ValueError(f"{name}: could not find columns for {', '.join(missing)}")
            out["mappings"][kind] = {"source": how, "mapping": mapping, "notes": notes}
            emit(f"{name}: {len(rows)} rows, {len(mapping)} columns mapped by {how}"
                 + (f" ({notes})" if notes else ""))
            idx = {h: i for i, h in enumerate(headers)}
            raw_rows = [{f: (r[idx[col]] if idx[col] < len(r) else "") for f, col in mapping.items()} for r in rows]

        seen = set()
        for n, r in enumerate(raw_rows, 1):
            g = normalise_gstin(r.get("gstin"))
            if not g and not r.get("invoice_no"):
                continue  # totals / blank rows
            rec = {
                "id": f"{'B' if kind == 'books' else 'G'}{n:03d}",
                "gstin": g,
                "vendor_name": re.sub(r"\b(Llp|Ltd|Pvt|Opc)\b", lambda m: {"Llp": "LLP", "Opc": "OPC"}.get(m[1], m[1]),
                                      str(r.get("vendor_name") or "").strip().title()) or g,
                "invoice_no": str(r.get("invoice_no") or "").strip(),
                "invoice_key": invoice_key(r.get("invoice_no")),
                "invoice_date": to_date(r.get("invoice_date")),
                "taxable_value": to_amount(r.get("taxable_value")),
                "igst": to_amount(r.get("igst")), "cgst": to_amount(r.get("cgst")), "sgst": to_amount(r.get("sgst")),
                "amended": str(r.get("amended") or "N").strip().upper().startswith("Y"),
            }
            rec["itc"] = round(rec["igst"] + rec["cgst"] + rec["sgst"], 2)
            rate = to_amount(r.get("rate"))
            rec["rate"] = rate or (round(rec["itc"] * 100 / rec["taxable_value"], 1) if rec["taxable_value"] else 0)
            if not gstin_is_valid(g):
                out["warnings"].append(f"{kind} {rec['id']}: GSTIN {g or '(blank)'} fails format/checksum")
            if (g, rec["invoice_key"]) in seen:
                out["warnings"].append(f"{kind} {rec['id']}: duplicate invoice {rec['invoice_no']} for {g}")
            seen.add((g, rec["invoice_key"]))
            out[kind].append(rec)
    emit(f"Normalised {len(out['books'])} purchase-register rows and {len(out['gstr2b'])} GSTR-2B rows; "
         f"{len(out['warnings'])} data warnings")
    return out
