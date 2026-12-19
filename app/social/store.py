"""
Where the scheduler keeps accounts, media and posts. DbStore: migration 030 (Postgres). MemoryStore: dev mode
and tests. Accounts and posts belong to the admin panel, not to one admin: every admin sees and uses all of them,
and nothing is lost on sign-out. Tokens are only ever handled sealed here.
"""
from __future__ import annotations

import copy
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
STALE = timedelta(minutes=15)        # a run that died mid-publish: its post is picked up again
ACCOUNT_COLS = "id, provider, external_id, name, ciphertext, nonce, key_version, expires_at, connected_at"
POST_COLS = "id, text, media_ids, account_ids, run_at, status, results, source, created_at, updated_at"
EDITABLE = {"text", "media_ids", "account_ids", "run_at", "status", "results"}


class MemoryStore:
    def __init__(self, clock=None):
        self._now = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._accounts: dict[str, dict] = {}
        self._media: dict[str, dict] = {}
        self._posts: dict[str, dict] = {}

    # accounts
    def accounts(self) -> list[dict]:
        with self._lock:
            return sorted((dict(a) for a in self._accounts.values()), key=lambda a: (a["provider"], a["name"]))

    def account(self, aid) -> dict | None:
        a = self._accounts.get(str(aid))
        return dict(a) if a else None

    def save_account(self, provider, external_id, name, sealed, expires_at, actor) -> str:
        with self._lock:
            for a in self._accounts.values():
                if a["provider"] == provider and a["external_id"] == external_id:
                    a.update(name=name, ciphertext=sealed.ciphertext, nonce=sealed.nonce,
                             key_version=sealed.key_version, expires_at=expires_at, connected_at=datetime.now(UTC))
                    return a["id"]
            aid = str(uuid.uuid4())
            self._accounts[aid] = {"id": aid, "provider": provider, "external_id": external_id, "name": name,
                                   "ciphertext": sealed.ciphertext, "nonce": sealed.nonce,
                                   "key_version": sealed.key_version, "expires_at": expires_at,
                                   "connected_at": datetime.now(UTC)}
            return aid

    def delete_account(self, aid) -> bool:
        with self._lock:
            return self._accounts.pop(str(aid), None) is not None

    # media
    def add_media(self, storage_key, content_type, kind, filename, actor) -> dict:
        mid = str(uuid.uuid4())
        row = {"id": mid, "storage_key": storage_key, "content_type": content_type, "kind": kind,
               "filename": filename, "created_at": datetime.now(UTC)}
        with self._lock:
            self._media[mid] = row
        return dict(row)

    def media(self, ids) -> list[dict]:
        return [dict(self._media[str(i)]) for i in ids if str(i) in self._media]

    # posts
    def create_posts(self, posts: list[dict], actor) -> list[str]:
        now = self._now()
        ids = []
        with self._lock:
            for p in posts:
                pid = str(uuid.uuid4())
                self._posts[pid] = {"id": pid, "text": p["text"], "media_ids": [str(m) for m in p.get("media_ids", [])],
                                    "account_ids": [str(a) for a in p["account_ids"]], "run_at": p["run_at"],
                                    "status": p.get("status", "scheduled"), "results": {},
                                    "source": p.get("source", ""), "created_at": now, "updated_at": now}
                ids.append(pid)
        return ids

    def post(self, pid) -> dict | None:
        p = self._posts.get(str(pid))
        return copy.deepcopy(p) if p else None

    def posts(self, start: datetime, end: datetime, status: str | None = None) -> list[dict]:
        with self._lock:
            out = [copy.deepcopy(p) for p in self._posts.values()
                   if start <= p["run_at"] < end and (status is None or p["status"] == status)]
        return sorted(out, key=lambda p: p["run_at"])

    def update_post(self, pid, **fields) -> bool:
        assert set(fields) <= EDITABLE
        with self._lock:
            p = self._posts.get(str(pid))
            if not p:
                return False
            p.update(copy.deepcopy(fields), updated_at=self._now())
            return True

    def delete_post(self, pid) -> bool:
        with self._lock:
            return self._posts.pop(str(pid), None) is not None

    def claim_due(self, now: datetime, limit: int) -> list[dict]:
        with self._lock:
            due = [p for p in self._posts.values() if p["run_at"] <= now and (
                p["status"] == "scheduled" or (p["status"] == "publishing" and p["updated_at"] < now - STALE))]
            due = sorted(due, key=lambda p: p["run_at"])[:limit]
            for p in due:
                p.update(status="publishing", updated_at=now)
            return [copy.deepcopy(p) for p in due]

    def summary(self, now: datetime) -> dict:
        with self._lock:
            ps = list(self._posts.values())
        return {"scheduled": sum(p["status"] == "scheduled" for p in ps),
                "failed": sum(p["status"] in ("failed", "partial") for p in ps)}


def _post(row: dict) -> dict:
    row = dict(row)
    row["id"] = str(row["id"])
    row["media_ids"] = [str(m) for m in row["media_ids"] or []]
    row["account_ids"] = [str(a) for a in row["account_ids"] or []]
    if isinstance(row.get("results"), str):
        row["results"] = json.loads(row["results"])
    return row


