"""
Growth Studio storage. `DbStore` reads and writes Postgres (migration 021); `MemoryStore` keeps the same data in
memory for DEV_MODE and tests. Both have the same methods.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta, timezone

IMAGES = ("photo", "logo")


ACTIVITY_LIMIT = 500        # rows in the admin's activity list (newest first)


class MemoryStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._enabled = False
        self._demo_videos: dict = {}
        self._kits: dict[str, dict] = {}
        self.guard_log: list[dict] = []
        self.ai_calls: list[dict] = []
        self._confirmations: dict[tuple[str, str], int] = {}
        self._uses: list[dict] = []
        self._hidden: set[str] = set()
        self._scripts: dict[str, dict] = {}
        self._handouts: dict[str, dict] = {}

    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, on: bool, admin_id) -> None:
        self._enabled = on

    def demo_videos(self) -> dict:
        return dict(self._demo_videos)

    def set_demo_videos(self, videos: dict, admin_id) -> None:
        self._demo_videos = dict(videos)

    def get_kit(self, cid) -> dict:
        with self._lock:
            row = self._kits.get(str(cid))
            return _view(row) if row else _view(None)

    def save_kit(self, cid, kit: dict) -> None:
        with self._lock:
            self._kits.setdefault(str(cid), _empty())["kit"] = dict(kit)

    def set_image(self, cid, which: str, data: bytes | None, mime: str | None) -> int:
        with self._lock:
            row = self._kits.setdefault(str(cid), _empty())
            row[which], row[which + "_type"] = data, mime
            row[which + "_version"] += 1
            return row[which + "_version"]

    def image(self, cid, which: str) -> tuple[bytes, str] | None:
        with self._lock:
            row = self._kits.get(str(cid))
            return (row[which], row[which + "_type"]) if row and row.get(which) else None

    def log_guard(self, cid, kind: str, entries: list[tuple[str, str]], rules_version: str) -> None:
        with self._lock:
            self.guard_log += [{"clinician_id": str(cid), "kind": kind, "rule": rule, "action": action,
                                "rules_version": rules_version} for rule, action in entries]

    def log_ai_call(self, entry: dict) -> None:
        with self._lock:
            self.ai_calls.append({"created_at": datetime.now(timezone.utc), **entry})

    def usage_rows(self, days: int) -> tuple[list, list, list, dict]:
        """For the admin's usage page: AI calls, scripts, guides of the last `days` days, and names (none here)."""
        since = datetime.now(timezone.utc) - timedelta(days=days)
        with self._lock:
            calls = [c for c in self.ai_calls if c.get("created_at", since) >= since]
            scripts = [{"clinician_id": r["clinician_id"], "created_at": r["created_at"]}
                       for r in self._scripts.values() if r["created_at"] >= since]
            guides = [{"clinician_id": r["clinician_id"], "created_at": r.get("created_at") or r["updated_at"]}
                      for r in self._handouts.values()]
        return calls, scripts, guides, {}

    def activity_rows(self, days: int, limit: int = ACTIVITY_LIMIT) -> tuple[list[dict], dict]:
        """For the admin's list of every script, guide and video: who, what and when; never any text."""
        since = datetime.now(timezone.utc) - timedelta(days=days)
        with self._lock:
            guides = {h["script_id"] for h in self._handouts.values()}
            rows = [{"kind": "script", "id": r["id"], "clinician_id": r["clinician_id"], "at": r["created_at"],
                     "own": r["topic_id"] == "OWN-000", "language": r["language"], "status": r["status"],
                     "guide": r["id"] in guides}
                    for r in self._scripts.values() if r["created_at"] >= since]
            rows += [{"kind": "guide", "id": h["id"], "clinician_id": h["clinician_id"],
                      "at": h.get("created_at") or h["updated_at"], "language": h["language"],
                      "pages": h.get("pages", 0)}
                     for h in self._handouts.values() if (h.get("created_at") or h["updated_at"]) >= since]
        return sorted(rows, key=lambda r: r["at"], reverse=True)[:limit], {}

    # topics (migration 024)
    def confirmations(self, cid) -> dict[str, int]:
        with self._lock:
            return {t: v for (c, t), v in self._confirmations.items() if c == str(cid)}

    def confirm_topic(self, cid, topic_id: str, version: int, sensitive_ack: bool,
                      points: list[str] | None = None) -> None:
        with self._lock:
            self._confirmations[(str(cid), topic_id)] = version
            mine = self.__dict__.setdefault("_my_points", {})
            if points:
                mine[(str(cid), topic_id)] = list(points)
            else:
                mine.pop((str(cid), topic_id), None)

    def my_points(self, cid) -> dict[str, list[str]]:
        """The counsellor's own wording of topics' 4 points (topics they edited)."""
        with self._lock:
            return {t: list(p) for (c, t), p in self.__dict__.get("_my_points", {}).items() if c == str(cid)}

    def uses(self, cid) -> list[dict]:
        with self._lock:
            return [dict(u) for u in self._uses if u["clinician_id"] == str(cid)]

    def record_use(self, cid, topic_id: str, hook_family: str | None, city: str | None) -> None:
        with self._lock:
            self._uses.append({"clinician_id": str(cid), "topic_id": topic_id, "hook_family": hook_family,
                               "city": (city or "").lower(), "used_at": datetime.now(timezone.utc)})

    def city_recent(self, city: str | None, cid, days: int = 7) -> set[str]:
        if not city:
            return set()
        since = datetime.now(timezone.utc) - timedelta(days=days)
        with self._lock:
            return {u["topic_id"] for u in self._uses if u["city"] == city.lower() and u["clinician_id"] != str(cid)
                    and u["used_at"] >= since}

    def hidden_topics(self) -> set[str]:
        with self._lock:
            return set(self._hidden)

    def set_topic_hidden(self, topic_id: str, hidden: bool, admin_id) -> None:
        with self._lock:
            (self._hidden.add if hidden else self._hidden.discard)(topic_id)

    # scripts (migration 025)
    def create_script(self, cid, row: dict) -> dict:
        now = datetime.now(timezone.utc)
        with self._lock:
            sid = str(uuid.uuid4())
            self._scripts[sid] = {**row, "id": sid, "clinician_id": str(cid), "status": "draft", "created_at": now,
                                  "updated_at": now, "approved_at": None}
            return dict(self._scripts[sid])

    def get_script(self, cid, sid) -> dict | None:
        with self._lock:
            row = self._scripts.get(str(sid))
            return dict(row) if row and row["clinician_id"] == str(cid) else None

    def list_scripts(self, cid, limit: int = 200) -> list[dict]:
        with self._lock:
            rows = [dict(r) for r in self._scripts.values() if r["clinician_id"] == str(cid)]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)[:limit]

    def update_script(self, cid, sid, changes: dict) -> dict | None:
        with self._lock:
            row = self._scripts.get(str(sid))
            if not row or row["clinician_id"] != str(cid):
                return None
            row.update(changes, updated_at=datetime.now(timezone.utc))
            if changes.get("status") == "approved":
                row["approved_at"] = row["updated_at"]
            return dict(row)

    def taken_keywords(self, cid) -> list[str]:
        with self._lock:
            return sorted({r["keyword"] for r in self._scripts.values()
                           if r["clinician_id"] == str(cid) and r["status"] == "approved"})

    def scripts_today(self, cid) -> int:
        since = datetime.now(timezone.utc) - timedelta(days=1)
        with self._lock:
            return sum(1 for r in self._scripts.values() if r["clinician_id"] == str(cid) and r["created_at"] >= since
                       and r["topic_id"] != "OWN-000")      # pasted scripts of my own don't count (no AI)

    # free guides (migration 026)
    def booking_slug(self, cid) -> str | None:
        """The counsellor's YourCounselor booking page name, when booking is switched on (tests set it)."""
        return getattr(self, "_slugs", {}).get(str(cid))

    def set_booking_slug(self, cid, slug: str | None) -> None:
        self._slugs = {**getattr(self, "_slugs", {}), str(cid): slug}

    def save_handout(self, cid, row: dict) -> dict:
        now = datetime.now(timezone.utc)
        with self._lock:
            old = next((h for h in self._handouts.values() if h["script_id"] == str(row["script_id"])), None)
            hid = old["id"] if old else str(uuid.uuid4())
            self._handouts[hid] = {**(old or {"created_at": now}), **row, "script_id": str(row["script_id"]),
                                   "id": hid, "clinician_id": str(cid), "updated_at": now}
            return dict(self._handouts[hid])

    def get_handout(self, cid, hid=None, script_id=None) -> dict | None:
        with self._lock:
            for h in self._handouts.values():
                if h["clinician_id"] == str(cid) and (h["id"] == str(hid) or h["script_id"] == str(script_id)):
                    return dict(h)
        return None

    def list_handouts(self, cid, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = [dict(h) for h in self._handouts.values() if h["clinician_id"] == str(cid)]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)[:limit]


