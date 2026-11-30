"""Agent 5 - Supervisor / Critic, plus the orchestrator that runs agents 1 -> 5.

The orchestrator is a generator that yields trace events, so the UI can show each agent working live.
The critic re-checks every number in code, flags items for a human, and writes the audit trail."""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import time
import uuid

from .. import gemini
from ..gst import filing_deadlines, inr
from . import followup, intake, reconcile, risk

AGENTS = [
    ("intake", "Intake Agent", "Gemini + code"),
    ("reconcile", "Reconciliation Agent", "Code + Gemini for ties"),
    ("risk", "Risk & Rules Agent", "Rules + Gemini"),
    ("followup", "Vendor Follow-up Agent", "Gemini + code"),
    ("supervisor", "Supervisor / Critic", "Code checks + Gemini"),
]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _period(books: list[dict]) -> str:
    months = collections.Counter(b["invoice_date"][:7] for b in books if b["invoice_date"])
    if months:
        return months.most_common(1)[0][0]
    t = dt.date.today()
    return f"{t.year}-{t.month:02d}"


def critic_checks(intake_out, recon, risk_out, vendors) -> list[dict]:
    checks = []

    def check(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    res = recon["results"]
    books_ids = [r["books"]["id"] for r in res if r["books"]]
    g_ids = [r["g2b"]["id"] for r in res if r["g2b"]]
    check("Every purchase-register row reconciled exactly once",
          sorted(books_ids) == sorted(b["id"] for b in intake_out["books"]),
          f"{len(set(books_ids))}/{len(intake_out['books'])} rows")
    check("Every GSTR-2B row used at most once",
          len(g_ids) == len(set(g_ids)) and set(g_ids) == {g["id"] for g in intake_out["gstr2b"]},
          f"{len(set(g_ids))}/{len(intake_out['gstr2b'])} rows")
    itc_books = round(sum(b["itc"] for b in intake_out["books"]), 2)
    matched_itc = round(sum(r["itc_books"] for r in res if r["status"] == "MATCHED"), 2)
    issue_books_itc = round(sum(i["itc_books"] for i in risk_out["issues"]), 2)
    check("Books ITC = matched ITC + ITC on mismatched rows", abs(itc_books - matched_itc - issue_books_itc) < 0.01,
          f"{inr(itc_books)} = {inr(matched_itc)} + {inr(issue_books_itc)}")
    recomputed = round(sum(i["at_risk"] for i in risk_out["issues"]), 2)
    vend_total = round(sum(v["at_risk"] for v in vendors), 2)
    vendor_side = round(sum(i["at_risk"] for i in risk_out["issues"] if i["vendor_side"]), 2)
    check("ITC at risk adds up (issues = vendors + internal)", abs(recomputed - risk_out["total_at_risk"]) < 0.01
          and abs(vend_total - vendor_side) < 0.01, f"{inr(recomputed)}; vendor-side {inr(vend_total)}")
    for i in risk_out["issues"]:
        if i["at_risk"] > i["itc_books"] + 0.01:
            check(f"{i['invoice_no']}: at-risk <= booked ITC", False, f"{inr(i['at_risk'])} > {inr(i['itc_books'])}")
    issues_by_id = {i["id"]: i for i in risk_out["issues"]}
    bad = []
    for v in vendors:
        text = v["draft"]["whatsapp"]
        missing = [issues_by_id[x]["invoice_no"] for x in v["invoice_ids"] if issues_by_id[x]["invoice_no"] not in text]
        if missing:
            bad.append(f"{v['vendor_name']}: missing {', '.join(missing)}")
        # amounts in the draft must all come from the code-built list
        allowed = {inr(issues_by_id[x]["itc_books"]) for x in v["invoice_ids"]} | {
            inr(issues_by_id[x]["taxable_2b"] or 0) for x in v["invoice_ids"]}
        stray = set(re.findall(r"₹\d[\d,]*\d|₹\d", text)) - allowed
        if stray:
            bad.append(f"{v['vendor_name']}: unexpected amounts {', '.join(sorted(stray))}")
    check("Each draft lists every invoice and only code-computed amounts", not bad, "; ".join(bad) or f"{len(vendors)} drafts")
    return checks


SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {"headline": {"type": "string"}, "bullets": {"type": "array", "items": {"type": "string"}}},
    "required": ["headline", "bullets"],
}


