"""Agent 4 - Vendor Follow-up. One consolidated WhatsApp + email per vendor, Hindi or English.
Gemini writes the wording; code inserts the exact invoice list (numbers are never written by the LLM)."""
from __future__ import annotations

import datetime as dt
import json

from .. import gemini
from ..gst import default_language, gstin_state, inr

PLACEHOLDER = "{{INVOICE_LIST}}"

FIX = {
    "en": {
        "VENDOR_NOT_FILED": "not in your GSTR-1/IFF. Please file it.",
        "INVOICE_NO_TYPO": "reported as {inv2b}. Please correct the invoice number in GSTR-1A.",
        "WRONG_RATE": "reported at {r2b}% instead of {rb}%. Please correct the rate.",
        "VALUE_TYPO": "taxable value reported as {t2b}. Please correct it.",
        "AMENDMENT": "amended down to {t2b}. Please confirm, or send the credit note.",
        "WRONG_GSTIN": "not under your GSTIN in our GSTR-2B. Please check which GSTIN you filed it under.",
    },
    "hi": {
        "VENDOR_NOT_FILED": "आपके GSTR-1/IFF में नहीं है। कृपया फाइल करें।",
        "INVOICE_NO_TYPO": "{inv2b} नंबर से दर्ज है। कृपया GSTR-1A में इनवॉइस नंबर सुधारें।",
        "WRONG_RATE": "{rb}% की जगह {r2b}% पर दर्ज है। कृपया रेट सुधारें।",
        "VALUE_TYPO": "कर योग्य मूल्य {t2b} दर्ज है। कृपया सुधारें।",
        "AMENDMENT": "संशोधित करके {t2b} किया गया है। कृपया पुष्टि करें या क्रेडिट नोट भेजें।",
        "WRONG_GSTIN": "हमारे GSTR-2B में आपके GSTIN पर नहीं है। कृपया देखें किस GSTIN से फाइल हुआ।",
    },
}


def _fmt_date(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d-%m-%Y")
    except ValueError:
        return iso or "-"


def invoice_list(items: list[dict], lang: str) -> str:
    lines = []
    for i in items:
        fix = FIX[lang][i["cause"]].format(inv2b=i["invoice_no_2b"], r2b=f"{i['rate_2b']:g}" if i["rate_2b"] else "",
                                           rb=f"{i['rate_books']:g}" if i["rate_books"] else "",
                                           t2b=inr(i["taxable_2b"] or 0))
        if lang == "hi":
            lines.append(f"• {i['invoice_no']} ({_fmt_date(i['invoice_date'])}), GST {inr(i['itc_books'])}: {fix}")
        else:
            lines.append(f"• {i['invoice_no']} dated {_fmt_date(i['invoice_date'])}, GST {inr(i['itc_books'])}: {fix}")
    return "\n".join(lines)


def _fallback(v: dict, buyer: str, deadlines: dict, lang: str) -> dict:
    fix_by = (dt.date.fromisoformat(deadlines["gstr2b_date"]) - dt.timedelta(days=1)).strftime("%d %b")
    if lang == "hi":
        wa = (f"नमस्ते {v['vendor_name']} जी,\n\n{buyer} की ओर से। {deadlines['period_label']} के हमारे GSTR-2B में "
              f"आपके इन इनवॉइस में समस्या है, जिससे हमारा इनपुट टैक्स क्रेडिट रुक रहा है:\n\n{PLACEHOLDER}\n\n"
              f"कृपया {fix_by} तक सुधार कर दें, ताकि GSTR-3B से पहले यह ठीक हो जाए। धन्यवाद।")
        subj = f"{deadlines['period_label']}: GSTR-1 में सुधार की ज़रूरत, {buyer}"
    else:
        wa = (f"Hello {v['vendor_name']},\n\nThis is {buyer}. Our GSTR-2B for {deadlines['period_label']} shows "
              f"problems with these invoices, which blocks our input tax credit:\n\n{PLACEHOLDER}\n\n"
              f"Please fix them by {fix_by} so the credit reaches us before GSTR-3B. Thank you.")
        subj = f"{deadlines['period_label']} GSTR-1 corrections needed for {buyer}"
    return {"whatsapp": wa, "email_subject": subj, "email_body": wa}


DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"drafts": {"type": "array", "items": {
        "type": "object",
        "properties": {"gstin": {"type": "string"}, "whatsapp": {"type": "string"},
                       "email_subject": {"type": "string"}, "email_body": {"type": "string"}},
        "required": ["gstin", "whatsapp", "email_subject", "email_body"]}}},
    "required": ["drafts"],
}