class DbStore:
    def __init__(self, conn_factory):
        self._conn = conn_factory

    def accounts(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(f"select {ACCOUNT_COLS} from social_accounts order by provider, name").fetchall()
        return [{**r, "id": str(r["id"])} for r in rows]

    def account(self, aid) -> dict | None:
        with self._conn() as c:
            r = c.execute(f"select {ACCOUNT_COLS} from social_accounts where id = %s", (str(aid),)).fetchone()
        return {**r, "id": str(r["id"])} if r else None

    def save_account(self, provider, external_id, name, sealed, expires_at, actor) -> str:
        with self._conn() as c, c.transaction():
            r = c.execute("""insert into social_accounts (provider, external_id, name, ciphertext, nonce, key_version,
                                                          expires_at, connected_by)
                             values (%s, %s, %s, %s, %s, %s, %s, %s)
                             on conflict (provider, external_id) do update set name = excluded.name,
                               ciphertext = excluded.ciphertext, nonce = excluded.nonce,
                               key_version = excluded.key_version, expires_at = excluded.expires_at,
                               connected_by = excluded.connected_by, connected_at = now()
                             returning id""",
                          (provider, external_id, name, sealed.ciphertext, sealed.nonce, sealed.key_version,
                           expires_at, str(actor))).fetchone()
            c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s, %s, null, %s)",
                      (str(actor), "social_account_connected", json.dumps({"provider": provider, "name": name})))
            return str(r["id"])

    def delete_account(self, aid) -> bool:
        with self._conn() as c:
            return c.execute("delete from social_accounts where id = %s", (str(aid),)).rowcount > 0

    def add_media(self, storage_key, content_type, kind, filename, actor) -> dict:
        with self._conn() as c:
            r = c.execute("""insert into social_media (storage_key, content_type, kind, filename, created_by)
                             values (%s, %s, %s, %s, %s)
                             returning id, storage_key, content_type, kind, filename, created_at""",
                          (storage_key, content_type, kind, filename, str(actor))).fetchone()
        return {**r, "id": str(r["id"])}

    def media(self, ids) -> list[dict]:
        ids = [str(i) for i in ids]
        if not ids:
            return []
        with self._conn() as c:
            rows = c.execute("select id, storage_key, content_type, kind, filename, created_at from social_media "
                             "where id = any(%s::uuid[])", (ids,)).fetchall()
        by_id = {str(r["id"]): {**r, "id": str(r["id"])} for r in rows}
        return [by_id[i] for i in ids if i in by_id]

    def create_posts(self, posts: list[dict], actor) -> list[str]:
        out = []
        with self._conn() as c, c.transaction():
            for p in posts:
                r = c.execute("""insert into social_posts (text, media_ids, account_ids, run_at, status, source, created_by)
                                 values (%s, %s::uuid[], %s::uuid[], %s, %s, %s, %s) returning id""",
                              (p["text"], [str(m) for m in p.get("media_ids", [])], [str(a) for a in p["account_ids"]],
                               p["run_at"], p.get("status", "scheduled"), p.get("source", ""), str(actor))).fetchone()
                out.append(str(r["id"]))
        return out

    def post(self, pid) -> dict | None:
        with self._conn() as c:
            r = c.execute(f"select {POST_COLS} from social_posts where id = %s", (str(pid),)).fetchone()
        return _post(r) if r else None

    def posts(self, start: datetime, end: datetime, status: str | None = None) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(f"select {POST_COLS} from social_posts where run_at >= %s and run_at < %s "
                             "and (%s::text is null or status = %s) order by run_at limit 2000",
                             (start, end, status, status)).fetchall()
        return [_post(r) for r in rows]

    def update_post(self, pid, **fields) -> bool:
        assert fields and set(fields) <= EDITABLE
        sets, vals = [], []
        for k, v in fields.items():
            if k == "results":
                sets.append("results = %s::jsonb"); vals.append(json.dumps(v))
            elif k in ("media_ids", "account_ids"):
                sets.append(f"{k} = %s::uuid[]"); vals.append([str(x) for x in v])
            else:
                sets.append(f"{k} = %s"); vals.append(v)
        with self._conn() as c:
            return c.execute(f"update social_posts set {', '.join(sets)}, updated_at = now() where id = %s",
                             (*vals, str(pid))).rowcount > 0

    def delete_post(self, pid) -> bool:
        with self._conn() as c:
            return c.execute("delete from social_posts where id = %s", (str(pid),)).rowcount > 0

    def claim_due(self, now: datetime, limit: int) -> list[dict]:
        """Marks due posts as publishing and returns them. Two runs at once never get the same post."""
        with self._conn() as c, c.transaction():
            rows = c.execute(f"""update social_posts set status = 'publishing', updated_at = now()
                                 where id in (select id from social_posts
                                              where run_at <= %s and (status = 'scheduled'
                                                    or (status = 'publishing' and updated_at < %s))
                                              order by run_at limit %s for update skip locked)
                                 returning {POST_COLS}""", (now, now - STALE, limit)).fetchall()
        return sorted((_post(r) for r in rows), key=lambda p: p["run_at"])

    def summary(self, now: datetime) -> dict:
        with self._conn() as c:
            r = c.execute("""select count(*) filter (where status = 'scheduled') as scheduled,
                                    count(*) filter (where status in ('failed', 'partial')) as failed
                             from social_posts""").fetchone()
        return {"scheduled": r["scheduled"], "failed": r["failed"]}
