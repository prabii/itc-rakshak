"""ITC Rakshak web app: dashboard + API + supervisor orchestration, one Cloud Run service."""
from __future__ import annotations

import collections
import functools
import json
import logging
import os
import pathlib
import threading
import time

from flask import Flask, Response, abort, g, jsonify, request, send_from_directory

from . import gemini
from .agents import followup
from .agents.supervisor import now, run_pipeline
from .store import make_store, save_upload

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
log = logging.getLogger("rakshak")

ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data"
STATIC = ROOT / "static"

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB per request
store = make_store()


def _buyer() -> dict:
    lines = (SAMPLE / "buyer.txt").read_text(encoding="utf-8").splitlines()
    return {"name": lines[0], "gstin": lines[1]}


# ---- abuse guard: the demo URL is public and every run costs Gemini calls -----------------------
_hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)
_lock = threading.Lock()
RUNS_PER_IP_PER_HOUR = int(os.getenv("RUNS_PER_IP_PER_HOUR", "20"))
CALLS_PER_IP_PER_HOUR = int(os.getenv("AI_CALLS_PER_IP_PER_HOUR", "60"))


def _client_ip() -> str:
    # On Cloud Run the Google front end appends the real client IP as the LAST X-Forwarded-For entry;
    # earlier entries can be forged by the caller.
    xff = request.headers.get("X-Forwarded-For", "")
    return xff.split(",")[-1].strip() if xff else (request.remote_addr or "?")


def _limited(bucket: str, limit: int) -> bool:
    key, t = f"{bucket}:{_client_ip()}", time.time()
    with _lock:
        q = _hits[key]
        while q and q[0] < t - 3600:
            q.popleft()
        if len(q) >= limit:
            return True
        q.append(t)
        return False


# ---- auth: Firebase ID tokens (Google or email sign-in), verified on every protected call ---------
FIREBASE_PROJECT = os.getenv("FIREBASE_PROJECT") or os.getenv("GOOGLE_CLOUD_PROJECT") or "itc-rakshak"
_greq = None


def _verify(token: str) -> dict:
    global _greq
    from google.auth.transport import requests as gar
    from google.oauth2 import id_token

    _greq = _greq or gar.Request()
    return id_token.verify_firebase_token(token, _greq, audience=FIREBASE_PROJECT)


