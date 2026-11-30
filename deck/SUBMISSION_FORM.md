# BUILD 2036 submission form: ITC Rakshak (team Rush_In_Last)

## Challenges
Applied AI & Agentic Intelligence

## Prototype Brief
ITC Rakshak is a 5-agent AI system on Google Cloud that protects GST Input Tax Credit for Indian MSMEs and CA firms. From April 2026, GSTR-3B is hard-blocked when claimed ITC exceeds GSTR-2B, so a supplier's late filing or typo locks up the buyer's cash. Existing tools report mismatches; our agents resolve them. Intake (Gemini) reads messy Tally/Excel/GSTR-2B files; Reconciliation matches invoices exactly, then fuzzily; Risk & Rules prices the ₹ at risk, the deadline and the IMS action per invoice; Follow-up drafts one WhatsApp/email per vendor in Hindi or English; a Supervisor/Critic re-checks every total in code and flags items for the CA. Nothing is sent without the CA's Approve, and every step is audited. Code does the maths, the LLM does the judgement. On our 40-invoice demo client it found all 12 seeded issues (₹2,29,350 at risk across 6 vendors) with 0 false alarms, in 23 seconds live on Cloud Run.

## What is the tech stack being used in your solution?
Vertex AI Gemini 3.5 Flash (Gemini 3.8 Flash for ambiguous matches) via the google-genai Python SDK with JSON-schema structured outputs; Python 3.12 multi-agent supervisor pattern (5 agents, deterministic code for every ₹ figure, AI-free fallback mode); Flask + Gunicorn API streaming a live agent trace; HTML/CSS/JavaScript dashboard with Hindi (Devanagari) support; Google Cloud Run (asia-south1 Mumbai) built with Cloud Build and Artifact Registry; Firestore for jobs, results and the audit trail; Cloud Storage for uploaded files; Cloud Scheduler for the monthly run on the 14th (OIDC-verified); least-privilege IAM service account with Application Default Credentials and no key files.

## GitHub Public Repository Link
https://github.com/prabii/itc-rakshak

## Demo Video Link
(record and upload, then paste here)

## Deployed Link
https://itc-rakshak-809926629387.asia-south1.run.app

## Solution Deck
deck/ITC_Rakshak_Build2036_Rush_In_Last.pdf

## 2-minute demo video script
Record with Windows: press Win+Alt+R (Xbox Game Bar) or use Clipchamp's screen recorder. Upload to YouTube as Unlisted, or to Google Drive with "Anyone with the link" access.

1. (0:00–0:20) Problem. "This MSME has 40 purchase invoices. Six vendors made mistakes. From April 2026 the GST portal blocks GSTR-3B when our ITC claim exceeds GSTR-2B, so this blocks real cash."
2. (0:20–0:30) Open the live link and click **Run demo client**.
3. (0:30–1:00) Agent trace. "Five agents: Intake uses Gemini to map messy Tally columns, Reconciliation matches 29 invoices and finds a typo by fuzzy matching, Risk prices each problem, Follow-up drafts vendor messages, and the Supervisor re-checks every total in code: 5 of 5 checks passed."
4. (1:00–1:20) KPI cards and table. "₹2.29 lakh at risk across 6 vendors, 20 days to GSTR-3B, and the suggested IMS action for every invoice."
5. (1:20–1:45) Vendor follow-ups. Open Narmada Packaging and show the Hindi WhatsApp draft with the exact invoice list. Switch to English, then back. Click **Approve & queue message**, then show the new line in the audit trail.
6. (1:45–2:00) Close. "Code does the maths, the LLM does the judgement, and the CA approves. Others report mismatches. ITC Rakshak resolves them."
