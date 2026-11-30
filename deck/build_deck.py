"""Fill the BUILD 2036 submission template with ITC Rakshak content.

python deck/build_deck.py --github <url> --video <url>
"""
from __future__ import annotations

import argparse
import pathlib

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "Build 2036 _ Prototype Submission Deck Template.pptx"
SHOTS = ROOT / "docs" / "screenshots"
LIVE = "https://itc-rakshak-809926629387.asia-south1.run.app"

RED, DARK, INK = RGBColor(0xD9, 0x10, 0x10), RGBColor(0x20, 0x27, 0x29), RGBColor(0x33, 0x3B, 0x3E)
MUTED, TINT, RTINT = RGBColor(0x6B, 0x72, 0x75), RGBColor(0xF3, 0xF4, 0xF5), RGBColor(0xFD, 0xEC, 0xEC)
GREEN, GTINT, WHITE = RGBColor(0x17, 0x6B, 0x3A), RGBColor(0xE6, 0xF4, 0xEA), RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"


def text(slide, x, y, w, h, paras, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         margin=0.04, name=None, space=4):
    """paras: str | list of str | list of list[(text, {opts})]."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(space)
        runs = p if isinstance(p, list) else [(p, {})]
        for t, o in runs:
            r = para.add_run()
            r.text = t
            f = r.font
            f.name, f.size = FONT, Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = o.get("color", color)
    return tb


def bullets(slide, x, y, w, h, items, size=12, color=INK, space=5):
    tb = text(slide, x, y, w, h, [[("•  ", {"color": RED, "bold": True}), *(
        it if isinstance(it, list) else [(it, {})])] for it in items], size=size, color=color, space=space)
    return tb


def box(slide, x, y, w, h, fill=TINT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.text_frame.text = ""
    return s


def stat(slide, x, y, w, h, big, label, fill=TINT, fg=DARK, sub=MUTED, big_size=26):
    box(slide, x, y, w, h, fill)
    text(slide, x + 0.15, y + 0.1, w - 0.3, 0.55, big, size=big_size, bold=True, color=fg)
    text(slide, x + 0.15, y + 0.12 + big_size / 52, w - 0.3, h - 0.7, label, size=11, color=sub)


def circle_num(slide, x, y, n, d=0.36, fill=RED):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(n)
    r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(13), True, WHITE, FONT
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE


def set_heading(slide, title):
    """Turn the template's instruction box into a compact slide heading (keeps the template font/colour)."""
    sh = next(s for s in slide.shapes if s.has_text_frame and s.text_frame.text.strip())
    tf = sh.text_frame
    for p in list(tf.paragraphs)[1:]:
        p._p.getparent().remove(p._p)
    first = tf.paragraphs[0]
    first.space_before, first.space_after, first.line_spacing = Pt(0), Pt(0), 1.0
    runs = first.runs
    runs[0].text = title
    runs[0].font.size = Pt(20)
    runs[0].font.bold = True
    runs[0].font.color.rgb = DARK
    for r in runs[1:]:
        r._r.getparent().remove(r._r)
    sh.left, sh.top, sh.width, sh.height = Inches(0.4), Inches(0.78), Inches(9.2), Inches(0.5)
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.auto_size = None


def down_arrow(slide, x, y, w=0.28, h=0.26, color=MUTED):
    a = slide.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    a.fill.solid()
    a.fill.fore_color.rgb = color
    a.line.fill.background()
    a.shadow.inherit = False


def right_arrow(slide, x, y, w=0.22, h=0.22, color=MUTED):
    a = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    a.fill.solid()
    a.fill.fore_color.rgb = color
    a.line.fill.background()
    a.shadow.inherit = False


