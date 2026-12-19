"""The reel job queue (migration 028). A job moves: awaiting_upload → queued → running → done | failed, with an
optional spelling check: running → awaiting_review → (corrections, or 10 minutes) → queued → running → done.
A worker that dies mid-job is noticed (running for longer than STALE) and the job is tried again, at most
MAX_ATTEMPTS times. Errors stored here are short messages safe to show the counsellor; no identifiers, no text."""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

MAX_ATTEMPTS = 3
STALE = timedelta(minutes=30)
RETENTION = timedelta(hours=24)        # owner: files live at most 24 hours (or until "Done")
REVIEW_TIMEOUT = timedelta(minutes=10)  # the spelling check continues by itself after this
COLS = ("id, clinician_id, status, mode, options, source_key, step, attempts, error, report, outputs, "
        "created_at, updated_at, expires_at")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_source_key(cid, job_id) -> str:
    return f"reels/{cid}/{job_id}/source"


class MemoryJobs:
    """For tests and local runs."""

    def __init__(self):
        self._rows: dict[str, dict] = {}
        self._lock = threading.Lock()

    def create(self, cid, mode: str, options: dict) -> dict:
        jid = str(uuid.uuid4())
        now = _now()
        row = {"id": jid, "clinician_id": str(cid), "status": "awaiting_upload", "mode": mode,
               "options": dict(options), "source_key": new_source_key(cid, jid), "step": None, "attempts": 0,
               "error": None, "report": None, "outputs": None, "claimed_at": None, "created_at": now,
               "updated_at": now, "expires_at": now + RETENTION}
        with self._lock:
            self._rows[jid] = row
        return dict(row)

    def get(self, jid, cid=None) -> dict | None:
        with self._lock:
            r = self._rows.get(str(jid))
            return dict(r) if r and (cid is None or r["clinician_id"] == str(cid)) else None

    def mine(self, cid, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = [dict(r) for r in self._rows.values() if r["clinician_id"] == str(cid)]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)[:limit]

    def queue(self, jid, cid, extra: dict | None = None) -> bool:
        with self._lock:
            r = self._rows.get(str(jid))
            if not r or r["clinician_id"] != str(cid) or r["status"] != "awaiting_upload":
                return False
            r.update(status="queued", updated_at=_now(), options={**r["options"], **(extra or {})})
            return True

    def claim(self) -> dict | None:
        now = _now()
        with self._lock:
            ready = [r for r in self._rows.values()
                     if r["attempts"] < MAX_ATTEMPTS and (r["status"] == "queued" or (
                         r["status"] == "running" and r["claimed_at"] and now - r["claimed_at"] > STALE))
                     or (r["status"] == "awaiting_review" and now - r["updated_at"] > REVIEW_TIMEOUT)]
            if not ready:
                return None
            r = min(ready, key=lambda r: r["created_at"])
            if r["status"] == "awaiting_review":           # no answer in time: continue as heard
                r["options"] = {**r["options"], "reviewed": True}
                r["attempts"] = 0
            r.update(status="running", attempts=r["attempts"] + 1, claimed_at=now, updated_at=now, error=None)
            return dict(r)

    def reviews_waiting(self) -> int:
        with self._lock:
            return sum(1 for r in self._rows.values() if r["status"] == "awaiting_review")

    def await_review(self, jid) -> None:
        with self._lock:
            self._rows[str(jid)].update(status="awaiting_review", step="review", attempts=0, updated_at=_now())

    def approve(self, jid, cid, corrections: dict) -> bool:
        with self._lock:
            r = self._rows.get(str(jid))
            if not r or r["clinician_id"] != str(cid) or r["status"] != "awaiting_review":
                return False
            r.update(status="queued", options={**r["options"], "reviewed": True, "corrections": corrections},
                     updated_at=_now())
            return True

    def step(self, jid, step: str) -> None:
        with self._lock:
            self._rows[str(jid)].update(step=step, updated_at=_now())

    def finish(self, jid, report: dict, outputs: dict) -> None:
        with self._lock:
            self._rows[str(jid)].update(status="done", step="ready", report=report, outputs=outputs,
                                        updated_at=_now())

    def fail(self, jid, message: str, retry: bool) -> str:
        """Returns the new status: "queued" (will be tried again) or "failed" (final)."""
        with self._lock:
            r = self._rows[str(jid)]
            again = retry and r["attempts"] < MAX_ATTEMPTS
            r.update(status="queued" if again else "failed", error=message[:300], updated_at=_now())
            return r["status"]

    def expired(self) -> list[dict]:
        now = _now()
        with self._lock:
            return [dict(r) for r in self._rows.values() if r["expires_at"] <= now and r["status"] != "expired"]

    def mark_expired(self, jid) -> None:
        with self._lock:
            self._rows[str(jid)].update(status="expired", outputs=None, updated_at=_now())

    def delete(self, jid, cid) -> dict | None:
        with self._lock:
            r = self._rows.get(str(jid))
            if not r or r["clinician_id"] != str(cid):
                return None
            return self._rows.pop(str(jid))


