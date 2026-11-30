"""Agent 3 - Risk & Rules. Code decides the cause, the rupees at risk and the deadline. Gemini writes the
plain-language explanation for the CA and may propose a different IMS action, which the Supervisor flags."""
from __future__ import annotations

import json

from .. import gemini
from ..gst import inr

CAUSES = {
    "VENDOR_NOT_FILED": "Vendor has not filed this invoice in GSTR-1/IFF",
    "INVOICE_NO_TYPO": "Vendor reported a different invoice number",
    "WRONG_RATE": "Vendor reported a lower GST rate",
    "VALUE_TYPO": "Vendor reported a different taxable value",
    "AMENDMENT": "Vendor amended the invoice to a lower value",
    "WRONG_GSTIN": "Invoice filed under a different supplier GSTIN",
    "BOOKS_ERROR": "GSTR-2B shows more tax than the books (check our entry)",
    "NOT_IN_BOOKS": "In GSTR-2B but not in the purchase register",
}
IMS_ACTIONS = ["Accept", "Reject", "Pending", "No IMS record"]
VENDOR_SIDE = {"VENDOR_NOT_FILED", "INVOICE_NO_TYPO", "WRONG_RATE", "VALUE_TYPO", "AMENDMENT", "WRONG_GSTIN"}

# Rule-based default IMS action (the CA has the final say).
DEFAULT_IMS = {
    "VENDOR_NOT_FILED": ("No IMS record", "Nothing to act on in IMS until the vendor files; chase the vendor before the 2B cut-off."),
    "INVOICE_NO_TYPO": ("Reject", "Reject so the vendor re-reports the correct invoice number through GSTR-1A."),
    "WRONG_RATE": ("Reject", "Accepting locks in lower ITC; reject so the vendor corrects the rate."),
    "VALUE_TYPO": ("Reject", "Accepting locks in lower ITC; reject so the vendor corrects the taxable value."),
    "AMENDMENT": ("Pending", "Keep pending until the vendor confirms the amendment or issues a credit note."),
    "WRONG_GSTIN": ("No IMS record", "The invoice is not in our 2B under this supplier; ask the vendor which GSTIN filed it."),
    "BOOKS_ERROR": ("Accept", "Vendor data looks right; correct our purchase entry."),
    "NOT_IN_BOOKS": ("Pending", "Keep pending until we confirm the goods were received and booked."),
}


def classify(r: dict) -> tuple[str, float]:
    s = r["status"]
    if s == "MISSING_IN_2B":
        return "VENDOR_NOT_FILED", r["itc_books"]
    if s == "INVOICE_NO_MISMATCH":
        return "INVOICE_NO_TYPO", r["itc_books"]
    if s == "GSTIN_MISMATCH":
        return "WRONG_GSTIN", r["itc_books"]
    if s == "NOT_IN_BOOKS":
        return "NOT_IN_BOOKS", 0.0
    b, g = r["books"], r["g2b"]
    if r["itc_diff"] < 0:
        return "BOOKS_ERROR", 0.0
    if g["amended"]:
        return "AMENDMENT", r["itc_diff"]
    if abs(b["rate"] - g["rate"]) >= 0.5 and abs(b["taxable_value"] - g["taxable_value"]) <= 1:
        return "WRONG_RATE", r["itc_diff"]
    return "VALUE_TYPO", r["itc_diff"]


def severity(cause: str, at_risk: float) -> str:
    if at_risk >= 25000 or cause == "WRONG_GSTIN":
        return "HIGH"
    if at_risk >= 5000:
        return "MEDIUM"
    return "LOW"


EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "explanation": {"type": "string"},
            "ims_action": {"type": "string", "enum": IMS_ACTIONS},
            "ims_reason": {"type": "string"},
        },
        "required": ["id", "explanation", "ims_action", "ims_reason"]}}},
    "required": ["items"],
}


def run(recon: dict, deadlines: dict, emit) -> dict:
    issues = []
    for n, r in enumerate(recon["results"], 1):
        if r["status"] == "MATCHED":
            continue
        cause, at_risk = classify(r)
        ref = r["books"] or r["g2b"]
        ims, why = DEFAULT_IMS[cause]
        issues.append({
            "id": f"I{n:03d}", "status": r["status"], "cause": cause, "cause_label": CAUSES[cause],
            "gstin": ref["gstin"], "vendor_name": ref["vendor_name"],
            "invoice_no": (r["books"] or r["g2b"])["invoice_no"],
            "invoice_no_2b": r["g2b"]["invoice_no"] if r["g2b"] else None,
            "invoice_date": ref["invoice_date"],
            "taxable_books": r["books"]["taxable_value"] if r["books"] else None,
            "taxable_2b": r["g2b"]["taxable_value"] if r["g2b"] else None,
            "rate_books": r["books"]["rate"] if r["books"] else None,
            "rate_2b": r["g2b"]["rate"] if r["g2b"] else None,
            "itc_books": r["itc_books"], "itc_2b": r["itc_2b"],
            "at_risk": round(at_risk, 2), "severity": severity(cause, at_risk),
            "vendor_side": cause in VENDOR_SIDE and at_risk > 0,
            "ims_action": ims, "ims_reason": why, "ims_rule_action": ims,
            "explanation": f"{CAUSES[cause]}. {inr(at_risk)} of ITC at risk." if at_risk else CAUSES[cause] + ".",
            "match_note": r["note"], "match_method": r["method"], "explained_by": "rules",
        })
    total = round(sum(i["at_risk"] for i in issues), 2)
    emit(f"{len(issues)} issues classified by rules; {inr(total)} ITC at risk; "
         f"GSTR-3B for {deadlines['period_label']} due {deadlines['gstr3b_due']} ({deadlines['days_to_3b']} days)")

    if issues:
        facts = [{k: i[k] for k in ("id", "cause", "vendor_name", "invoice_no", "invoice_no_2b", "taxable_books",
                                     "taxable_2b", "rate_books", "rate_2b", "itc_books", "itc_2b", "at_risk",
                                     "ims_rule_action")} for i in issues]
        try:
            data, _ = gemini.generate_json(
                "You are a senior Indian GST practitioner advising a CA on GSTR-2B vs purchase-register mismatches "
                "under the Invoice Management System (IMS). Amounts are computed by code and are correct; "
                "never recompute or restate rupee amounts. For each item write one short plain-English explanation "
                "(max 25 words) of what went wrong and what fixes it, and choose the IMS action. Keep the rule "
                "action unless you have a clear reason; if you change it, say why in ims_reason.",
                f"Return period {deadlines['period_label']}, GSTR-3B due {deadlines['gstr3b_due']}.\n"
                + json.dumps(facts), EXPLAIN_SCHEMA)
            by_id = {d["id"]: d for d in data["items"]}
            changed = 0
            for i in issues:
                d = by_id.get(i["id"])
                if not d:
                    continue
                i["explanation"], i["explained_by"] = d["explanation"], "gemini"
                if d["ims_action"] != i["ims_action"]:
                    changed += 1
                i["ims_action"], i["ims_reason"] = d["ims_action"], d["ims_reason"]
            emit(f"Gemini explained {len(by_id)} issues; changed {changed} IMS suggestions (flagged for CA)")
        except gemini.GeminiUnavailable as e:
            emit(f"Gemini unavailable ({e}); using rule-based explanations", level="warn")
    return {"issues": issues, "total_at_risk": total}
