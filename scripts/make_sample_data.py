"""Generate the demo data: a Tally-style purchase register (40 rows) and a GSTR-2B export
seeded with 6 vendor-level problems. All businesses and GSTINs are fictional.

Run:  python scripts/make_sample_data.py
"""
from __future__ import annotations

import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rakshak.gst import gstin_checksum  # noqa: E402

OUT = ROOT / "sample_data"
BUYER_STATE = "23"  # Madhya Pradesh (Indore)


def gstin(state: str, pan: str) -> str:
    first14 = f"{state}{pan}1Z"
    return first14 + gstin_checksum(first14)


BUYER = {"name": "Shree Annapurna Traders (demo)", "gstin": gstin("23", "AAKFS4821M")}

# (key, name, state, pan)
VENDORS = [
    ("V1", "Malwa Steel Industries", "23", "AAFCM1234K"),
    ("V2", "Narmada Packaging Pvt Ltd", "23", "AACCN5678P"),
    ("V3", "Pithampur Chemicals LLP", "23", "AAJFP2468Q"),
    ("V4", "Deccan Electricals", "27", "AAGFD1357R"),
    ("V5", "Sabarmati Textiles", "24", "ABMFS9753T"),
    ("V6", "Rajdhani Office Supplies", "07", "AARFR8642U"),
    ("V7", "Ujjain Agro Foods", "23", "AABFU3141V"),
    ("V8", "Bhopal Logistics", "23", "AAKFB2718W"),
    ("V9", "Ahmedabad Polymers", "24", "AADCA1618X"),
    ("V10", "Mumbai Tools Corporation", "27", "AAECM4142Y"),
    ("V11", "Indore Printing Press", "23", "AAHFI7320Z"),
    ("V12", "Jaipur Marble House", "08", "AAIFJ5050A"),
]
V = {k: {"name": n, "gstin": gstin(s, p), "state": s} for k, n, s, p in VENDORS}

# Purchase register rows: (vendor, invoice no in books, date, taxable value, rate %)
BOOKS = [
    ("V1", "MSI/101", "03-11-2026", 84000, 18), ("V1", "MSI/108", "07-11-2026", 126500, 18),
    ("V1", "MSI/115", "15-11-2026", 59000, 18), ("V1", "MSI/122", "24-11-2026", 97250, 18),
    # V2 Narmada: vendor has NOT filed GSTR-1 -> all 4 missing from 2B
    ("V2", "NP-1182", "02-11-2026", 180000, 18), ("V2", "NP-1190", "09-11-2026", 210000, 18),
    ("V2", "NP-1203", "16-11-2026", 145000, 18), ("V2", "NP-1217", "23-11-2026", 165000, 18),
    # V3 Pithampur: invoice number typo by vendor on PC/2026/0457
    ("V3", "PC/2026/0451", "04-11-2026", 72000, 18), ("V3", "PC/2026/0457", "12-11-2026", 150000, 18),
    ("V3", "PC/2026/0463", "21-11-2026", 48500, 18),
    # V4 Deccan: vendor reported 12% instead of 18% on two invoices
    ("V4", "DE/26-27/311", "05-11-2026", 200000, 18), ("V4", "DE/26-27/322", "13-11-2026", 150000, 18),
    ("V4", "DE/26-27/335", "26-11-2026", 64000, 18),
    # V5 Sabarmati: taxable value typo 1,25,000 -> 12,500
    ("V5", "ST-4401", "06-11-2026", 125000, 18), ("V5", "ST-4415", "14-11-2026", 88000, 18),
    ("V5", "ST-4429", "25-11-2026", 41000, 18),
    ("V6", "RO/889", "03-11-2026", 22500, 18), ("V6", "RO/902", "17-11-2026", 18750, 18),
    ("V6", "RO/915", "27-11-2026", 31200, 18),
    # V7 Ujjain: late filer, 2 of 3 invoices missing
    ("V7", "UAF-0071", "08-11-2026", 85000, 18), ("V7", "UAF-0076", "18-11-2026", 70000, 18),
    ("V7", "UAF-0080", "28-11-2026", 39000, 18),
    ("V8", "BL/7731", "04-11-2026", 46000, 18), ("V8", "BL/7764", "15-11-2026", 52500, 18),
    ("V8", "BL/7790", "26-11-2026", 38000, 18),
    ("V9", "AP-2290", "02-11-2026", 112000, 18), ("V9", "AP-2311", "10-11-2026", 94500, 18),
    ("V9", "AP-2335", "19-11-2026", 76000, 18), ("V9", "AP-2358", "29-11-2026", 58800, 18),
    # V10 Mumbai Tools: invoice amended downward in GSTR-1A / B2BA without a credit note in books
    ("V10", "MTC/5512", "07-11-2026", 240000, 18), ("V10", "MTC/5530", "16-11-2026", 66000, 18),
    ("V10", "MTC/5548", "25-11-2026", 52000, 18),
    ("V11", "IPP-301", "05-11-2026", 15500, 18), ("V11", "IPP-309", "12-11-2026", 21800, 18),
    ("V11", "IPP-316", "20-11-2026", 9900, 18), ("V11", "IPP-322", "27-11-2026", 26400, 18),
    ("V12", "JMH/77", "09-11-2026", 134000, 18), ("V12", "JMH/81", "22-11-2026", 98000, 18),
    ("V12", "JMH/84", "29-11-2026", 45500, 18),
]
assert len(BOOKS) == 40, len(BOOKS)