def run_pipeline(files: dict, buyer: dict, trigger: str = "upload"):
    job = {"id": uuid.uuid4().hex[:10], "created_at": now(), "trigger": trigger, "buyer": buyer,
           "files": {k: v[0] for k, v in files.items()}, "trace": [], "audit": [], "mode": "live"}
    current = {"agent": None}

    def ev(kind, msg, level="info", **extra):
        e = {"t": now(), "agent": current["agent"], "kind": kind, "level": level, "msg": msg, **extra}
        job["trace"].append(e)
        if level == "warn" and "Gemini unavailable" in msg:
            job["mode"] = "fallback"
        return e

    pending = []

    def emit(msg, level="info"):
        pending.append(ev("log", msg, level))

    def step(key, fn):
        name, uses = next((n, u) for k, n, u in AGENTS if k == key)
        current["agent"] = key
        t0 = time.time()
        yield ev("start", f"{name} started", uses=uses, name=name)
        out = fn()
        while pending:
            yield pending.pop(0)
        yield ev("done", f"{name} finished", ms=int((time.time() - t0) * 1000))
        return out

    job["audit"].append({"t": now(), "actor": "system", "action": "job_created",
                         "detail": f"Trigger: {trigger}; files: {', '.join(job['files'].values())}"})
    yield {"type": "job", "id": job["id"]}

    try:
        intake_out = yield from step("intake", lambda: intake.run(files, emit))
        deadlines = filing_deadlines(_period(intake_out["books"]))
        recon = yield from step("reconcile", lambda: reconcile.run(intake_out, emit))
        risk_out = yield from step("risk", lambda: risk.run(recon, deadlines, emit))
        fu = yield from step("followup", lambda: followup.run(risk_out, buyer["name"], deadlines, emit))

        def supervise():
            checks = critic_checks(intake_out, recon, risk_out, fu["vendors"])
            passed = sum(c["ok"] for c in checks)
            emit(f"{passed}/{len(checks)} arithmetic and consistency checks passed",
                 level="info" if passed == len(checks) else "warn")
            review = []
            for i in risk_out["issues"]:
                reasons = []
                if i["severity"] == "HIGH":
                    reasons.append("high value")
                if i["ims_action"] != i["ims_rule_action"]:
                    reasons.append(f"AI changed IMS action {i['ims_rule_action']} -> {i['ims_action']}")
                if i["match_method"] == "gemini":
                    reasons.append("AI-decided match")
                if reasons:
                    review.append({"issue_id": i["id"], "reasons": reasons})
            emit(f"{len(review)} items flagged for CA review; nothing is sent until the CA approves")
            totals = {
                "invoices_books": len(intake_out["books"]), "invoices_2b": len(intake_out["gstr2b"]),
                "matched": recon["counts"].get("MATCHED", 0), "issues": len(risk_out["issues"]),
                "vendors": len(fu["vendors"]), "itc_books": round(sum(b["itc"] for b in intake_out["books"]), 2),
                "at_risk": risk_out["total_at_risk"], "high": sum(i["severity"] == "HIGH" for i in risk_out["issues"]),
            }
            summary = {"headline": f"{inr(totals['at_risk'])} ITC at risk across {totals['vendors']} vendors; "
                                   f"GSTR-3B due in {deadlines['days_to_3b']} days",
                       "bullets": [f"{totals['matched']} of {totals['invoices_books']} invoices matched GSTR-2B.",
                                   f"{totals['high']} high-risk items need your review first.",
                                   "Vendor drafts are ready; approve each one to send."], "by": "template"}
            try:
                top = sorted(risk_out["issues"], key=lambda i: -i["at_risk"])[:8]
                data, _ = gemini.generate_json(
                    "You are the supervisor of a GST reconciliation team, briefing the CA in 3 short bullets "
                    "(max 20 words each) plus a headline (max 14 words). Use ONLY the rupee figures given, written "
                    "exactly as given. Be concrete about what to do first.",
                    json.dumps({"totals": {k: (inr(v) if k in ("itc_books", "at_risk") else v) for k, v in totals.items()},
                                "deadlines": deadlines,
                                "top_issues": [{"vendor": i["vendor_name"], "cause": i["cause_label"],
                                                "at_risk": inr(i["at_risk"])} for i in top],
                                "failed_checks": [c["check"] for c in checks if not c["ok"]]}, ensure_ascii=False),
                    SUMMARY_SCHEMA)
                allowed = {inr(totals["at_risk"]), inr(totals["itc_books"])} | {
                    inr(x) for i in risk_out["issues"] for x in (i["at_risk"], i["itc_books"])} | {
                    inr(v["at_risk"]) for v in fu["vendors"]}
                text = data["headline"] + " ".join(data["bullets"])
                stray = set(re.findall(r"₹\d[\d,]*\d|₹\d", text)) - allowed
                if stray:
                    emit(f"Critic rejected AI briefing: it contained amounts not computed by code ({', '.join(stray)})", "warn")
                else:
                    summary = {**data, "by": "gemini"}
            except gemini.GeminiUnavailable as e:
                emit(f"Gemini unavailable ({e}); using template briefing", level="warn")
            return checks, review, totals, summary

        checks, review, totals, summary = yield from step("supervisor", supervise)
    except Exception as e:  # surface a clean error to the UI instead of a broken stream
        yield ev("error", f"Run failed: {e}", level="error")
        job["error"] = str(e)
        yield {"type": "error", "job": job}
        return

    job.update({"deadlines": deadlines, "mappings": intake_out["mappings"], "warnings": intake_out["warnings"],
                "issues": risk_out["issues"], "vendors": fu["vendors"], "checks": checks, "review": review,
                "totals": totals, "summary": summary, "matched": [
                    {"invoice_no": r["books"]["invoice_no"], "vendor_name": r["books"]["vendor_name"],
                     "itc": r["itc_books"]} for r in recon["results"] if r["status"] == "MATCHED"]})
    job["audit"].append({"t": now(), "actor": "supervisor", "action": "run_completed",
                         "detail": f"{totals['issues']} issues, {inr(totals['at_risk'])} at risk, "
                                   f"{sum(c['ok'] for c in checks)}/{len(checks)} checks passed, mode={job['mode']}"})
    yield {"type": "result", "job": job}