def build(github: str, video: str, out: pathlib.Path):
    prs = Presentation(TEMPLATE)
    S = list(prs.slides)

    # 1 Title ---------------------------------------------------------------------------------------
    labels = {"Team Name :": "Rush_In_Last", "Team Leader Name :": "Satti Sai Srikara Prabhas",
              "Problem Statement :": "Applied AI & Agentic Intelligence · agentic GST ITC protection for MSMEs"}
    for sh in S[0].shapes:
        if sh.has_text_frame and sh.text_frame.text.strip() in labels:
            p = sh.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = "  " + labels[sh.text_frame.text.strip()]
            r.font.size = Pt(13 if "Problem" in sh.text_frame.text else 15)
            r.font.color.rgb = RED
            r.font.name = FONT
            r.font.bold = True

    # 2 Brief ---------------------------------------------------------------------------------------
    s = S[1]
    set_heading(s, "Brief about the prototype")
    text(s, 0.45, 1.35, 5.5, 0.75, [[("ITC Rakshak", {"bold": True, "color": RED}),
                                     (" is a 5-agent AI system on Google Cloud that protects GST Input Tax Credit "
                                      "for Indian MSMEs and their CA firms. Existing tools ", {}),
                                     ("report", {"italic": True}), (" GSTR-2B mismatches; Rakshak's agents ", {}),
                                     ("resolve", {"bold": True}), (" them.", {})]], size=13)
    bullets(s, 0.45, 2.2, 5.5, 2.2, [
        "Reconciles the purchase register against GSTR-2B (exact + fuzzy matching)",
        "Explains every mismatch, prices the ₹ at risk and suggests the IMS action",
        "Drafts one WhatsApp + email per vendor, in Hindi or English",
        "Nothing is sent until the CA clicks Approve; every step is audited",
    ], size=12.5)
    box(s, 0.45, 4.3, 5.5, 0.85, RTINT)
    text(s, 0.6, 4.36, 5.25, 0.75, [[("Why now: ", {"bold": True, "color": RED}),
                                     ("from 1 Apr 2026 IMS is mandatory and GSTR-3B is hard-blocked when claimed ITC "
                                      "exceeds GSTR-2B. A DRC-01C must be answered in 7 days (Rule 88D).", {})]], size=11.5,
         anchor=MSO_ANCHOR.MIDDLE)
    for i, (big, lbl, fill, fg, sub) in enumerate([
        ("₹2.29L", "ITC at risk found in the demo client (40 invoices)", DARK, WHITE, RGBColor(0xF2, 0xB8, 0xB0)),
        ("6 / 6", "faulty vendors caught, 0 false alarms", TINT, DARK, MUTED),
        ("23 s", "full 5-agent run, live on Cloud Run", TINT, DARK, MUTED),
        ("5 / 5", "arithmetic checks passed by the critic", TINT, DARK, MUTED)]):
        stat(s, 6.25 + (i % 2) * 1.67, 1.4 + (i // 2) * 1.9, 1.55, 1.75, big, lbl, fill, fg, sub, big_size=24)

    # 3 Opportunity ----------------------------------------------------------------------------------
    s = S[2]
    set_heading(s, "Opportunity: from reporting mismatches to resolving them")
    box(s, 0.45, 1.4, 4.35, 2.45, TINT)
    text(s, 0.65, 1.5, 4.0, 0.35, "Existing tools (ClearTax, Tally, GimBooks)", size=13, bold=True, color=MUTED)
    bullets(s, 0.65, 1.92, 4.0, 1.9, [
        "Match invoices and print a mismatch report",
        "The CA still chases dozens of vendors by phone, between the 14th and the 20th",
        "No ₹-at-risk ranking, deadline view or IMS action per invoice",
        "English-only, no closed loop back to the vendor"], size=11.5, color=INK)
    box(s, 5.2, 1.4, 4.35, 2.45, DARK)
    text(s, 5.4, 1.5, 4.0, 0.35, "ITC Rakshak", size=13, bold=True, color=RGBColor(0xFF, 0x8A, 0x80))
    bullets(s, 5.4, 1.92, 4.0, 1.9, [
        "Agents close the loop: reconcile → explain → price → chase → approve",
        "One consolidated vendor message in Hindi or English, invoice list inserted by code",
        "₹ at risk, days to GSTR-3B and Accept / Reject / Pending per invoice",
        "Monthly auto-run on the 14th, when GSTR-2B is generated"], size=11.5, color=WHITE)
    right_arrow(s, 4.85, 2.5, 0.3, 0.3, RED)
    usps = [("Code does the maths", "LLM only judges and writes; ₹ figures are exact"),
            ("Human in the loop", "No message or IMS action without the CA's Approve"),
            ("Data stays put", "Runs in the customer's own Google Cloud project")]
    for i, (t, d) in enumerate(usps):
        x = 0.45 + i * 3.07
        box(s, x, 4.05, 2.95, 1.1, RTINT)
        text(s, x + 0.15, 4.12, 2.65, 0.3, [[("USP " + str(i + 1) + "  ", {"color": RED, "bold": True}), (t, {"bold": True})]], size=12)
        text(s, x + 0.15, 4.45, 2.65, 0.65, d, size=11, color=INK)

    # 4 Features -------------------------------------------------------------------------------------
    s = S[3]
    set_heading(s, "Features offered by the solution")
    feats = [
        ("Messy-file intake", "Tally/Excel/CSV and GSTR-2B CSV or portal JSON. Gemini maps the columns; GSTIN checksum validation."),
        ("Smart reconciliation", "Exact GSTIN + invoice match with tolerance, fuzzy match for typos, Gemini breaks ties."),
        ("Risk & IMS engine", "Cause, ₹ at risk, severity, GSTR-3B deadline and Accept / Reject / Pending per invoice."),
        ("Vernacular vendor chasers", "One WhatsApp + email per vendor in Hindi or English; the exact invoice list is inserted by code."),
        ("Supervisor / critic", "5 arithmetic checks; rejects AI text with invented ₹ amounts; flags items for the CA."),
        ("Approval queue + audit", "CA edits and approves each message and the IMS actions; every step is logged."),
    ]
    for i, (t, d) in enumerate(feats):
        x, y = 0.45 + (i % 3) * 3.07, 1.4 + (i // 3) * 1.9
        box(s, x, y, 2.95, 1.75, TINT)
        circle_num(s, x + 0.15, y + 0.15, i + 1)
        text(s, x + 0.6, y + 0.15, 2.25, 0.4, t, size=13, bold=True, color=DARK, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.15, y + 0.65, 2.65, 1.05, d, size=11, color=INK)

    # 5 Process flow ---------------------------------------------------------------------------------
    s = S[4]
    set_heading(s, "Process flow: one month for one client GSTIN")
    steps = [("Trigger", "Upload, or Cloud Scheduler on the 14th", MUTED),
             ("Intake", "Parse + map columns + normalise", RED), ("Reconcile", "Exact, then fuzzy match", RED),
             ("Risk", "Cause, ₹, deadline, IMS action", RED), ("Follow-up", "Hindi/English vendor drafts", RED),
             ("Supervisor", "Checks totals, flags, audit", RED)]
    w = 1.42
    for i, (t, d, c) in enumerate(steps):
        x = 0.45 + i * (w + 0.13)
        ch = s.shapes.add_shape(MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, Inches(x), Inches(1.45), Inches(w), Inches(0.62))
        ch.fill.solid()
        ch.fill.fore_color.rgb = c if i else DARK
        ch.line.fill.background()
        ch.shadow.inherit = False
        tf = ch.text_frame
        tf.word_wrap = False
        tf.margin_left, tf.margin_right, tf.margin_top, tf.margin_bottom = Inches(0.12 if i else 0.02), 0, 0, 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        lines = [("Agent " + str(i), 9), (t, 11)] if i else [(t, 11)]
        for j, (lt, sz) in enumerate(lines):
            p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = lt
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(sz), j == len(lines) - 1, WHITE, FONT
        text(s, x, 2.15, w, 0.6, d, size=10.5, color=INK, align=PP_ALIGN.CENTER)
    down_arrow(s, 8.85, 2.78, 0.3, 0.3, RED)
    loop = [("CA approval queue", "Reviews ₹-at-risk dashboard, edits and approves each draft", DARK),
            ("Message to vendor", "WhatsApp / email, one per vendor (prototype: queued, not sent)", INK),
            ("Vendor fixes GSTR-1 / 1A", "Files the missing invoice or corrects number, rate or value", INK),
            ("ITC recovered", "Next GSTR-2B matches; GSTR-3B files without a block", GREEN)]
    for i, (t, d, c) in enumerate(reversed(loop)):
        x = 0.45 + i * 2.32
        box(s, x, 3.15, 2.1, 1.3, TINT if c != DARK else DARK)
        text(s, x + 0.12, 3.22, 1.86, 0.35, t, size=12, bold=True, color=WHITE if c == DARK else c)
        text(s, x + 0.12, 3.58, 1.86, 0.85, d, size=10.5, color=WHITE if c == DARK else INK)
        if i < 3:
            a = s.shapes.add_shape(MSO_SHAPE.LEFT_ARROW, Inches(x + 2.12), Inches(3.68), Inches(0.18), Inches(0.22))
            a.fill.solid(); a.fill.fore_color.rgb = MUTED; a.line.fill.background(); a.shadow.inherit = False
    text(s, 0.45, 4.6, 9.1, 0.6, [[("Use case: ", {"bold": True, "color": RED}),
                                   ("a CA with 50 client GSTINs gets every client reconciled on the 14th, sees the ₹ at risk "
                                    "ranked by deadline, and clears vendor chasing in a few clicks instead of a week of calls.", {})]],
         size=11.5)

    # 6 Wireframes -----------------------------------------------------------------------------------
    s = S[5]
    set_heading(s, "Screens of the working prototype")
    pic = s.shapes.add_picture(str(SHOTS / "02_briefing_issues.png"), Inches(0.45), Inches(1.38), height=Inches(3.85))
    pic.name = "Dashboard: briefing and IMS actions"
    x0 = 0.45 + pic.width / 914400 + 0.3
    text(s, x0, 1.45, 9.55 - x0, 0.4, "CA dashboard", size=14, bold=True, color=DARK)
    bullets(s, x0, 1.9, 9.55 - x0, 3.3, [
        "Supervisor briefing written by Gemini and checked by code",
        "Every mismatch: cause, ₹ at risk, risk level",
        "Suggested IMS action with the reason",
        "Items needing human review are flagged",
        "One click approves the IMS actions; logged in the audit trail"], size=11.5)

    # 7 Architecture ---------------------------------------------------------------------------------
    s = S[6]
    set_heading(s, "Architecture on Google Cloud")
    tops = [("CA / MSME user", "Web dashboard (any browser)"), ("Input files", "Purchase register + GSTR-2B"),
            ("Cloud Scheduler", "14th monthly · OIDC-signed call")]
    for i, (t, d) in enumerate(tops):
        x = 0.9 + i * 2.85
        box(s, x, 1.35, 2.55, 0.6, TINT)
        text(s, x + 0.1, 1.36, 2.35, 0.58, [[(t, {"bold": True})], [(d, {"size": 10, "color": MUTED})]], size=11.5,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, space=0)
        down_arrow(s, x + 1.13, 1.98, 0.28, 0.2)
    box(s, 0.45, 2.22, 9.1, 1.62, RGBColor(0xFF, 0xF6, 0xF6), line=RED)
    text(s, 0.6, 2.25, 8.8, 0.3, [[("Cloud Run · itc-rakshak · asia-south1 (Mumbai)", {"bold": True, "color": RED}),
                                   ("    Flask API + web UI + Supervisor orchestrator, live agent trace streamed as NDJSON", {"color": INK})]],
         size=11)
    agents = ["1 Intake", "2 Reconcile", "3 Risk & Rules", "4 Follow-up", "5 Supervisor"]
    for i, a in enumerate(agents):
        x = 0.65 + i * 1.78
        box(s, x, 2.62, 1.6, 0.5, DARK)
        text(s, x, 2.62, 1.6, 0.5, a, size=11.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        if i < 4:
            right_arrow(s, x + 1.6, 2.76, 0.18, 0.2, RED)
    box(s, 0.65, 3.24, 8.7, 0.46, RTINT)
    text(s, 0.65, 3.24, 8.7, 0.46, "Human in the loop: CA approval queue · ₹-at-risk dashboard · audit log",
         size=11.5, bold=True, color=RED, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    bots = [("Vertex AI Gemini", "3.5 Flash · JSON-schema outputs"), ("Firestore", "Jobs, results, audit trail"),
            ("Cloud Storage", "Uploaded files (private)"), ("WhatsApp / Email", "Vendor messages (drafts in prototype)")]
    for i, (t, d) in enumerate(bots):
        x = 0.45 + i * 2.3
        down_arrow(s, x + 0.95, 3.9, 0.28, 0.2)
        box(s, x, 4.15, 2.15, 0.72, TINT)
        text(s, x + 0.08, 4.16, 1.99, 0.7, [[(t, {"bold": True})], [(d, {"size": 10, "color": MUTED})]], size=11.5,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, space=0)
    text(s, 0.45, 4.95, 9.1, 0.3, "Least-privilege service account (datastore.user, aiplatform.user, logWriter) · no key files · "
                                  "financial text never written to logs", size=10, color=MUTED, align=PP_ALIGN.CENTER)

    # 8 Technologies ---------------------------------------------------------------------------------
    s = S[7]
    set_heading(s, "Technologies used")
    rows = [("AI model", "Vertex AI Gemini 3.5 Flash; Gemini 3.8 Flash for ambiguous matches; JSON-schema outputs, low thinking level"),
            ("AI SDK", "google-genai (Python) with vertexai=True; Application Default Credentials, no API keys"),
            ("Agents", "Python supervisor pattern: 5 agents, deterministic code for every ₹ figure, fallback without AI"),
            ("Backend", "Python 3.12, Flask, Gunicorn; agent trace streamed live to the browser"),
            ("Frontend", "HTML, CSS, vanilla JS dashboard with Hindi (Devanagari) support"),
            ("Hosting", "Google Cloud Run (asia-south1), built by Cloud Build into Artifact Registry"),
            ("Data", "Firestore Native (asia-south1) for jobs + audit; Cloud Storage for uploads"),
            ("Scheduling", "Cloud Scheduler, monthly on the 14th, OIDC token verified by the app"),
            ("Security", "Least-privilege service account, per-IP rate limits, no personal data in logs")]
    tbl = s.shapes.add_table(len(rows), 2, Inches(0.45), Inches(1.38), Inches(9.1), Inches(3.8)).table
    tbl.columns[0].width, tbl.columns[1].width = Inches(1.55), Inches(7.55)
    for r, (k, v) in enumerate(rows):
        for c, val in enumerate((k, v)):
            cell = tbl.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = (DARK if c == 0 else (TINT if r % 2 == 0 else WHITE))
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.text = ""
            run = tf.paragraphs[0].add_run()
            run.text = val
            run.font.size, run.font.name = Pt(11 if c else 11.5), FONT
            run.font.bold = c == 0
            run.font.color.rgb = WHITE if c == 0 else INK
        tbl.rows[r].height = Inches(0.42)

    # 9 Cost -----------------------------------------------------------------------------------------
    s = S[8]
    set_heading(s, "Estimated implementation and running cost")
    text(s, 0.45, 1.35, 4.4, 0.35, "Running cost per client GSTIN per month (measured)", size=13, bold=True, color=DARK)
    for i, (big, lbl) in enumerate([("5", "Gemini calls per monthly run"), ("~8.5k", "tokens per run (5.1k in, 3.4k out)"),
                                    ("23 s", "Cloud Run compute per run"), ("0", "servers to manage (scales to zero)")]):
        stat(s, 0.45 + (i % 2) * 2.2, 1.8 + (i // 2) * 1.32, 2.05, 1.2, big, lbl, big_size=22)
    text(s, 0.45, 4.48, 4.3, 0.75, "AI cost is a few thousand Flash-tier tokens per GSTIN-month, a tiny fraction of the price. "
                                   "Firestore and Cloud Storage stay near free-tier at pilot scale.", size=10.5, color=MUTED)
    box(s, 5.1, 1.35, 4.45, 2.75, DARK)
    text(s, 5.3, 1.45, 4.1, 0.35, "Who pays (to validate with pilots)", size=13, bold=True, color=WHITE)
    price = [("CA firms", "₹199–499 per client GSTIN / month (50 clients ≈ ₹10–25k / month)"),
             ("Mid-size MSMEs", "₹1,000–3,000 / month flat"),
             ("Success fee", "2–5% of ITC recovered: pay only when it works"),
             ("Build to pilot", "2-person team; Google Cloud credits; 10 Indore CA firms hand-held in month 1")]
    text(s, 5.3, 1.9, 4.1, 3.2, [[(k + "  ", {"bold": True, "color": RGBColor(0xFF, 0x8A, 0x80)}), (v, {"color": WHITE})]
                                 for k, v in price], size=11.5, space=9)
    box(s, 5.1, 4.25, 4.45, 0.95, RTINT)
    text(s, 5.25, 4.25, 4.15, 0.95, [[("Value: ", {"bold": True, "color": RED}),
                                      ("one blocked ₹50,000 of ITC costs an MSME more than a year's subscription.", {})]],
         size=11.5, anchor=MSO_ANCHOR.MIDDLE)

    # 10 Snapshots -----------------------------------------------------------------------------------
    s = S[9]
    set_heading(s, "Snapshots of the prototype")
    p1 = s.shapes.add_picture(str(SHOTS / "01_trace_kpis.png"), Inches(0.45), Inches(1.4), width=Inches(4.75))
    p1.name = "Live agent trace and KPI cards"
    p2 = s.shapes.add_picture(str(SHOTS / "03_vendor_followups.png"), Inches(5.4), Inches(1.4), width=Inches(4.15))
    p2.name = "Vendor follow-up approval queue with Hindi WhatsApp draft"
    y1 = 1.4 + p1.height / 914400 + 0.08
    y2 = 1.4 + p2.height / 914400 + 0.08
    text(s, 0.45, y1, 4.75, 0.5, "Live agent trace: 5 agents run in 23 s; KPI cards show ₹2.29L at risk, 6 vendors, days to GSTR-3B",
         size=10.5, color=MUTED)
    text(s, 5.4, y2, 4.15, 0.7, "Approval queue: Gemini's Hindi WhatsApp draft with the exact invoice list; the CA edits, "
                                "switches language and approves", size=10.5, color=MUTED)

    # 11 Performance ---------------------------------------------------------------------------------
    s = S[10]
    set_heading(s, "Prototype performance (measured on Cloud Run)")
    cd = CategoryChartData()
    cd.categories = ["Intake", "Reconcile", "Risk & Rules", "Follow-up", "Supervisor"]
    cd.add_series("Seconds", (5.9, 0.01, 3.7, 6.4, 3.6))
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.45), Inches(1.35), Inches(4.6), Inches(3.3), cd)
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.text_frame.text = "Seconds per agent (one live run, 40 invoices)"
    tr = ch.chart_title.text_frame.paragraphs[0].runs[0].font
    tr.size, tr.bold, tr.color.rgb, tr.name = Pt(11), True, DARK, FONT
    plot = ch.plots[0]
    plot.gap_width = 60
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = '0.0" s"', False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.color.rgb, dl.font.name = Pt(10), INK, FONT
    plot.series[0].format.fill.solid()
    plot.series[0].format.fill.fore_color.rgb = RED
    ca, va = ch.category_axis, ch.value_axis
    ca.reverse_order = True
    ca.tick_labels.font.size, ca.tick_labels.font.color.rgb, ca.tick_labels.font.name = Pt(10), INK, FONT
    ca.format.line.color.rgb = RGBColor(0xD0, 0xD4, 0xD6)
    va.visible = False
    va.has_major_gridlines = False
    va.maximum_scale = 8
    text(s, 0.45, 4.7, 4.6, 0.5, "Total 22.9 s end-to-end (111 s before tuning the model's thinking level). "
                                 "Reconciliation itself is deterministic and takes under 0.1 s.", size=10, color=MUTED)
    perf = [("12 / 12", "seeded issues detected, 0 false alarms"), ("₹2,29,350", "ITC at risk, exactly the seeded ground truth"),
            ("29 / 29", "clean invoices matched, incl. 4 with reformatted numbers"),
            ("5 / 5", "critic checks passed; AI text with invented ₹ is rejected"),
            ("100%", "same numbers in fallback mode with zero AI calls")]
    for i, (big, lbl) in enumerate(perf):
        y = 1.38 + i * 0.77
        box(s, 5.3, y, 4.25, 0.68, TINT)
        text(s, 5.42, y, 1.45, 0.68, big, size=17, bold=True, color=RED, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 6.85, y, 2.6, 0.68, lbl, size=10.5, color=INK, anchor=MSO_ANCHOR.MIDDLE)

    # 12 Future --------------------------------------------------------------------------------------
    s = S[11]
    set_heading(s, "Future development")
    cols = [("Next 3 months", ["Send via WhatsApp Business API and read vendor replies", "Live GSTR-2B + IMS through a GSP",
                               "Multi-client CA workspace with sign-in", "Pilot with 10 Indore CA firms"]),
            ("6–12 months", ["Vendor filing-behaviour score", "DRC-01C reply drafting (Rule 88D, 7 days)",
                             "Tally connector, no file uploads", "ICAI branch meetups and Tally partner resellers"]),
            ("By 2036", ["An AI compliance officer for every MSME", "TDS, e-invoicing and MCA agents",
                         "Credit-risk signal API for lenders and NBFCs", "Less blocked working capital, fewer notices"])]
    for i, (t, items) in enumerate(cols):
        x = 0.45 + i * 3.07
        dark = i == 2
        box(s, x, 1.4, 2.95, 3.0, DARK if dark else TINT)
        text(s, x + 0.18, 1.5, 2.6, 0.4, t, size=14, bold=True, color=RGBColor(0xFF, 0x8A, 0x80) if dark else RED)
        bullets(s, x + 0.18, 1.95, 2.65, 2.4, items, size=11.5, color=WHITE if dark else INK, space=7)
    text(s, 0.45, 4.55, 9.1, 0.65, [[("Prototype limits, stated plainly: ", {"bold": True, "color": DARK}),
                                     ("vendor messages are queued, not sent; IMS actions are recorded for the CA to file on the "
                                      "portal; no user sign-in yet; demo data is fictional.", {})]], size=11, color=INK)

    # 13 Links ---------------------------------------------------------------------------------------
    s = S[12]
    set_heading(s, "GitHub and demo video")
    links = [("Live prototype", LIVE), ("GitHub repository", github), ("Demo video", video)]
    for i, (k, v) in enumerate(links):
        y = 1.45 + i * 1.0
        box(s, 0.45, y, 9.1, 0.82, TINT)
        circle_num(s, 0.65, y + 0.23, i + 1)
        text(s, 1.2, y + 0.06, 2.3, 0.7, k, size=14, bold=True, color=DARK, anchor=MSO_ANCHOR.MIDDLE)
        tb = text(s, 3.4, y + 0.06, 6.0, 0.7, v, size=13, color=RED, anchor=MSO_ANCHOR.MIDDLE)
        if v.startswith("http"):
            tb.text_frame.paragraphs[0].runs[0].hyperlink.address = v
    text(s, 0.45, 4.5, 9.1, 0.6, [[("Try it: ", {"bold": True, "color": RED}),
                                   ("open the live link and click Run demo client. Five agents reconcile 40 invoices in about "
                                    "20 seconds; then open a vendor, switch English / हिंदी and click Approve.", {})]], size=11.5)

    # 14 Team ----------------------------------------------------------------------------------------
    s = S[13]
    set_heading(s, "Team, track and validation")
    box(s, 0.45, 1.4, 3.6, 2.6, DARK)
    text(s, 0.65, 1.45, 3.2, 2.5, [
        [("Team", {"color": RGBColor(0xFF, 0x8A, 0x80), "bold": True, "size": 11})],
        [("Rush_In_Last", {"bold": True, "size": 18})],
        [("Track", {"color": RGBColor(0xFF, 0x8A, 0x80), "bold": True, "size": 11})],
        [("Applied AI & Agentic Intelligence", {"bold": True, "size": 13})],
        [("Members", {"color": RGBColor(0xFF, 0x8A, 0x80), "bold": True, "size": 11})],
        [("Satti Sai Srikara Prabhas (Leader)", {"size": 13})],
        [("Deepika Chebrolu", {"size": 13})]], color=WHITE, space=3)
    box(s, 0.45, 4.15, 9.1, 1.05, RTINT)
    text(s, 0.6, 4.15, 8.8, 1.05, [[("Go-to-market: ", {"bold": True, "color": RED}),
                                    ("10 Indore CA firms, hand-held in month 1 → ICAI branch meetups → CA WhatsApp communities → "
                                     "Tally partner resellers. Primary payer: CA firms, since one sale brings in many client GSTINs.", {})]],
         size=11.5, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 4.3, 1.4, 5.25, 0.35, "Startup lens (Paul Graham's tests)", size=13, bold=True, color=DARK)
    pg = [("Urgent, narrow and deep", "real ₹ every month, a hard filing block, a 7-day DRC-01C window"),
          ("Users take a rough v1", "CAs already do this by hand in Excel"),
          ("Schlep others avoid", "vendor follow-up is still manual everywhere"),
          ("Why now", "the 2026 hard block plus agents reliable enough to act"),
          ("Growth", "one CA brings dozens of GSTINs; spreads through CA networks"),
          ("Competition", "incumbents report; we resolve and close the loop")]
    text(s, 4.3, 1.82, 5.25, 2.2, [[("✓  ", {"color": GREEN, "bold": True}), (k + ": ", {"bold": True}), (v, {})] for k, v in pg],
         size=11, space=7)

    prs.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", default="(GitHub link to be added)")
    ap.add_argument("--video", default="(demo video link to be added)")
    ap.add_argument("--out", default=str(ROOT / "deck" / "ITC_Rakshak_Build2036_Rush_In_Last.pptx"))
    a = ap.parse_args()
    print(build(a.github, a.video, pathlib.Path(a.out)))
