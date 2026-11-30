# ITC Rakshak

**Multi-agent AI that protects GST Input Tax Credit for Indian MSMEs.** BUILD 2036 · Track: Applied AI & Agentic Intelligence · Team **Rush_In_Last**

Existing GST tools *report* GSTR-2B mismatches. ITC Rakshak's agents *resolve* them: they reconcile, explain, price the risk, draft the vendor follow-up in Hindi or English, and wait for the CA's approval before anything happens.

**Live prototype:** https://itc-rakshak-809926629387.asia-south1.run.app (click **Run demo client**)

![Agent trace and KPIs](docs/screenshots/01_trace_kpis.png)

## Why it matters
- From 1 April 2026 the Invoice Management System (IMS) is mandatory, and GSTR-3B is hard-blocked when claimed ITC exceeds GSTR-2B.
- When a supplier files late, mistypes an invoice number or uses the wrong rate, the **buyer** loses the credit and working capital is locked up.
- CA firms reconcile by hand between the 14th (GSTR-2B generated) and the 20th (GSTR-3B due), then chase vendors by phone.

## The five agents
| # | Agent | Does | Uses |
|---|---|---|---|
| 1 | Intake | Reads Tally/Excel/CSV and GSTR-2B (CSV or portal JSON), maps columns, normalises GSTINs and invoice numbers, validates GSTIN checksums | Gemini (JSON schema) + code |
| 2 | Reconciliation | Exact match on GSTIN + invoice no with tolerance, then fuzzy match within the GSTIN; ambiguous ties go to Gemini | Code + Gemini |
| 3 | Risk & Rules | Cause, ₹ at risk, severity, GSTR-3B deadline, suggested IMS action (Accept / Reject / Pending) | Rules + Gemini |
| 4 | Vendor Follow-up | One WhatsApp + email per vendor, Hindi or English; the invoice list and amounts are inserted by code | Gemini + code |
| 5 | Supervisor / Critic | 5 arithmetic checks, rejects AI text containing ₹ amounts code did not compute, flags items for the CA, writes the audit trail | Code + Gemini |

**Design rule: code does the maths, the LLM does the judgement.** If Vertex AI is unreachable, every agent falls back to deterministic output, so the same numbers come out with zero AI calls (`DEMO_MODE=1`).

**Human in the loop:** nothing is sent to a vendor and no IMS action is recorded until the CA clicks Approve. In this prototype, approved messages are queued, not sent.

## Measured on the demo client (40 invoices, 12 vendors, 6 seeded problems)
- 12/12 seeded issues found, 0 false alarms; ₹2,29,350 ITC at risk, exactly the seeded ground truth
- 29/29 clean invoices matched, including 4 whose invoice numbers the vendor formatted differently
- 22.9 s end to end on Cloud Run (5 Gemini calls, about 5.1k input + 3.4k output tokens)

## Architecture
```
Browser / Cloud Scheduler (14th, OIDC) ──▶ Cloud Run: Flask API + UI + Supervisor ──▶ agents 1→5
                                                │
          ┌──────────────────┬──────────────────┼────────────────────┐
     Vertex AI Gemini      Firestore         Cloud Storage       WhatsApp / email
     (JSON outputs)     (jobs + audit)      (uploaded files)    (drafts in prototype)
```
- Google Cloud project `itc-rakshak`, region `asia-south1` (Mumbai) for Cloud Run, Firestore and Storage
- Runs as service account `itc-rakshak-run` with only `datastore.user`, `aiplatform.user`, `logging.logWriter` and object access to its bucket. No key files anywhere.
- Prompt and response text is never logged; only model, token counts and latency.

## Run locally
```bash
gcloud auth application-default login          # once; no key files
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # (bin/ on macOS/Linux)
cp .env.example .env                           # optional; or set the variables in your shell
GOOGLE_CLOUD_PROJECT=itc-rakshak GOOGLE_CLOUD_LOCATION=global .venv/Scripts/python -m flask --app rakshak.app run --port 8080
```
Open http://localhost:8080. Without a Google Cloud project (or with `DEMO_MODE=1`) it runs in fallback mode.

Regenerate the demo data: `python scripts/make_sample_data.py` (all businesses and GSTINs are fictional).

## Deploy
```bash
gcloud run deploy itc-rakshak --source . --region asia-south1 --allow-unauthenticated \
  --service-account itc-rakshak-run@itc-rakshak.iam.gserviceaccount.com \
  --set-env-vars GOOGLE_CLOUD_PROJECT=itc-rakshak,GOOGLE_CLOUD_LOCATION=global,GEMINI_MODEL=gemini-3.5-flash,STORE=firestore,UPLOAD_BUCKET=itc-rakshak-uploads \
  --min-instances 0 --max-instances 3 --memory 512Mi --timeout 300
```

## Repository map
| Path | What |
|---|---|
| `rakshak/agents/` | The five agents and the supervisor/orchestrator |
| `rakshak/gemini.py` | Vertex AI client: JSON-schema outputs, retries, schema check, usage log |
| `rakshak/gst.py` | GSTIN checksum, invoice-number normalisation, filing deadlines, ₹ formatting |
| `rakshak/app.py` | Flask API: streaming run, approvals, redraft, scheduler endpoint |
| `static/` | Dashboard (HTML/CSS/JS) |
| `sample_data/`, `scripts/` | Demo data and its generator |
| `deck/` | Script that fills the BUILD 2036 submission template |
| `ITC_RASKHA_HLD.MD` | Original high-level design |

## Prototype limits
Vendor messages are queued, not sent (WhatsApp Business API is next). IMS actions are recorded for the CA to file on the portal or through a GSP. There is no user sign-in yet, and the demo data is fictional.

## Team
Satti Sai Srikara Prabhas (Leader) · Deepika Chebrolu
