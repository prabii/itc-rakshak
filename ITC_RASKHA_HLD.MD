# ITC Rakshak
### Multi-agent AI that protects GST Input Tax Credit for Indian MSMEs
**BUILD 2036 · Track: Applied AI & Agentic Intelligence · Solo · Built on Google Cloud (Vertex AI Gemini + Cloud Run)**

---

## 1. One-liner
> Existing GST tools *report* mismatches. ITC Rakshak's agents *resolve* them: they reconcile, explain, price the risk, chase the vendor in Hindi/English on WhatsApp, and wait for the CA's approval before acting.

---

## 2. Problem
- From 1 April 2026 (per practitioner sources), the Invoice Management System (IMS) is mandatory and GSTR-3B is **hard-blocked** if claimed ITC exceeds GSTR-2B ("Zero-Mismatch").
- When a **supplier** files late, makes a typo, or uses the wrong rate, the **buyer** loses the credit, which locks up working capital.
- If 3B ITC exceeds 2B, the portal issues **DRC-01C**, which must be answered within **7 days** (Rule 88D).
- Every month, CA firms reconcile by hand in Excel between the 14th (GSTR-2B generated) and the 20th (3B due), then chase dozens of vendors by phone or WhatsApp.

**Who feels it:** CA firms (each handles 20–200 clients) and MSME accountants.

---

## 3. Solution: 5 cooperating agents
| # | Agent | What it does | LLM or code |
|---|---|---|---|
| 1 | **Intake Agent** | Reads messy Tally/Excel/CSV + GSTR-2B JSON, maps columns, normalises GSTIN/invoice numbers | Gemini (structured JSON) |
| 2 | **Reconciliation Agent** | Matches on GSTIN + invoice no + value (with tolerance), then fuzzy-matches the leftovers | Deterministic code + Gemini for ambiguous cases |
| 3 | **Risk & Rules Agent** | Classifies cause (vendor not filed / typo / rate / amendment), ₹ at risk, deadline, suggested IMS action (Accept / Reject / Pending) | Gemini + rules |
| 4 | **Vendor Follow-up Agent** | One consolidated WhatsApp/email per vendor in Hindi or English, listing exact invoices to fix | Gemini |
| 5 | **Supervisor / Critic Agent** | Checks totals add up, flags high-risk items for a human, writes the audit trail | Gemini + code checks |

**Human in the loop:** nothing goes to a vendor and no IMS action is taken without the CA clicking **Approve**.

**Design principle:** *Code does the maths, the LLM does the judgement*, so the numbers are always exact.

---

## 4. High-Level Design (HLD)

```
                ┌───────────────────┐   ┌──────────────────────┐   ┌────────────────────┐
                │  CA / MSME user   │   │  Input files         │   │  Cloud Scheduler   │
                │  (Web dashboard)  │   │  Purchase reg + 2B   │   │  Runs on 14th/month│
                └─────────┬─────────┘   └──────────┬───────────┘   └─────────┬──────────┘
                          └────────────────────────┼─────────────────────────┘
                                                   ▼
┌─────────────────────────────── Cloud Run · ITC Rakshak service ──────────────────────────────┐
│                                                                                              │
│   ┌──────────────────────────────────────────────────────────────────────────────────────┐   │
│   │            Web UI  +  API (Flask/FastAPI)  +  Supervisor Orchestrator                │   │
│   └──────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                                                              │
│   ┌─────────────────┐       ┌─────────────────────┐       ┌───────────────────────┐          │
│   │ 1. Intake Agent │ ────▶ │ 2. Reconciliation   │ ────▶ │ 3. Risk & Rules Agent │          │
│   │ parse + map     │       │ rules + fuzzy match │       │ cause · ₹ · deadline  │          │
│   └─────────────────┘       └─────────────────────┘       └───────────┬───────────┘          │
│                                                                       ▼                      │
│                 ┌──────────────────────────┐        ┌────────────────────────────┐           │
│                 │ 4. Vendor Follow-up      │ ─────▶ │ 5. Supervisor / Critic     │           │
│                 │ Hindi/English drafts     │        │ checks + audit trail       │           │
│                 └──────────────────────────┘        └─────────────┬──────────────┘           │
│                                                                   ▼                          │
│   ┌──────────────────────────────────────────────────────────────────────────────────────┐   │
│   │      HUMAN-IN-THE-LOOP: CA approval queue  ·  ₹-at-risk dashboard  ·  audit log      │   │
│   └──────────────────────────────────────────────────────────────────────────────────────┘   │
└───────────────┬──────────────────────┬──────────────────────┬──────────────────────┬────────┘
                ▼                      ▼                      ▼                      ▼
     ┌────────────────────┐ ┌────────────────────┐ ┌────────────────────┐ ┌────────────────────┐
     │ Vertex AI Gemini   │ │ Firestore          │ │ Cloud Storage      │ │ WhatsApp / Email   │
     │ reasoning + JSON   │ │ ledger + state     │ │ uploaded files     │ │ vendor follow-ups  │
     └────────────────────┘ └────────────────────┘ └────────────────────┘ └────────────────────┘
```

### Data flow
1. User uploads purchase register + GSTR-2B (or Cloud Scheduler triggers on the 14th).
2. Files are stored in Cloud Storage, and a job record is created in Firestore.
3. The Supervisor runs agents 1 → 5 in sequence and shows each step in a live trace in the UI.
4. Results (matched / mismatched / ₹ at risk / drafts) are written to Firestore.
5. The CA reviews and approves, then messages go out and the actions are logged.

