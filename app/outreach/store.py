"""
Where the outreach list is kept. DbStore: migration 033 (Postgres). MemoryStore: dev mode and tests. The list
belongs to the admin panel: every admin sees and uses the same one. Never logs a name or a link.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone

UTC = timezone.utc
PERSON = ("profile_url", "code", "first_name", "name", "title", "company", "likely", "connected_on", "status")
COLS = "id, " + ", ".join(PERSON) + ", steps, last_sent_at, demo_on, crm_state"
EDITABLE = {"status", "demo_on", "crm_state"}
LOCK = 7033001                              # one "sent" at a time, so two admins can't pass the daily limit together
MAX_PEOPLE = 5000


def status_for(steps: int, total: int) -> str:
    return "todo" if steps == 0 else "finished" if steps >= total else "active"


class MemoryStore:
    def __init__(self):
        self._lock = threading.RLock()
        self._people: dict[str, dict] = {}
        self._sent: list[dict] = []
        self._settings: dict = {}

    def settings(self) -> dict:
        return json.loads(json.dumps(self._settings))

    def save_settings(self, data: dict, actor) -> None:
        self._settings = json.loads(json.dumps(data))

    def known(self, urls: list[str]) -> set[str]:
        return {p["profile_url"] for p in self._people.values()} & set(urls)

    def add(self, people: list[dict], actor) -> int:
        with self._lock:
            have, n = self.known([p["profile_url"] for p in people]), 0
            for p in people:
                if p["profile_url"] in have:
                    continue
                have.add(p["profile_url"])
                pid = str(uuid.uuid4())
                self._people[pid] = {"id": pid, **{k: p[k] for k in PERSON}, "steps": 0, "last_sent_at": None,
                                     "demo_on": None, "crm_state": ""}
                n += 1
            return n

    def people(self) -> list[dict]:
        with self._lock:
            return sorted((dict(p) for p in self._people.values()),
                          key=lambda p: (p["connected_on"], p["name"]), reverse=True)

    def person(self, pid: str) -> dict | None:
        p = self._people.get(pid)
        return dict(p) if p else None

    def sent_since(self, start: datetime) -> int:
        return sum(m["sent_at"] >= start for m in self._sent)

    def record_sent(self, pid: str, step: int, now: datetime, day_start: datetime, limit: int | None, total: int,
                    actor) -> str:
        with self._lock:
            p = self._people.get(pid)
            if not p or p["steps"] != step - 1 or p["status"] not in ("todo", "active"):
                return "stale"
            if limit is not None and self.sent_since(day_start) >= limit:
                return "limit"
            self._sent.append({"person_id": pid, "step": step, "sent_at": now})
            p.update(steps=step, last_sent_at=now, status=status_for(step, total))
            return "ok"

    def undo_sent(self, pid: str, total: int) -> bool:
        with self._lock:
            p = self._people.get(pid)
            if not p or not p["steps"]:
                return False
            self._sent = [m for m in self._sent if not (m["person_id"] == pid and m["step"] == p["steps"])]
            left = [m["sent_at"] for m in self._sent if m["person_id"] == pid]
            steps = p["steps"] - 1
            p.update(steps=steps, last_sent_at=max(left, default=None), status=status_for(steps, total))
            return True

    def update(self, pid: str, **fields) -> bool:
        assert fields and set(fields) <= EDITABLE
        with self._lock:
            if pid not in self._people:
                return False
            self._people[pid].update(fields)
            return True

    def delete(self, pid: str) -> bool:
        with self._lock:
            for m in self._sent:
                if m["person_id"] == pid:
                    m["person_id"] = None
            return self._people.pop(pid, None) is not None

    def delete_all(self, actor) -> int:
        with self._lock:
            ids = list(self._people)
            for pid in ids:
                self.delete(pid)
            return len(ids)


class DbStore:
    def __init__(self, conn_factory):
        self._conn = conn_factory

    @staticmethod
    def _audit(c, actor, action: str, detail: dict) -> None:       # counts only, never who
        c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s, %s, null, %s)",
                  (str(actor), action, json.dumps(detail)))

    @staticmethod
    def _row(r: dict) -> dict:
        return {**r, "id": str(r["id"])}

    def settings(self) -> dict:
        with self._conn() as c:
            r = c.execute("select data from outreach_settings where id = 1").fetchone()
        return r["data"] if r else {}

    def save_settings(self, data: dict, actor) -> None:
        with self._conn() as c:
            c.execute("""insert into outreach_settings (id, data, updated_by) values (1, %s, %s)
                         on conflict (id) do update set data = excluded.data, updated_by = excluded.updated_by,
                           updated_at = now()""", (json.dumps(data), str(actor)))

    def known(self, urls: list[str]) -> set[str]:
        with self._conn() as c:
            rows = c.execute("select profile_url from outreach_people where profile_url = any(%s)", (urls,)).fetchall()
        return {r["profile_url"] for r in rows}

    def add(self, people: list[dict], actor) -> int:
        with self._conn() as c, c.transaction():
            n = 0
            for p in people:
                n += c.execute(f"insert into outreach_people ({', '.join(PERSON)}) "
                               f"values ({', '.join(['%s'] * len(PERSON))}) on conflict (profile_url) do nothing",
                               tuple(p[k] for k in PERSON)).rowcount
            self._audit(c, actor, "outreach_import", {"added": n})
            return n

    def people(self) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(f"select {COLS} from outreach_people order by connected_on desc, name desc limit %s",
                             (MAX_PEOPLE,)).fetchall()
        return [self._row(r) for r in rows]

    def person(self, pid: str) -> dict | None:
        with self._conn() as c:
            r = c.execute(f"select {COLS} from outreach_people where id = %s", (pid,)).fetchone()
        return self._row(r) if r else None

    def sent_since(self, start: datetime) -> int:
        with self._conn() as c:
            return self._count(c, start)

    @staticmethod
    def _count(c, start: datetime) -> int:
        return c.execute("select count(*) as n from outreach_messages where sent_at >= %s", (start,)).fetchone()["n"]

    def record_sent(self, pid: str, step: int, now: datetime, day_start: datetime, limit: int | None, total: int,
                    actor) -> str:
        with self._conn() as c, c.transaction():
            c.execute("select pg_advisory_xact_lock(%s)", (LOCK,))
            p = c.execute("select steps, status from outreach_people where id = %s for update", (pid,)).fetchone()
            if not p or p["steps"] != step - 1 or p["status"] not in ("todo", "active"):
                return "stale"
            if limit is not None and self._count(c, day_start) >= limit:
                return "limit"
            c.execute("insert into outreach_messages (person_id, step, sent_at, sent_by) values (%s, %s, %s, %s)",
                      (pid, step, now, str(actor)))
            c.execute("""update outreach_people set steps = %s, last_sent_at = %s, status = %s, updated_at = now()
                         where id = %s""", (step, now, status_for(step, total), pid))
            return "ok"

    def undo_sent(self, pid: str, total: int) -> bool:
        with self._conn() as c, c.transaction():
            p = c.execute("select steps from outreach_people where id = %s for update", (pid,)).fetchone()
            if not p or not p["steps"]:
                return False
            c.execute("delete from outreach_messages where person_id = %s and step = %s", (pid, p["steps"]))
            c.execute("""update outreach_people set steps = %s, status = %s, updated_at = now(), last_sent_at =
                           (select max(sent_at) from outreach_messages where person_id = %s) where id = %s""",
                      (p["steps"] - 1, status_for(p["steps"] - 1, total), pid, pid))
            return True

    def update(self, pid: str, **fields) -> bool:
        assert fields and set(fields) <= EDITABLE
        with self._conn() as c:
            return c.execute(f"update outreach_people set {', '.join(k + ' = %s' for k in fields)}, updated_at = now() "
                             "where id = %s", (*fields.values(), pid)).rowcount > 0

    def delete(self, pid: str) -> bool:
        with self._conn() as c:
            return c.execute("delete from outreach_people where id = %s", (pid,)).rowcount > 0

    def delete_all(self, actor) -> int:
        with self._conn() as c, c.transaction():
            n = c.execute("delete from outreach_people").rowcount
            self._audit(c, actor, "outreach_delete_all", {"deleted": n})
            return n