MISSING = {"NP-1182", "NP-1190", "NP-1203", "NP-1217", "UAF-0071", "UAF-0076"}
INV_TYPO = {"PC/2026/0457": "PC/2026/0475"}
RATE_WRONG = {"DE/26-27/311": 12, "DE/26-27/322": 12}
VALUE_TYPO = {"ST-4401": 12500}
AMENDED = {"MTC/5512": 200000}
# Vendors file with their own formatting; normalisation should still match these.
REFORMAT = {"MSI/101": "MSI-101", "RO/889": "RO-0889", "AP-2290": "AP2290", "JMH/77": "JMH/077"}
# In 2B but not in books (goods not yet received / not booked)
EXTRA_2B = [("V8", "BL/7812", "29-11-2026", 41000, 18)]


def tax(vkey: str, taxable: float, rate: float) -> tuple[float, float, float]:
    t = round(taxable * rate / 100, 2)
    if V[vkey]["state"] == BUYER_STATE:
        return 0.0, round(t / 2, 2), round(t / 2, 2)
    return t, 0.0, 0.0


def main() -> None:
    OUT.mkdir(exist_ok=True)
    with open(OUT / "purchase_register.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Date", "Particulars", "Party GSTIN/UIN", "Supplier Invoice No.", "Taxable Amount",
                    "IGST", "CGST", "SGST/UTGST", "Invoice Value"])
        for vk, inv, d, tv, rate in BOOKS:
            i, c, s = tax(vk, tv, rate)
            w.writerow([d, V[vk]["name"], V[vk]["gstin"], inv, f"{tv:.2f}", f"{i:.2f}", f"{c:.2f}", f"{s:.2f}",
                        f"{tv + i + c + s:.2f}"])

    with open(OUT / "gstr2b.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["GSTIN of supplier", "Trade/Legal name", "Invoice number", "Invoice Date", "Rate (%)",
                    "Taxable Value (₹)", "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)",
                    "Amended (Y/N)", "ITC Availability"])
        for vk, inv, d, tv, rate in BOOKS + EXTRA_2B:
            if inv in MISSING:
                continue
            amended = "N"
            num = REFORMAT.get(inv, INV_TYPO.get(inv, inv))
            rate = RATE_WRONG.get(inv, rate)
            tv = VALUE_TYPO.get(inv, tv)
            if inv in AMENDED:
                tv, amended = AMENDED[inv], "Y"
            i, c, s = tax(vk, tv, rate)
            w.writerow([V[vk]["gstin"], V[vk]["name"].upper(), num, d.replace("-", "/"), rate, f"{tv:.2f}",
                        f"{i:.2f}", f"{c:.2f}", f"{s:.2f}", amended, "Yes"])

    (OUT / "buyer.txt").write_text(f"{BUYER['name']}\n{BUYER['gstin']}\n", encoding="utf-8")
    print("Buyer:", BUYER)
    print("Wrote", OUT / "purchase_register.csv", "and", OUT / "gstr2b.csv")


if __name__ == "__main__":
    main()