class DbJobs:
    """Postgres (migration 028). `conn` is a context manager giving an autocommit, dict-row connection."""

    def __init__(self, conn):
        self._conn = conn

    def create(self, cid, mode: str, options: dict) -> dict:
        jid = str(uuid.uuid4())
        with self._conn() as c:
            return c.execute(f"""insert into reel_jobs (id, clinician_id, mode, options, source_key)
                                 values (%s,%s,%s,%s,%s) returning {COLS}""",
                             (jid, str(cid), mode, json.dumps(options), new_source_key(cid, jid))).fetchone()

    def get(self, jid, cid=None) -> dict | None:
        with self._conn() as c:
            if cid is None:
                return c.execute(f"select {COLS} from reel_jobs where id=%s", (str(jid),)).fetchone()
            return c.execute(f"select {COLS} from reel_jobs where id=%s and clinician_id=%s",
                             (str(jid), str(cid))).fetchone()

    def mine(self, cid, limit: int = 30) -> list[dict]:
        with self._conn() as c:
            return c.execute(f"select {COLS} from reel_jobs where clinician_id=%s order by created_at desc limit %s",
                             (str(cid), limit)).fetchall()

    def queue(self, jid, cid, extra: dict | None = None) -> bool:
        with self._conn() as c:
            return c.execute("""update reel_jobs set status='queued', updated_at=now(), options = options || %s::jsonb
                                where id=%s and clinician_id=%s and status='awaiting_upload' returning id""",
                             (json.dumps(extra or {}), str(jid), str(cid))).fetchone() is not None

    def claim(self) -> dict | None:
        with self._conn() as c, c.transaction():
            return c.execute(f"""update reel_jobs set status='running', claimed_at=now(),
                                   updated_at=now(), error=null
                                   , attempts = case when status='awaiting_review' then 1 else attempts + 1 end
                                   , options = case when status='awaiting_review'
                                                    then options || '{{"reviewed": true}}'::jsonb else options end
                                 where id = (select id from reel_jobs
                                             where (attempts < %s and (status='queued' or (status='running'
                                                   and claimed_at < now() - make_interval(secs => %s))))
                                                or (status='awaiting_review'
                                                    and updated_at < now() - make_interval(secs => %s))
                                             order by created_at limit 1 for update skip locked)
                                 returning {COLS}""", (MAX_ATTEMPTS, STALE.total_seconds(),
                                                       REVIEW_TIMEOUT.total_seconds())).fetchone()

    def reviews_waiting(self) -> int:
        with self._conn() as c:
            return c.execute("select count(*) as n from reel_jobs where status='awaiting_review'").fetchone()["n"]

    def await_review(self, jid) -> None:
        with self._conn() as c:
            c.execute("""update reel_jobs set status='awaiting_review', step='review', attempts=0, updated_at=now()
                         where id=%s""", (str(jid),))

    def approve(self, jid, cid, corrections: dict) -> bool:
        with self._conn() as c:
            return c.execute("""update reel_jobs set status='queued', updated_at=now(),
                                  options = options || jsonb_build_object('reviewed', true, 'corrections', %s::jsonb)
                                where id=%s and clinician_id=%s and status='awaiting_review' returning id""",
                             (json.dumps(corrections), str(jid), str(cid))).fetchone() is not None

    def step(self, jid, step: str) -> None:
        with self._conn() as c:
            c.execute("update reel_jobs set step=%s, updated_at=now() where id=%s", (step, str(jid)))

    def finish(self, jid, report: dict, outputs: dict) -> None:
        with self._conn() as c:
            c.execute("""update reel_jobs set status='done', step='ready', report=%s, outputs=%s, updated_at=now()
                         where id=%s""", (json.dumps(report), json.dumps(outputs), str(jid)))

    def fail(self, jid, message: str, retry: bool) -> str:
        with self._conn() as c:
            row = c.execute("""update reel_jobs set error=%s, updated_at=now(),
                                 status = case when %s and attempts < %s then 'queued' else 'failed' end
                               where id=%s returning status""", (message[:300], retry, MAX_ATTEMPTS, str(jid))).fetchone()
            return row["status"] if row else "failed"

    def expired(self) -> list[dict]:
        with self._conn() as c:
            return c.execute(f"select {COLS} from reel_jobs where expires_at <= now() and status <> 'expired'"
                             ).fetchall()

    def mark_expired(self, jid) -> None:
        with self._conn() as c:
            c.execute("update reel_jobs set status='expired', outputs=null, updated_at=now() where id=%s",
                      (str(jid),))

    def delete(self, jid, cid) -> dict | None:
        with self._conn() as c:
            return c.execute(f"delete from reel_jobs where id=%s and clinician_id=%s returning {COLS}",
                             (str(jid), str(cid))).fetchone()
