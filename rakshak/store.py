"""Job state: Firestore when STORE=firestore (Cloud Run), in-memory otherwise. Uploads: Cloud Storage if
UPLOAD_BUCKET is set. Only the server touches either; nothing is exposed to browsers directly."""
from __future__ import annotations

import os
import threading


class MemoryStore:
    def __init__(self):
        self._jobs, self._lock = {}, threading.Lock()

    def save(self, job):
        with self._lock:
            self._jobs[job["id"]] = job

    def get(self, job_id):
        return self._jobs.get(job_id)

    def recent(self, n=10):
        return sorted(self._jobs.values(), key=lambda j: j["created_at"], reverse=True)[:n]


class FirestoreStore:
    def __init__(self):
        from google.cloud import firestore

        self._col = firestore.Client(project=os.environ["GOOGLE_CLOUD_PROJECT"]).collection("jobs")

    def save(self, job):
        self._col.document(job["id"]).set(job)

    def get(self, job_id):
        doc = self._col.document(job_id).get()
        return doc.to_dict() if doc.exists else None

    def recent(self, n=10):
        from google.cloud import firestore

        q = self._col.order_by("created_at", direction=firestore.Query.DESCENDING).limit(n)
        return [d.to_dict() for d in q.stream()]


def make_store():
    return FirestoreStore() if os.getenv("STORE") == "firestore" else MemoryStore()


def save_upload(job_id: str, kind: str, name: str, data: bytes) -> str | None:
    bucket = os.getenv("UPLOAD_BUCKET")
    if not bucket:
        return None
    from google.cloud import storage

    safe = "".join(c for c in name if c.isalnum() or c in "._-")[:80] or "file"
    blob = storage.Client(project=os.environ["GOOGLE_CLOUD_PROJECT"]).bucket(bucket).blob(f"uploads/{job_id}/{kind}-{safe}")
    blob.upload_from_string(data)
    return f"gs://{bucket}/{blob.name}"
