"""The reel job queue (migration 028). A job moves: awaiting_upload → queued → running → done | failed, with an
optional spelling check: running → awaiting_review → (corrections, or 10 minutes) → queued → running → done.
A new cover for a finished reel is a request in options.cover_request; the reel stays "done" (its downloads keep
working) while the worker makes it. A worker that dies mid-job is noticed (running for longer than STALE) and the job is tried again, at most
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
COVER_STALE = timedelta(minutes=10)    # a cover being made for longer than this is tried again
COVER_TRIES = 3
COVER_ERROR = "We couldn't make that cover. Please try again or choose another picture."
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

    def running(self) -> int:
        """Videos being edited now (each worker edits one at a time)."""
        with self._lock:
            return sum(1 for r in self._rows.values() if r["status"] == "running")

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

    # Covers: a finished reel's new cover (options.cover_request; the reel stays "done").
    def request_cover(self, jid, cid, req: dict) -> bool:
        with self._lock:
            r = self._rows.get(str(jid))
            if not r or r["clinician_id"] != str(cid) or r["status"] != "done":
                return False
            rep = {k: v for k, v in (r["report"] or {}).items() if k != "cover_error"}
            r.update(options={**r["options"], "cover_request": {**req, "rid": str(uuid.uuid4()), "tries": 0,
                                                                  "claimed_at": None},
                              "covers": int(r["options"].get("covers") or 0) + 1},
                     report=rep, updated_at=_now())
            return True

    def claim_cover(self) -> dict | None:
        now = _now()
        with self._lock:
            ready = []
            for r in self._rows.values():
                req = r["options"].get("cover_request") if r["status"] == "done" else None
                if not req or (req["claimed_at"] and now - datetime.fromisoformat(req["claimed_at"]) <= COVER_STALE):
                    continue
                if req["tries"] >= COVER_TRIES:           # a worker died on it every time: give up
                    r["options"] = {k: v for k, v in r["options"].items() if k != "cover_request"}
                    r["report"] = {**(r["report"] or {}), "cover_error": COVER_ERROR}
                    continue
                ready.append(r)
            if not ready:
                return None
            r = min(ready, key=lambda r: r["updated_at"])
            req = r["options"]["cover_request"]
            r["options"] = {**r["options"], "cover_request": {**req, "tries": req["tries"] + 1,
                                                              "claimed_at": now.isoformat()}}
            return dict(r)

    def _cover_end(self, jid, rid, outputs: dict | None, report: dict) -> bool:
        with self._lock:
            r = self._rows.get(str(jid))
            if not r or r["status"] != "done":
                return False
            if (r["options"].get("cover_request") or {}).get("rid") == rid:   # a newer request stays
                r["options"] = {k: v for k, v in r["options"].items() if k != "cover_request"}
            if outputs:
                r["outputs"] = {**(r["outputs"] or {}), **outputs}
            r["report"] = {**{k: v for k, v in (r["report"] or {}).items() if k != "cover_error"}, **report}
            r["updated_at"] = _now()
            return True

    def cover_done(self, jid, rid, outputs: dict, cover: dict) -> bool:
        """False if the reel is no longer "done" (deleted or saved meanwhile)."""
        old = (self.get(jid) or {}).get("report") or {}
        return self._cover_end(jid, rid, outputs, {"cover": {**(old.get("cover") or {}), **cover}})

    def cover_failed(self, jid, rid, message: str = COVER_ERROR) -> bool:
        return self._cover_end(jid, rid, None, {"cover_error": message[:300]})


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

    def running(self) -> int:
        """Videos being edited now (each worker edits one at a time); a stale claim doesn't count."""
        with self._conn() as c:
            return c.execute("""select count(*) n from reel_jobs where status='running'
                                and claimed_at > now() - make_interval(secs => %s)""",
                             (STALE.total_seconds(),)).fetchone()["n"]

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

    def request_cover(self, jid, cid, req: dict) -> bool:
        req = {**req, "rid": str(uuid.uuid4()), "tries": 0, "claimed_at": None}
        with self._conn() as c:
            return c.execute("""update reel_jobs set updated_at=now(),
                                  options = options || jsonb_build_object('cover_request', %s::jsonb,
                                            'covers', coalesce((options->>'covers')::int, 0) + 1),
                                  report = coalesce(report, '{}'::jsonb) - 'cover_error'
                                where id=%s and clinician_id=%s and status='done' returning id""",
                             (json.dumps(req), str(jid), str(cid))).fetchone() is not None

    def claim_cover(self) -> dict | None:
        stale = COVER_STALE.total_seconds()
        with self._conn() as c, c.transaction():
            c.execute("""update reel_jobs set options = options - 'cover_request',
                           report = coalesce(report, '{}'::jsonb) || jsonb_build_object('cover_error', %s::text)
                         where status='done' and options->'cover_request' is not null
                           and (options->'cover_request'->>'tries')::int >= %s
                           and (options->'cover_request'->>'claimed_at')::timestamptz
                               < now() - make_interval(secs => %s)""", (COVER_ERROR, COVER_TRIES, stale))
            return c.execute(f"""update reel_jobs set options = jsonb_set(options, '{{cover_request}}',
                                   options->'cover_request' || jsonb_build_object(
                                     'tries', coalesce((options->'cover_request'->>'tries')::int, 0) + 1,
                                     'claimed_at', now()))
                                 where id = (select id from reel_jobs
                                             where status='done' and options->'cover_request' is not null
                                               and coalesce((options->'cover_request'->>'tries')::int, 0) < %s
                                               and (options->'cover_request'->>'claimed_at' is null
                                                    or (options->'cover_request'->>'claimed_at')::timestamptz
                                                       < now() - make_interval(secs => %s))
                                             order by updated_at limit 1 for update skip locked)
                                 returning {COLS}""", (COVER_TRIES, stale)).fetchone()

    def cover_done(self, jid, rid, outputs: dict, cover: dict) -> bool:
        with self._conn() as c:
            return c.execute("""update reel_jobs set updated_at=now(),
                                  outputs = coalesce(outputs, '{}'::jsonb) || %s::jsonb,
                                  report = (coalesce(report, '{}'::jsonb) - 'cover_error') || jsonb_build_object(
                                    'cover', coalesce(report->'cover', '{}'::jsonb) || %s::jsonb),
                                  options = case when options->'cover_request'->>'rid' = %s
                                                 then options - 'cover_request' else options end
                                where id=%s and status='done' returning id""",
                             (json.dumps(outputs), json.dumps(cover), rid, str(jid))).fetchone() is not None

    def cover_failed(self, jid, rid, message: str = COVER_ERROR) -> bool:
        with self._conn() as c:
            return c.execute("""update reel_jobs set updated_at=now(),
                                  report = coalesce(report, '{}'::jsonb) || jsonb_build_object('cover_error', %s::text),
                                  options = case when options->'cover_request'->>'rid' = %s
                                                 then options - 'cover_request' else options end
                                where id=%s and status='done' returning id""",
                             (message[:300], rid, str(jid))).fetchone() is not None