def require_user(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not token:
            return jsonify(error="Sign in first."), 401
        try:
            claims = _verify(token)
        except Exception:
            claims = None
        if not claims:
            return jsonify(error="Your session expired. Sign in again."), 401
        email = claims.get("email", "")
        g.user = {"uid": claims.get("user_id") or claims["sub"], "email": email,
                  "name": claims.get("name") or email.split("@")[0] or "CA"}
        return fn(*args, **kwargs)
    return wrapper


def _owned(job_id: str) -> dict:
    job = store.get(job_id)
    if not job or job.get("owner") not in (g.user["uid"], None):
        abort(404)
    return job


def _actor() -> str:
    return f"CA {g.user['email'] or g.user['name']}"


# ---- pages --------------------------------------------------------------------------------------
@app.get("/")
def index():
    return send_from_directory(STATIC, "landing.html")


@app.get("/login")
def login_page():
    return send_from_directory(STATIC, "login.html")


@app.get("/app")
def app_page():
    return send_from_directory(STATIC, "app.html")


@app.get("/static/<path:name>")
def static_files(name):
    return send_from_directory(STATIC, name)


@app.get("/sample/<name>")
def sample(name):
    if name not in ("purchase_register.csv", "gstr2b.csv"):
        abort(404)
    return send_from_directory(SAMPLE, name, as_attachment=True)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    return {"gemini": gemini.enabled(), "model": gemini.model_name(), "buyer": _buyer(),
            "store": os.getenv("STORE", "memory"), "project": os.getenv("GOOGLE_CLOUD_PROJECT", "")}


# ---- run ----------------------------------------------------------------------------------------
def _stream(files: dict, trigger: str, user: dict):
    def gen():
        job = None
        for ev in run_pipeline(files, _buyer(), trigger):
            if ev.get("type") in ("result", "error"):
                job = ev["job"]
                job["owner"], job["owner_email"] = user["uid"], user["email"]
                job["audit"].insert(1, {"t": job["created_at"], "actor": f"CA {user['email'] or user['name']}",
                                         "action": "run_requested", "detail": f"Signed in as {user['name']}"})
                try:
                    for kind, (name, data) in files.items():
                        uri = save_upload(job["id"], kind, name, data)
                        if uri:
                            job.setdefault("stored_files", {})[kind] = uri
                    store.save(job)
                except Exception as e:  # storage problems must not hide the result from the user
                    log.exception("store failed")
                    job.setdefault("warnings", []).append(f"Could not save job: {type(e).__name__}")
                yield json.dumps({"type": ev["type"], "job": job}, ensure_ascii=False) + "\n"
            else:
                yield json.dumps(ev, ensure_ascii=False) + "\n"

    return Response(gen(), mimetype="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@app.post("/api/run")
@require_user
def run():
    if _limited("run", RUNS_PER_IP_PER_HOUR) or _limited("run-user-" + g.user["uid"], RUNS_PER_IP_PER_HOUR):
        return jsonify(error="Too many runs from your network; try again later."), 429
    if request.form.get("use_sample") == "1":
        files = {"books": ("purchase_register.csv", (SAMPLE / "purchase_register.csv").read_bytes()),
                 "gstr2b": ("gstr2b.csv", (SAMPLE / "gstr2b.csv").read_bytes())}
    else:
        files = {}
        for kind in ("books", "gstr2b"):
            f = request.files.get(kind)
            if not f or not f.filename:
                return jsonify(error=f"Missing file: {kind}"), 400
            if not f.filename.lower().endswith((".csv", ".xlsx", ".json")):
                return jsonify(error=f"{f.filename}: use CSV, XLSX or GSTR-2B JSON"), 400
            files[kind] = (f.filename, f.read())
    return _stream(files, "upload" if request.form.get("use_sample") != "1" else "sample", dict(g.user))


@app.get("/api/jobs")
@require_user
def jobs():
    mine = [j for j in store.recent(50) if j.get("owner") == g.user["uid"]][:10]
    return jsonify([{"id": j["id"], "created_at": j["created_at"], "trigger": j.get("trigger"),
                     "totals": j.get("totals"), "mode": j.get("mode")} for j in mine])


@app.get("/api/jobs/<job_id>")
@require_user
def job(job_id):
    return jsonify(_owned(job_id))


def _vendor(job, gstin):
    v = next((v for v in job.get("vendors", []) if v["gstin"] == gstin), None)
    return v or abort(404)


@app.post("/api/jobs/<job_id>/vendors/<gstin>/approve")
@require_user
def approve_vendor(job_id, gstin):
    job = _owned(job_id)
    v = _vendor(job, gstin)
    body = request.get_json(silent=True) or {}
    if body.get("whatsapp"):
        v["draft"]["whatsapp"] = str(body["whatsapp"])[:4000]
        v["draft"]["edited_by_ca"] = True
    v["status"], v["approved_at"] = "approved", now()
    job["audit"].append({"t": now(), "actor": _actor(), "action": "vendor_message_approved",
                         "detail": f"{v['vendor_name']} ({gstin}): {len(v['invoice_ids'])} invoices, "
                                   f"language={v['draft']['language']}. Queued for WhatsApp/email "
                                   f"(prototype: not actually sent)."})
    store.save(job)
    return jsonify(vendor=v, audit=job["audit"])


@app.post("/api/jobs/<job_id>/vendors/<gstin>/redraft")
@require_user
def redraft(job_id, gstin):
    if _limited("ai", CALLS_PER_IP_PER_HOUR):
        return jsonify(error="Too many AI requests; try again later."), 429
    job = _owned(job_id)
    v = _vendor(job, gstin)
    lang = (request.get_json(silent=True) or {}).get("lang", "en")
    if lang not in ("en", "hi"):
        abort(400)
    issues = {i["id"]: i for i in job["issues"]}
    v["draft"] = followup.redraft({**v, "items": [issues[x] for x in v["invoice_ids"]]}, lang,
                                  job["buyer"]["name"], job["deadlines"])
    v["language"] = lang
    job["audit"].append({"t": now(), "actor": _actor(), "action": "draft_regenerated",
                         "detail": f"{v['vendor_name']}: language={lang}, by {v['draft']['drafted_by']}"})
    store.save(job)
    return jsonify(vendor=v, audit=job["audit"])


@app.post("/api/jobs/<job_id>/ims/approve")
@require_user
def approve_ims(job_id):
    job = _owned(job_id)
    counts = collections.Counter()
    for i in job["issues"]:
        if i["ims_action"] in ("Accept", "Reject", "Pending") and not i.get("ims_approved"):
            i["ims_approved"] = now()
            counts[i["ims_action"]] += 1
    job["audit"].append({"t": now(), "actor": _actor(), "action": "ims_actions_approved",
                         "detail": ", ".join(f"{k} {v}" for k, v in counts.items()) +
                                   " (prototype: recorded here; file them on the GST portal / via your GSP)"})
    store.save(job)
    return jsonify(issues=job["issues"], audit=job["audit"])


# ---- Cloud Scheduler: monthly run on the 14th ----------------------------------------------------
@app.post("/tasks/monthly-run")
def monthly_run():
    from google.auth.transport import requests as gar
    from google.oauth2 import id_token

    expected = os.getenv("SCHEDULER_SA")
    token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not expected or not token:
        abort(403)
    try:
        claims = id_token.verify_oauth2_token(token, gar.Request(), audience=os.getenv("SERVICE_URL"))
    except ValueError:
        abort(403)
    if claims.get("email") != expected or not claims.get("email_verified"):
        abort(403)
    # Prototype: re-runs the demo client's files. Production: loop over each client GSTIN's latest uploads.
    files = {"books": ("purchase_register.csv", (SAMPLE / "purchase_register.csv").read_bytes()),
             "gstr2b": ("gstr2b.csv", (SAMPLE / "gstr2b.csv").read_bytes())}
    job = None
    for ev in run_pipeline(files, _buyer(), "scheduler"):
        if ev.get("type") in ("result", "error"):
            job = ev["job"]
    store.save(job)
    return {"job": job["id"], "at_risk": job.get("totals", {}).get("at_risk")}