class DbStore:
    """Postgres (app/db.py's connection pool)."""

    def __init__(self, conn):
        self._conn = conn

    def enabled(self) -> bool:
        with self._conn() as c:
            row = c.execute("select enabled from growth_settings where id=1").fetchone()
        return bool(row and row["enabled"])

    def set_enabled(self, on: bool, admin_id) -> None:
        with self._conn() as c, c.transaction():
            c.execute("""insert into growth_settings (id, enabled, updated_by, updated_at) values (1,%s,%s,now())
                         on conflict (id) do update set enabled=excluded.enabled, updated_by=excluded.updated_by,
                           updated_at=now()""", (on, str(admin_id)))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'growth_switch',null,%s)""", (str(admin_id), json.dumps({"on": on})))

    def demo_videos(self) -> dict:
        with self._conn() as c:
            row = c.execute("select demo_videos from growth_settings where id=1").fetchone()
        return (row and row["demo_videos"]) or {}

    def set_demo_videos(self, videos: dict, admin_id) -> None:
        with self._conn() as c, c.transaction():
            c.execute("""insert into growth_settings (id, demo_videos, updated_by, updated_at) values (1,%s,%s,now())
                         on conflict (id) do update set demo_videos=excluded.demo_videos,
                           updated_by=excluded.updated_by, updated_at=now()""",
                      (json.dumps(videos), str(admin_id)))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'demo_videos',null,%s)""", (str(admin_id), json.dumps({"videos": sorted(videos)})))

    def get_kit(self, cid) -> dict:
        with self._conn() as c:
            row = c.execute("""select kit, photo is not null as has_photo, photo_version,
                                      logo is not null as has_logo, logo_version
                               from growth_brand_kits where clinician_id=%s""", (str(cid),)).fetchone()
        if not row:
            return _view(None)
        return {"kit": row["kit"] or {}, "has_photo": row["has_photo"], "photo_version": row["photo_version"],
                "has_logo": row["has_logo"], "logo_version": row["logo_version"]}

    def save_kit(self, cid, kit: dict) -> None:
        with self._conn() as c:
            c.execute("""insert into growth_brand_kits (clinician_id, kit) values (%s,%s)
                         on conflict (clinician_id) do update set kit=excluded.kit, updated_at=now()""",
                      (str(cid), json.dumps(kit)))

    def set_image(self, cid, which: str, data: bytes | None, mime: str | None) -> int:
        assert which in IMAGES
        with self._conn() as c:
            row = c.execute(
                f"""insert into growth_brand_kits (clinician_id, {which}, {which}_type, {which}_version)
                    values (%s,%s,%s,1)
                    on conflict (clinician_id) do update set {which}=excluded.{which},
                      {which}_type=excluded.{which}_type, {which}_version=growth_brand_kits.{which}_version + 1,
                      updated_at=now()
                    returning {which}_version as v""", (str(cid), data, mime)).fetchone()
        return row["v"]

    def image(self, cid, which: str) -> tuple[bytes, str] | None:
        assert which in IMAGES
        with self._conn() as c:
            row = c.execute(f"select {which} as data, {which}_type as mime from growth_brand_kits where clinician_id=%s",
                            (str(cid),)).fetchone()
        return (bytes(row["data"]), row["mime"]) if row and row["data"] else None

    def log_guard(self, cid, kind: str, entries: list[tuple[str, str]], rules_version: str) -> None:
        """Rule ids and actions only (migration 022); never content."""
        if not entries:
            return
        with self._conn() as c:
            c.cursor().executemany(
                """insert into growth_guard_log (clinician_id, kind, rule, action, rules_version)
                   values (%s,%s,%s,%s,%s)""", [(str(cid), kind, rule, action, rules_version) for rule, action in entries])

    # topics (migration 024)
    def confirmations(self, cid) -> dict[str, int]:
        with self._conn() as c:
            rows = c.execute("select topic_id, topic_version from growth_topic_confirmations where clinician_id=%s",
                             (str(cid),)).fetchall()
        return {r["topic_id"]: r["topic_version"] for r in rows}

    def confirm_topic(self, cid, topic_id: str, version: int, sensitive_ack: bool,
                      points: list[str] | None = None) -> None:
        with self._conn() as c:
            c.execute("""insert into growth_topic_confirmations (clinician_id, topic_id, topic_version, sensitive_ack,
                                                                 points)
                         values (%s,%s,%s,%s,%s) on conflict (clinician_id, topic_id) do update
                         set topic_version=excluded.topic_version, sensitive_ack=excluded.sensitive_ack,
                             points=excluded.points, confirmed_at=now()""",
                      (str(cid), topic_id, version, sensitive_ack, json.dumps(points) if points else None))

    def my_points(self, cid) -> dict[str, list[str]]:
        """The counsellor's own wording of topics' 4 points (migration 027; topics they edited)."""
        with self._conn() as c:
            rows = c.execute("""select topic_id, points from growth_topic_confirmations
                                where clinician_id=%s and points is not null""", (str(cid),)).fetchall()
        return {r["topic_id"]: list(r["points"]) for r in rows}

    def uses(self, cid) -> list[dict]:
        with self._conn() as c:
            return c.execute("""select topic_id, hook_family, used_at from growth_topic_usage where clinician_id=%s
                                and used_at > now() - interval '120 days' order by used_at""", (str(cid),)).fetchall()

    def record_use(self, cid, topic_id: str, hook_family: str | None, city: str | None) -> None:
        with self._conn() as c:
            c.execute("insert into growth_topic_usage (clinician_id, topic_id, hook_family, city) values (%s,%s,%s,%s)",
                      (str(cid), topic_id, hook_family, (city or "")[:60] or None))

    def city_recent(self, city: str | None, cid, days: int = 7) -> set[str]:
        if not city:
            return set()
        with self._conn() as c:
            rows = c.execute("""select distinct topic_id from growth_topic_usage
                                where lower(city)=lower(%s) and clinician_id<>%s
                                  and used_at > now() - make_interval(days => %s)""", (city, str(cid), days)).fetchall()
        return {r["topic_id"] for r in rows}

    def hidden_topics(self) -> set[str]:
        with self._conn() as c:
            return {r["topic_id"] for r in c.execute("select topic_id from growth_topic_hidden").fetchall()}

    def set_topic_hidden(self, topic_id: str, hidden: bool, admin_id) -> None:
        with self._conn() as c, c.transaction():
            if hidden:
                c.execute("""insert into growth_topic_hidden (topic_id, hidden_by) values (%s,%s)
                             on conflict (topic_id) do nothing""", (topic_id, str(admin_id)))
            else:
                c.execute("delete from growth_topic_hidden where topic_id=%s", (topic_id,))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'growth_topic_hidden',null,%s)""",
                      (str(admin_id), json.dumps({"topic_id": topic_id, "hidden": hidden})))

    # scripts (migration 025)
    _SCRIPT_COLS = ("topic_id", "topic_version", "hook_family", "language", "keyword", "script", "score", "guard",
                    "skill_version", "rules_version")

    def create_script(self, cid, row: dict) -> dict:
        cols = self._SCRIPT_COLS
        vals = [json.dumps(row[c]) if c in ("script", "score", "guard") else row[c] for c in cols]
        with self._conn() as c:
            return c.execute(f"""insert into growth_scripts (clinician_id, {", ".join(cols)})
                                values (%s, {", ".join(["%s"] * len(cols))}) returning *""",
                             (str(cid), *vals)).fetchone()

    def get_script(self, cid, sid) -> dict | None:
        with self._conn() as c:
            return c.execute("select * from growth_scripts where id=%s and clinician_id=%s",
                             (str(sid), str(cid))).fetchone()

    def list_scripts(self, cid, limit: int = 200) -> list[dict]:
        with self._conn() as c:
            return c.execute("""select * from growth_scripts where clinician_id=%s
                                order by created_at desc limit %s""", (str(cid), limit)).fetchall()

    def update_script(self, cid, sid, changes: dict) -> dict | None:
        allowed = {"script", "guard", "status", "keyword", "language"}
        sets = [f"{k}=%s" for k in changes if k in allowed]
        vals = [json.dumps(v) if k in ("script", "guard") else v for k, v in changes.items() if k in allowed]
        if changes.get("status") == "approved":
            sets.append("approved_at=now()")
        with self._conn() as c:
            return c.execute(f"""update growth_scripts set {", ".join(sets)}, updated_at=now()
                                where id=%s and clinician_id=%s returning *""", (*vals, str(sid), str(cid))).fetchone()

    def taken_keywords(self, cid) -> list[str]:
        with self._conn() as c:
            rows = c.execute("""select distinct keyword from growth_scripts where clinician_id=%s
                                and status='approved' order by keyword""", (str(cid),)).fetchall()
        return [r["keyword"] for r in rows]

    def scripts_today(self, cid) -> int:
        with self._conn() as c:
            return c.execute("""select count(*) n from growth_scripts where clinician_id=%s and topic_id <> 'OWN-000'
                                and created_at > now() - interval '1 day'""", (str(cid),)).fetchone()["n"]

    # free guides (migration 026)
    def booking_slug(self, cid) -> str | None:
        """The counsellor's YourCounselor booking page name (booking_settings, migration 007), when switched on."""
        with self._conn() as c:
            row = c.execute("select slug from booking_settings where clinician_id=%s and enabled",
                            (str(cid),)).fetchone()
        return row["slug"] if row else None

    _HANDOUT_COLS = ("script_id", "keyword", "language", "handout", "score", "guard", "pages", "skill_version",
                     "rules_version")

    def save_handout(self, cid, row: dict) -> dict:
        cols = self._HANDOUT_COLS
        vals = [json.dumps(row[c]) if c in ("handout", "score", "guard") else
                (str(row[c]) if c == "script_id" else row[c]) for c in cols]
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "script_id")
        with self._conn() as c:
            return c.execute(f"""insert into growth_handouts (clinician_id, {", ".join(cols)})
                                values (%s, {", ".join(["%s"] * len(cols))})
                                on conflict (script_id) do update set {updates}, updated_at=now()
                                where growth_handouts.clinician_id=excluded.clinician_id
                                returning *""", (str(cid), *vals)).fetchone()

    def get_handout(self, cid, hid=None, script_id=None) -> dict | None:
        with self._conn() as c:
            if hid is not None:
                return c.execute("select * from growth_handouts where id=%s and clinician_id=%s",
                                 (str(hid), str(cid))).fetchone()
            return c.execute("select * from growth_handouts where script_id=%s and clinician_id=%s",
                             (str(script_id), str(cid))).fetchone()

    def list_handouts(self, cid, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            return c.execute("""select * from growth_handouts where clinician_id=%s order by created_at desc
                                limit %s""", (str(cid), limit)).fetchall()

    def usage_rows(self, days: int) -> tuple[list, list, list, dict]:
        """For the admin's usage page (migrations 023, 025, 026): counts and tokens only, never content."""
        with self._conn() as c:
            calls = c.execute("""select clinician_id, skill, model, ok, input_tokens, output_tokens, created_at
                                 from growth_ai_calls where created_at > now() - make_interval(days => %s)""",
                              (days,)).fetchall()
            scripts = c.execute("""select clinician_id, created_at from growth_scripts
                                   where created_at > now() - make_interval(days => %s)""", (days,)).fetchall()
            guides = c.execute("""select clinician_id, created_at from growth_handouts
                                  where created_at > now() - make_interval(days => %s)""", (days,)).fetchall()
            # Growth credits (migrations 006, 027): pack credits left, soonest expiry, today's free one taken.
            packs = c.execute("""select clinician_id, sum(credits_total - credits_used - credits_reserved) as left_,
                                        min(expires_at) as expires from entitlements
                                 where plan = 'growth_pack' and status <> 'cancelled' and starts_at <= now()
                                   and (expires_at is null or expires_at > now())
                                   and credits_used + credits_reserved < credits_total
                                 group by clinician_id""").fetchall()
            free = {str(r["clinician_id"]) for r in c.execute(
                """select clinician_id from growth_daily_use
                   where day = (now() at time zone 'Asia/Kolkata')::date""").fetchall()}
            ids = {str(r["clinician_id"]) for r in [*calls, *scripts, *guides, *packs] if r["clinician_id"]} | free
            people = {str(r["id"]): {"name": r["full_name"], "email": r["email"]} for r in c.execute(
                """select k.id, k.full_name, u.email from clinicians k left join auth.users u on u.id = k.id
                   where k.id = any(%s::uuid[])""", (list(ids),)).fetchall()} if ids else {}
            for r in packs:
                people.setdefault(str(r["clinician_id"]), {}).update(
                    credits_left=int(r["left_"]), credits_expire=r["expires"].isoformat() if r["expires"] else None)
            for cid in free:
                people.setdefault(cid, {})["free_today_used"] = True
        return ([dict(r) for r in calls], [dict(r) for r in scripts], [dict(r) for r in guides], people)

    def activity_rows(self, days: int, limit: int = ACTIVITY_LIMIT) -> tuple[list[dict], dict]:
        """For the admin's list of every script, guide and video (migrations 025, 026, 028): who, what and when.
        Never any script, guide or caption text, and no file names."""
        with self._conn() as c:
            rows = c.execute("""
                select * from (
                  select 'script' as kind, s.id, s.clinician_id, s.created_at as at, s.topic_id = 'OWN-000' as own,
                         s.language, s.status, h.id is not null as guide, null::int as pages, null::text as mode
                    from growth_scripts s left join growth_handouts h on h.script_id = s.id
                   where s.created_at > now() - make_interval(days => %(d)s)
                  union all
                  select 'guide', h.id, h.clinician_id, h.created_at, null, h.language, null, null, h.pages, null
                    from growth_handouts h where h.created_at > now() - make_interval(days => %(d)s)
                  union all
                  select 'video', j.id, j.clinician_id, j.created_at, null, null, j.status, null, null, j.mode
                    from reel_jobs j where j.created_at > now() - make_interval(days => %(d)s)
                      and j.status <> 'awaiting_upload'
                ) a order by at desc limit %(n)s""", {"d": days, "n": limit}).fetchall()
            ids = list({str(r["clinician_id"]) for r in rows})
            people = {str(r["id"]): {"name": r["full_name"], "email": r["email"]} for r in c.execute(
                """select k.id, k.full_name, u.email from clinicians k left join auth.users u on u.id = k.id
                   where k.id = any(%s::uuid[])""", (ids,)).fetchall()} if ids else {}
        return [{k: v for k, v in dict(r).items() if v is not None} for r in rows], people

    def log_ai_call(self, e: dict) -> None:
        """Prompt, versions, model, tokens and time only (migration 023); never text."""
        with self._conn() as c:
            c.execute("""insert into growth_ai_calls (clinician_id, skill, skill_version, model, ok, input_tokens,
                           output_tokens, latency_ms) values (%s,%s,%s,%s,%s,%s,%s,%s)""",
                      (str(e["clinician_id"]) if e.get("clinician_id") else None, e["skill"], e["skill_version"],
                       str(e.get("model", "unknown"))[:80], bool(e.get("ok")), int(e.get("input_tokens", 0)),
                       int(e.get("output_tokens", 0)), int(e.get("latency_ms", 0))))


def _empty() -> dict:
    return {"kit": {}, "photo": None, "photo_type": None, "photo_version": 0,
            "logo": None, "logo_type": None, "logo_version": 0}


def _view(row: dict | None) -> dict:
    row = row or _empty()
    return {"kit": dict(row["kit"]), "has_photo": row["photo"] is not None, "photo_version": row["photo_version"],
            "has_logo": row["logo"] is not None, "logo_version": row["logo_version"]}