def _llm_drafts(vendors: list[dict], buyer: str, deadlines: dict) -> dict:
    brief = [{"gstin": v["gstin"], "vendor_name": v["vendor_name"], "language": v["language"],
              "problems": sorted({i["cause"] for i in v["items"]}), "invoice_count": len(v["items"])}
             for v in vendors]
    data, usage = gemini.generate_json(
        "You write short, polite vendor follow-up messages for an Indian MSME's accounts team about GST "
        "mismatches. Write in the requested language: 'hi' = natural conversational Hindi in Devanagari, with "
        "GST terms like GSTR-1, GSTIN, invoice kept in English; 'en' = simple Indian business English. "
        f"Each whatsapp and email_body MUST contain the exact token {PLACEHOLDER} on its own line where the "
        "invoice list goes. Do NOT write any invoice numbers, dates, rupee amounts or rates yourself. "
        "WhatsApp: max 70 words plus the token, warm, one clear ask with the fix-by date. "
        "Email: slightly more formal, same ask.",
        f"Buyer: {buyer}\nPeriod: {deadlines['period_label']}\n"
        f"Fix-by date: before {deadlines['gstr2b_date']} (GSTR-2B cut-off); GSTR-3B due {deadlines['gstr3b_due']}\n"
        + json.dumps(brief, ensure_ascii=False), DRAFT_SCHEMA, temperature=0.5)
    return {d["gstin"]: d for d in data["drafts"]}, usage


def _finalise(v: dict, d: dict, by: str) -> dict:
    lst = invoice_list(v["items"], v["language"])
    for k in ("whatsapp", "email_body"):
        t = d[k]
        d[k] = t.replace(PLACEHOLDER, lst) if PLACEHOLDER in t else f"{t.rstrip()}\n\n{lst}"
    return {**d, "language": v["language"], "drafted_by": by}


def build_vendors(issues: list[dict]) -> list[dict]:
    vendors = {}
    for i in issues:
        if not i["vendor_side"]:
            continue
        v = vendors.setdefault(i["gstin"], {"gstin": i["gstin"], "vendor_name": i["vendor_name"],
                                            "state": gstin_state(i["gstin"]), "language": default_language(i["gstin"]),
                                            "items": [], "at_risk": 0.0})
        v["items"].append(i)
        v["at_risk"] = round(v["at_risk"] + i["at_risk"], 2)
    return sorted(vendors.values(), key=lambda v: -v["at_risk"])


def redraft(v: dict, lang: str, buyer: str, deadlines: dict) -> dict:
    v = {**v, "language": lang}
    try:
        drafts, _ = _llm_drafts([v], buyer, deadlines)
        d = drafts.get(v["gstin"]) or next(iter(drafts.values()))
        return _finalise(v, dict(d), "gemini")
    except (gemini.GeminiUnavailable, StopIteration):
        return _finalise(v, _fallback(v, buyer, deadlines, lang), "template")


def run(risk: dict, buyer: str, deadlines: dict, emit) -> dict:
    vendors = build_vendors(risk["issues"])
    emit(f"{len(vendors)} vendors to chase: " + ", ".join(
        f"{v['vendor_name']} ({'Hindi' if v['language'] == 'hi' else 'English'})" for v in vendors))
    try:
        drafts, usage = _llm_drafts(vendors, buyer, deadlines) if vendors else ({}, None)
        by = "gemini"
    except gemini.GeminiUnavailable as e:
        emit(f"Gemini unavailable ({e}); using message templates", level="warn")
        drafts, by = {}, "template"
    for v in vendors:
        d = drafts.get(v["gstin"])
        v["draft"] = _finalise(v, dict(d), by) if d else _finalise(v, _fallback(v, buyer, deadlines, v["language"]), "template")
        v["status"] = "awaiting_approval"
        v["invoice_ids"] = [i["id"] for i in v["items"]]
    for v in vendors:
        v.pop("items")
    emit(f"Drafted {len(vendors)} consolidated WhatsApp + email messages; none sent (waiting for CA approval)")
    return {"vendors": vendors}