### Tech stack
| Layer | Choice |
|---|---|
| LLM | Vertex AI **Gemini 2.5 Flash** (Pro for hard cases), JSON-mode outputs |
| Agent orchestration | Python supervisor pattern (Google ADK optional) |
| Backend + UI | Flask/FastAPI + HTML/JS on **Cloud Run** |
| State | **Firestore** |
| Files | **Cloud Storage** |
| Scheduling | **Cloud Scheduler** (monthly on the 14th) |
| Messaging | WhatsApp Business API / email (drafts only in prototype) |
| Security | Service-account IAM, PII stays in the user's GCP project |

---

## 5. Validation: Paul Graham startup lens
| PG test | Verdict | Why |
|---|---|---|
| **Do people want it urgently?** ("narrow and deep") | ✅ | Real ₹ every month, a hard filing block, a 7-day DRC-01C window |
| **Will someone use a crappy v1?** | ✅ | CAs already do this by hand in Excel; even drafting the vendor chasers saves hours |
| **Schlep blindness** | ✅ | GST compliance is a classic schlep, and the follow-up is still manual |
| **Why now / "live in the future"** | ✅ | The 2026 hard-block rule plus agents that are now reliable enough to act |
| **Growth path** | ✅ | One CA brings dozens of client GSTINs, so it spreads through CA networks |
| **Do things that don't scale** | ✅ | Hand-hold 10 Indore CA firms for the first month, then automate |
| **Competition** | ⚠️ | ClearTax / Tally / GimBooks do matching. **Wedge:** they report, we *resolve* (agentic follow-up + closed loop) |
| **Founder–problem fit** | ❓ | Add your personal link (family business / CA exposure) in the pitch |

*(Why not a civic-grievance idea? Graham warns against slow-moving government buyers, and there the user isn't the payer. ITC Rakshak has a clear payer and a monthly pain.)*

---

## 6. Business model: who pays
**Primary payer: CA firms** (one sale brings in many clients).

| Segment | Price (proposed, to validate) | Value |
|---|---|---|
| CA firms | ₹199–₹499 per client GSTIN / month (50 clients ≈ ₹10–25k/month) | Replaces 1–2 junior staff on recon + chasing; CA can resell as "ITC protection" |
| Mid-size MSMEs | ₹1,000–₹3,000 / month flat | One blocked ₹50k ITC costs more than a year's subscription |
| Success-fee option | 2–5% of ITC recovered | Customer pays only when value is delivered, so it's an easy first sale |
| Lenders / NBFCs / invoice-discounting (later) | Per-API / per-report | Vendor filing behaviour = credit-risk signal |

**Unit economics:** Gemini Flash costs paise to a few ₹ per GSTIN per month, and Cloud Run costs little at small scale, so gross margin is high.

**Go-to-market:** 10 Indore CA firms → ICAI branch meetups → CA WhatsApp communities → Tally partner resellers.

---

## 7. Impact by 2036
- Working capital unlocked for MSMEs, since blocked ITC is cash they can't use.
- Fewer DRC-01C notices and less litigation.
- Expands beyond GST into autonomous compliance agents for TDS, e-invoicing and MCA filings, so every Indian MSME gets an AI compliance officer.

---

## 8. 2-minute demo script
1. **Problem (20s):** "This business has 40 purchase invoices. 6 vendors messed up. The portal will block ₹2.3L of credit."
2. **Upload (10s):** Sample purchase register + GSTR-2B (pre-loaded).
3. **Agent trace (40s):** Watch Intake → Reconcile → Risk → Follow-up → Supervisor run live.
4. **Dashboard (20s):** "₹2.3L at risk · 6 vendors · 5 days to deadline", with IMS action per invoice.
5. **Action (20s):** Open a vendor and show the Hindi WhatsApp draft, then the CA clicks **Approve**, which is logged in the audit trail.
6. **Close (10s):** "Others report mismatches. ITC Rakshak resolves them."

---

## 9. Prototype scope (what to build tonight)
- [ ] Flask app on Cloud Run with a single-page dashboard
- [ ] Sample data: `purchase_register.csv` (40 rows) + `gstr2b.csv` (seeded with 6 vendor-level mismatches)
- [ ] 5 agents as Python functions; Gemini via Vertex AI (`google-genai`, `vertexai=True`)
- [ ] Live agent-trace panel + ₹-at-risk cards + approval button
- [ ] **Demo-safe fallback mode** (cached outputs) in case the API fails on stage

### Deploy
```bash
gcloud services enable run.googleapis.com aiplatform.googleapis.com cloudbuild.googleapis.com
gcloud run deploy itc-rakshak --source . --region asia-south1 \
  --allow-unauthenticated --set-env-vars GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project),GOOGLE_CLOUD_LOCATION=us-central1
```

---

## 10. Risks & mitigations
| Risk | Mitigation |
|---|---|
| LLM gets numbers wrong | All arithmetic in deterministic code; LLM only classifies/explains; Supervisor cross-checks totals |
| Data privacy (financial data) | Runs in the customer's own GCP project; IAM; no training on customer data |
| GST portal has no public API for small players | Start with file upload (download from the portal); later integrate via GSPs (GST Suvidha Providers) |
| Incumbents copy | Speed + CA distribution + closed-loop vendor resolution data |

---

## Sources
- TaxGuru: IMS mandatory from 1 Apr 2026, Zero-Mismatch hard block (taxguru.in)
- Tally Solutions: DRC-01C, Rule 88D 7-day response (tallysolutions.com/gst)
- GimBooks: buyer bears impact of supplier default (gimbooks.com/blog)
- DMI Finance / GSTN advisory: IMS actions before GSTR-2B on the 14th (dmifinance.in, mahagst.gov.in)
- Paul Graham essays: *How to Get Startup Ideas*, *Schlep Blindness*, *Do Things That Don't Scale* (paulgraham.com)