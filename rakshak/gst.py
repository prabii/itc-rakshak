"""Deterministic GST helpers. All money maths in ITC Rakshak lives in code, never in the LLM."""
from __future__ import annotations

import datetime as dt
import re

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

STATE_CODES = {
    "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
    "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
    "10": "Bihar", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh",
    "23": "Madhya Pradesh", "24": "Gujarat", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "32": "Kerala", "33": "Tamil Nadu", "36": "Telangana", "37": "Andhra Pradesh",
}
# States where a Hindi follow-up is the sensible default.
HINDI_STATES = {"02", "04", "05", "06", "07", "08", "09", "10", "20", "22", "23"}


def gstin_checksum(first14: str) -> str:
    """GSTIN check character (mod-36 Luhn variant used by GSTN)."""
    total = 0
    for i, ch in enumerate(first14):
        v = _GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def normalise_gstin(raw) -> str:
    return re.sub(r"[^0-9A-Z]", "", str(raw or "").upper())


def gstin_is_valid(gstin: str) -> bool:
    return bool(_GSTIN_RE.match(gstin)) and gstin_checksum(gstin[:14]) == gstin[14]


def gstin_state(gstin: str) -> str:
    return STATE_CODES.get(gstin[:2], "Unknown state")


def default_language(gstin: str) -> str:
    return "hi" if gstin[:2] in HINDI_STATES else "en"


def invoice_key(raw) -> str:
    """Matching key for an invoice number: upper-case, no separators, no leading zeros per number run."""
    s = re.sub(r"[^0-9A-Z]", "", str(raw or "").upper())
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", s)


def to_amount(raw) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return round(float(raw), 2)
    s = str(raw).strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if s in ("", "-"):
        return 0.0
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return 0.0
    return round(-v if neg else v, 2)


_DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d.%m.%Y", "%d/%m/%y")


def to_date(raw) -> str:
    """Return ISO date string, or '' if unparseable."""
    if isinstance(raw, (dt.date, dt.datetime)):
        return raw.strftime("%Y-%m-%d")
    s = str(raw or "").strip()
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def inr(amount: float) -> str:
    """Indian digit grouping: 229350 -> ₹2,29,350."""
    neg = amount < 0
    n = f"{abs(amount):.0f}"
    if len(n) > 3:
        head, tail = n[:-3], n[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        n = f"{head},{tail}"
    return ("-₹" if neg else "₹") + n


def filing_deadlines(period: str, today: dt.date | None = None) -> dict:
    """period = 'YYYY-MM' tax period. GSTR-2B is generated on the 14th of the next month, GSTR-3B is due on the 20th."""
    today = today or dt.date.today()
    y, m = map(int, period.split("-"))
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    gstr2b = dt.date(ny, nm, 14)
    gstr3b = dt.date(ny, nm, 20)
    return {
        "period": period,
        "period_label": dt.date(y, m, 1).strftime("%b %Y"),
        "gstr2b_date": gstr2b.isoformat(),
        "gstr3b_due": gstr3b.isoformat(),
        "days_to_3b": (gstr3b - today).days,
        "drc01c_reply_days": 7,  # Rule 88D: reply to DRC-01C within 7 days
    }
