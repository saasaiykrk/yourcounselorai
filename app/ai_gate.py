"""The AI safety gate (owner, 27 December 2026). docs/AI-LIMITS.md explains every rule for the admin.

Why: a failed AI request gives the counsellor's credits back, but the AI provider has already been paid for its tokens.
A bug (27 Dec 2026: Marathi scripts written and then lost on saving) or someone misusing an account could repeat that
without end. The gate stops it, says why, and tells the admin:

  * switches: each AI feature (scripts, guides, videos, consult) can be turned off for everyone in the web admin;
  * a counsellor's AI stops until tomorrow (India time) after `failures_per_day` failed requests; a support ticket is
    opened for them and the admin is alerted;
  * misuse: one AI request at a time per account, at most `burst_count` in `burst_minutes` per account and
    `network_count` in `network_minutes` per network; an account that hits those limits `misuse_hits` times in a day
    has its AI switched off until an admin switches it back on;
  * a pause for everyone: when at least `global_counsellors` different counsellors fail within `window_minutes` and
    `global_percent`% of all requests in that time failed, AI writing pauses for `pause_minutes`;
  * a daily spending ceiling (`daily_spend_inr`, 0 = none): AI writing pauses until midnight when today's estimated
    spend on our AI key reaches it. Counsellors' own keys (BYOK) don't count: they cost us nothing.

Every stop writes an admin alert (shown at the top of the web admin) and can be lifted there at once. Nothing here sees
or stores what was written: counts, times and short error codes only. The network is stored as a hash.
Standard library only; the database side is DbStore below, MemoryStore is for tests and DEV_MODE.
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

IST = timezone(timedelta(hours=5, minutes=30))
FEATURES = {"scripts": "AI scripts", "guides": "Free guides", "videos": "AI video edits", "consult": "Consult"}
WRITING = ("scripts", "guides")          # what the automatic pauses and the spending ceiling stop
DEFAULT_LIMITS = {
    "failures_per_day": 2, "burst_count": 10, "burst_minutes": 10, "network_count": 30, "network_minutes": 10,
    "misuse_hits": 3, "global_counsellors": 5, "global_percent": 50, "window_minutes": 15, "pause_minutes": 15,
    "daily_spend_inr": 2000,
}
LIMIT_RANGES = {
    "failures_per_day": (1, 50), "burst_count": (1, 200), "burst_minutes": (1, 120), "network_count": (1, 1000),
    "network_minutes": (1, 120), "misuse_hits": (1, 50), "global_counsellors": (1, 1000), "global_percent": (1, 100),
    "window_minutes": (1, 240), "pause_minutes": (1, 1440), "daily_spend_inr": (0, 10_000_000),
}
LIMIT_NAMES = {
    "failures_per_day": "Failed requests before a counsellor's AI stops for the day",
    "burst_count": "AI requests per account in the time below", "burst_minutes": "… minutes",
    "network_count": "AI requests per network in the time below", "network_minutes": "… minutes",
    "misuse_hits": "Times an account may hit those limits in a day before its AI is switched off",
    "global_counsellors": "Different counsellors failing before AI pauses for everyone",
    "global_percent": "… and at least this % of all requests failing", "window_minutes": "… within minutes",
    "pause_minutes": "Pause for everyone lasts (minutes)", "daily_spend_inr": "Daily AI spending ceiling, ₹ (0 = none)",
}
STALE_INFLIGHT = timedelta(minutes=3)    # a request that never finished (server restart) frees the slot

# What the counsellor sees (app mechanics, no clinical content).
REPORTED = ("Something went wrong on our side. We've reported this issue to our team and your credits are back. "
            "Please try again tomorrow.")
STOPPED_TODAY = ("AI writing is paused on your account for today because of repeated errors. We've reported this "
                 "issue to our team. Please try again tomorrow.")
MISUSE_OFF = ("AI on your account has been paused after a very large number of requests. Write to "
              "yourcounselor@fabeminds.com and we'll switch it back on.")
TOO_FAST = "That's a lot of requests in a few minutes. Please wait a few minutes and try again."
BUSY = "Your last request is still being written. Please wait for it to finish."
FEATURE_OFF = "{name} is switched off for a short while. Please try again later."
PAUSED = "AI writing is paused for a short while. Please try again after {at} (India time)."
PAUSED_TODAY = "AI writing is paused for today. Please try again tomorrow."


class GateRefused(Exception):
    """A request the gate stops. The API turns it into HTTP `status` with {"error": code, "message": message}."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def net_hash(ip: str | None) -> str | None:
    """The network, never stored as the address itself."""
    return hashlib.sha256(f"yc-net:{ip}".encode()).hexdigest()[:16] if ip else None


def ist_midnight(now: datetime) -> datetime:
    """The next midnight, India time (as UTC)."""
    local = now.astimezone(IST)
    return (local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).astimezone(timezone.utc)


def day_start(now: datetime) -> datetime:
    return ist_midnight(now) - timedelta(days=1)


def clean_limits(changes: dict, current: dict) -> dict:
    """The admin's new limits, checked. Raises ValueError listing what is wrong."""
    out, problems = dict(current), []
    for k, v in (changes or {}).items():
        if k not in DEFAULT_LIMITS:
            problems.append(f"{k}: not a limit")
            continue
        lo, hi = LIMIT_RANGES[k]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            problems.append(f"{LIMIT_NAMES[k]}: a whole number from {lo} to {hi}")
            continue
        out[k] = v
    if problems:
        raise ValueError("; ".join(problems))
    return out


def at_ist(t: datetime) -> str:
    return t.astimezone(IST).strftime("%I:%M %p").lstrip("0")


@dataclass
class Ticket:
    """One AI request in progress: what `finish` needs."""
    id: str
    feature: str
    cid: str
    own: bool


class Gate:
    """`store` keeps the state (MemoryStore or DbStore); `spend_today()` is today's estimated spend on our key in ₹;
    `on_alert(alert)` is told about every new alert (an email to support); `open_ticket(cid, feature, error)` opens
    the automatic support ticket."""

    def __init__(self, store, *, spend_today: Callable[[], float] = lambda: 0.0,
                 on_alert: Callable[[dict], None] = lambda a: None,
                 open_ticket: Callable[[str, str, str], None] = lambda cid, f, e: None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.store, self.spend_today, self.on_alert, self.open_ticket, self.clock = \
            store, spend_today, on_alert, open_ticket, clock

    # --- settings ------------------------------------------------------------------------------
    def settings(self) -> dict:
        s = self.store.settings() or {}
        limits = {**DEFAULT_LIMITS, **{k: v for k, v in (s.get("limits") or {}).items() if k in DEFAULT_LIMITS}}
        features = {f: bool((s.get("features") or {}).get(f, True)) for f in FEATURES}
        return {"limits": limits, "features": features}

    def _alert(self, kind: str, title: str, message: str, detail: dict | None = None) -> None:
        a = self.store.add_alert(kind, title, message, detail or {})
        try:
            self.on_alert(a)
        except Exception:     # noqa: BLE001 - an email failure never changes what the gate decided
            pass

    # --- before a request ----------------------------------------------------------------------
    def require_on(self, feature: str) -> None:
        """The admin's switch only (Consult, videos)."""
        if not self.settings()["features"].get(feature, True):
            raise GateRefused(503, "feature_off", FEATURE_OFF.format(name=FEATURES[feature]))

    def begin(self, feature: str, cid, ip: str | None = None, own: bool = False) -> Ticket:
        """Every check, then the slot for this account. Raises GateRefused."""
        now, cid = self.clock(), str(cid)
        st = self.settings()
        lim = st["limits"]
        if not st["features"].get(feature, True):
            raise GateRefused(503, "feature_off", FEATURE_OFF.format(name=FEATURES[feature]))
        if feature in WRITING:
            p = self.store.active_pause(now)
            if p and not (own and p["reason"] == "spend"):
                raise GateRefused(503, "ai_paused", PAUSED_TODAY if p["reason"] == "spend" else
                                  PAUSED.format(at=at_ist(p["until"])))
            if not own and lim["daily_spend_inr"] and self.spend_today() >= lim["daily_spend_inr"]:
                until = ist_midnight(now)
                self.store.add_pause("spend", until, {"ceiling": lim["daily_spend_inr"]})
                self._alert("spend", "Daily AI spending ceiling reached",
                            f"Today's AI spend reached the ceiling of ₹{lim['daily_spend_inr']:,}. AI writing is "
                            f"paused until midnight (India time). Raise the ceiling or press Resume now in AI status "
                            f"to start it again.", {"ceiling": lim["daily_spend_inr"]})
                raise GateRefused(503, "ai_paused", PAUSED_TODAY)
        b = self.store.active_block(cid, now)
        if b:
            raise GateRefused(429, "ai_stopped", MISUSE_OFF if b["reason"] == "misuse" else STOPPED_TODAY)
        net = net_hash(ip)
        too_many = self.store.count_started(cid=cid, since=now - timedelta(minutes=lim["burst_minutes"])) \
            >= lim["burst_count"]
        if not too_many and net:
            too_many = self.store.count_started(net=net, since=now - timedelta(minutes=lim["network_minutes"])) \
                >= lim["network_count"]
        if too_many:
            self.store.add_attempt(cid, feature, "limited", own, net, None, now)
            if self.store.count_outcome(cid, "limited", day_start(now)) >= lim["misuse_hits"]:
                self.store.add_block(cid, "misuse", None)
                self._alert("misuse", "An account's AI was switched off",
                            f"An account hit the request limits {lim['misuse_hits']} times today, so its AI is "
                            f"switched off until an admin switches it back on (AI status → Stopped accounts).",
                            {"clinician_id": cid})
                raise GateRefused(429, "ai_stopped", MISUSE_OFF)
            raise GateRefused(429, "too_fast", TOO_FAST)
        if not self.store.take_slot(cid, now, STALE_INFLIGHT):
            raise GateRefused(409, "busy", BUSY)
        aid = self.store.add_attempt(cid, feature, "started", own, net, None, now)
        return Ticket(aid, feature, cid, own)

    # --- after it ------------------------------------------------------------------------------
    def finish(self, t: Ticket, failed: bool, error: str | None = None, refused: bool = False) -> GateRefused | None:
        """Records how it ended. A failure may stop this counsellor for the day (returns what to tell them instead
        of the error) and may pause AI writing for everyone."""
        now = self.clock()
        self.store.free_slot(t.cid)
        outcome = "refused" if refused else "failed" if failed else "ok"
        self.store.end_attempt(t.id, outcome, (error or "")[:60] or None)
        if not failed or t.own:
            return None
        st = self.settings()
        lim = st["limits"]
        stop = None
        if self.store.count_outcome(t.cid, "failed", day_start(now), own=False) >= lim["failures_per_day"]:
            self.store.add_block(t.cid, "failures", ist_midnight(now))
            try:
                self.open_ticket(t.cid, t.feature, error or "failed")
            except Exception:  # noqa: BLE001 - the stop holds even if the ticket can't be written
                pass
            self._alert("counsellor_stopped", "A counsellor's AI stopped for today",
                        f"{lim['failures_per_day']} {FEATURES[t.feature].lower()} requests failed for one counsellor "
                        f"today (last error: {error or 'unknown'}). Their AI is paused until midnight and a support "
                        f"ticket was opened. Switch it back on in AI status once fixed.",
                        {"clinician_id": t.cid, "feature": t.feature, "error": error})
            stop = GateRefused(502, "ai_stopped_today", REPORTED)
        since = now - timedelta(minutes=lim["window_minutes"])
        failing, total, people = self.store.window(since)
        if people >= lim["global_counsellors"] and total and failing * 100 >= lim["global_percent"] * total \
                and not self.store.active_pause(now):
            until = now + timedelta(minutes=lim["pause_minutes"])
            detail = {"failed": failing, "total": total, "counsellors": people, "last_error": error}
            self.store.add_pause("failures", until, detail)
            self._alert("paused", "AI writing paused for everyone",
                        f"{failing} of {total} AI requests failed in {lim['window_minutes']} minutes, from {people} "
                        f"counsellors (last error: {error or 'unknown'}). AI writing is paused until {at_ist(until)} "
                        f"(India time) and restarts by itself. Use Test now in AI status to check the AI service.",
                        detail)
        return stop

    # --- the admin -----------------------------------------------------------------------------
    def status(self) -> dict:
        now = self.clock()
        st = self.settings()
        since = day_start(now)
        counts = self.store.today_counts(since)
        pause = self.store.active_pause(now)
        feats = []
        for f, name in FEATURES.items():
            on = st["features"][f]
            paused = bool(pause and f in WRITING)
            c = counts.get(f, {})
            feats.append({"id": f, "name": name, "on": on,
                          "state": "Off" if not on else "Paused" if paused else "Working",
                          "reason": (None if not on or not paused else
                                     "Daily spending ceiling reached" if pause["reason"] == "spend" else
                                     "Too many failures across counsellors"),
                          "until": pause["until"].isoformat() if paused else None,
                          "today": {"ok": c.get("ok", 0), "failed": c.get("failed", 0), "limited": c.get("limited", 0)}})
        try:
            spend = round(float(self.spend_today()), 2)
        except Exception:      # noqa: BLE001 - the page still opens
            spend = None
        return {"features": feats, "limits": st["limits"], "limit_names": LIMIT_NAMES,
                "spend_today_inr": spend, "pause": ({**pause, "until": pause["until"].isoformat()} if pause else None),
                "stopped": self.store.blocks(now)}

    def set_feature(self, feature: str, on: bool, actor) -> None:
        if feature not in FEATURES:
            raise ValueError("unknown feature")
        st = self.settings()
        self.store.save_settings(st["limits"], {**st["features"], feature: bool(on)}, actor)

    def set_limits(self, changes: dict, actor) -> dict:
        st = self.settings()
        limits = clean_limits(changes, st["limits"])
        self.store.save_settings(limits, st["features"], actor)
        return limits

    def resume(self, actor) -> None:
        self.store.clear_pauses(actor)

    def unblock(self, cid, actor) -> None:
        self.store.clear_blocks(str(cid), actor)


# --- storage ----------------------------------------------------------------------------------
class MemoryStore:
    """Tests and DEV_MODE."""

    def __init__(self):
        self._lock = threading.Lock()
        self._settings: dict | None = None
        self.attempts: dict[str, dict] = {}
        self.blocks_: list[dict] = []
        self.pauses: list[dict] = []
        self.alerts: list[dict] = []
        self.slots: dict[str, datetime] = {}

    def settings(self):
        return self._settings

    def save_settings(self, limits, features, actor):
        self._settings = {"limits": dict(limits), "features": dict(features)}

    def add_attempt(self, cid, feature, outcome, own, net, error, now):
        with self._lock:
            aid = str(uuid.uuid4())
            self.attempts[aid] = {"cid": cid, "feature": feature, "outcome": outcome, "own": own, "net": net,
                                  "error": error, "at": now}
            return aid

    def end_attempt(self, aid, outcome, error):
        with self._lock:
            if aid in self.attempts:
                self.attempts[aid].update(outcome=outcome, error=error)

    def count_started(self, *, since, cid=None, net=None):
        return sum(1 for a in list(self.attempts.values()) if a["at"] >= since and a["outcome"] != "limited"
                   and (cid is None or a["cid"] == cid) and (net is None or a["net"] == net))

    def count_outcome(self, cid, outcome, since, own=None):
        return sum(1 for a in list(self.attempts.values()) if a["cid"] == cid and a["outcome"] == outcome
                   and a["at"] >= since and (own is None or a["own"] == own))

    def window(self, since):
        rows = [a for a in list(self.attempts.values()) if a["at"] >= since and not a["own"]
                and a["outcome"] in ("ok", "failed") and a["feature"] in WRITING]
        failed = [a for a in rows if a["outcome"] == "failed"]
        return len(failed), len(rows), len({a["cid"] for a in failed})

    def today_counts(self, since):
        out: dict = {}
        for a in list(self.attempts.values()):
            if a["at"] >= since:
                out.setdefault(a["feature"], {}).setdefault(a["outcome"], 0)
                out[a["feature"]][a["outcome"]] += 1
        return out

    def take_slot(self, cid, now, stale):
        with self._lock:
            t = self.slots.get(cid)
            if t and now - t < stale:
                return False
            self.slots[cid] = now
            return True

    def free_slot(self, cid):
        with self._lock:
            self.slots.pop(cid, None)

    def add_block(self, cid, reason, until):
        self.blocks_.append({"clinician_id": cid, "reason": reason, "until": until, "cleared": False})

    def active_block(self, cid, now):
        return next((b for b in self.blocks_ if b["clinician_id"] == cid and not b["cleared"]
                     and (b["until"] is None or b["until"] > now)), None)

    def blocks(self, now):
        return [{"clinician_id": b["clinician_id"], "reason": b["reason"],
                 "until": b["until"].isoformat() if b["until"] else None, "name": None, "email": None}
                for b in self.blocks_ if not b["cleared"] and (b["until"] is None or b["until"] > now)]

    def clear_blocks(self, cid, actor):
        for b in self.blocks_:
            if b["clinician_id"] == cid:
                b["cleared"] = True
        for a in self.attempts.values():
            if a["cid"] == cid and a["outcome"] in ("failed", "limited"):
                a["outcome"] = "cleared"

    def add_pause(self, reason, until, detail):
        self.pauses.append({"reason": reason, "until": until, "detail": detail, "cleared": False})

    def active_pause(self, now):
        return next(({"reason": p["reason"], "until": p["until"], "detail": p["detail"]} for p in self.pauses
                     if not p["cleared"] and p["until"] > now), None)

    def clear_pauses(self, actor):
        for p in self.pauses:
            p["cleared"] = True
        blocked = {b["clinician_id"] for b in self.blocks_ if not b["cleared"]}
        for a in self.attempts.values():
            if a["outcome"] == "failed" and a["feature"] in WRITING and a["cid"] not in blocked:
                a["outcome"] = "cleared"

    def add_alert(self, kind, title, message, detail):
        a = {"id": str(uuid.uuid4()), "kind": kind, "title": title, "message": message, "detail": detail,
             "created_at": datetime.now(timezone.utc).isoformat(), "dismissed": False}
        self.alerts.append(a)
        return a

    def open_alerts(self):
        return [a for a in reversed(self.alerts) if not a["dismissed"]]

    def dismiss_alert(self, aid, actor):
        for a in self.alerts:
            if a["id"] == aid:
                a["dismissed"] = True


class DbStore:
    """Postgres (migration 038). `conn()` is db._conn."""

    def __init__(self, conn):
        self._conn = conn

    def settings(self):
        with self._conn() as c:
            row = c.execute("select limits, features from ai_gate_settings where id=1").fetchone()
        return row

    def save_settings(self, limits, features, actor):
        with self._conn() as c:
            c.execute("""insert into ai_gate_settings (id, limits, features, updated_by, updated_at)
                         values (1, %s, %s, %s, now())
                         on conflict (id) do update set limits=excluded.limits, features=excluded.features,
                           updated_by=excluded.updated_by, updated_at=now()""",
                      (json.dumps(limits), json.dumps(features), _uuid(actor)))
            c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,'ai_gate',null,%s)",
                      (_uuid(actor), json.dumps({"limits": limits, "features": features})))

    def add_attempt(self, cid, feature, outcome, own, net, error, now):
        with self._conn() as c:
            return str(c.execute("""insert into ai_attempts (clinician_id, feature, outcome, own_key, net, error, created_at)
                                    values (%s,%s,%s,%s,%s,%s,%s) returning id""",
                                 (cid, feature, outcome, own, net, error, now)).fetchone()["id"])

    def end_attempt(self, aid, outcome, error):
        with self._conn() as c:
            c.execute("update ai_attempts set outcome=%s, error=%s, finished_at=now() where id=%s",
                      (outcome, error, aid))

    def count_started(self, *, since, cid=None, net=None):
        col, val = ("clinician_id", cid) if cid is not None else ("net", net)
        with self._conn() as c:
            return c.execute(f"""select count(*) n from ai_attempts where {col}=%s and created_at >= %s
                                 and outcome <> 'limited'""", (val, since)).fetchone()["n"]

    def count_outcome(self, cid, outcome, since, own=None):
        with self._conn() as c:
            return c.execute("""select count(*) n from ai_attempts where clinician_id=%s and outcome=%s
                                and created_at >= %s and (%s::boolean is null or own_key = %s::boolean)""",
                             (cid, outcome, since, own, own)).fetchone()["n"]

    def window(self, since):
        with self._conn() as c:
            r = c.execute("""select count(*) filter (where outcome='failed') failed, count(*) total,
                                    count(distinct clinician_id) filter (where outcome='failed') people
                             from ai_attempts where created_at >= %s and not own_key
                               and outcome in ('ok','failed') and feature in ('scripts','guides')""",
                          (since,)).fetchone()
        return r["failed"], r["total"], r["people"]

    def today_counts(self, since):
        with self._conn() as c:
            rows = c.execute("""select feature, outcome, count(*) n from ai_attempts where created_at >= %s
                                group by feature, outcome""", (since,)).fetchall()
        out: dict = {}
        for r in rows:
            out.setdefault(r["feature"], {})[r["outcome"]] = r["n"]
        return out

    def take_slot(self, cid, now, stale):
        with self._conn() as c:
            return c.execute("""insert into ai_inflight (clinician_id, started_at) values (%s, %s)
                                on conflict (clinician_id) do update set started_at=excluded.started_at
                                  where ai_inflight.started_at < %s
                                returning clinician_id""", (cid, now, now - stale)).fetchone() is not None

    def free_slot(self, cid):
        with self._conn() as c:
            c.execute("delete from ai_inflight where clinician_id=%s", (cid,))

    def add_block(self, cid, reason, until):
        with self._conn() as c:
            c.execute("insert into ai_blocks (clinician_id, reason, until) values (%s,%s,%s)", (cid, reason, until))

    def active_block(self, cid, now):
        with self._conn() as c:
            return c.execute("""select reason, until from ai_blocks where clinician_id=%s and cleared_at is null
                                and (until is null or until > %s) order by created_at desc limit 1""",
                             (cid, now)).fetchone()

    def blocks(self, now):
        with self._conn() as c:
            rows = c.execute("""select b.clinician_id, b.reason, b.until, b.created_at, cl.full_name name, u.email
                                from ai_blocks b left join clinicians cl on cl.id = b.clinician_id
                                left join auth.users u on u.id = b.clinician_id
                                where b.cleared_at is null and (b.until is null or b.until > %s)
                                order by b.created_at desc limit 200""", (now,)).fetchall()
        return [{"clinician_id": str(r["clinician_id"]), "reason": r["reason"],
                 "until": r["until"].isoformat() if r["until"] else None, "name": r["name"], "email": r["email"],
                 "since": r["created_at"].isoformat()} for r in rows]

    def clear_blocks(self, cid, actor):
        with self._conn() as c:
            c.execute("""update ai_blocks set cleared_at=now(), cleared_by=%s where clinician_id=%s
                         and cleared_at is null""", (_uuid(actor), cid))
            # A fresh start today: the failures that led to the stop don't count again.
            c.execute("""update ai_attempts set outcome='cleared' where clinician_id=%s
                         and outcome in ('failed','limited') and created_at > now() - interval '1 day'""", (cid,))

    def add_pause(self, reason, until, detail):
        with self._conn() as c:
            c.execute("insert into ai_pauses (reason, until, detail) values (%s,%s,%s)",
                      (reason, until, json.dumps(detail)))

    def active_pause(self, now):
        with self._conn() as c:
            return c.execute("""select reason, until, detail from ai_pauses where cleared_at is null and until > %s
                                order by created_at desc limit 1""", (now,)).fetchone()

    def clear_pauses(self, actor):
        with self._conn() as c:
            c.execute("update ai_pauses set cleared_at=now(), cleared_by=%s where cleared_at is null and until > now()",
                      (_uuid(actor),))
            # The failures that caused the pause don't trigger it again at once.
            c.execute("""update ai_attempts set outcome='cleared' where outcome='failed'
                         and created_at > now() - interval '1 day' and feature in ('scripts','guides')
                         and clinician_id not in (select clinician_id from ai_blocks where cleared_at is null)""")

    def add_alert(self, kind, title, message, detail):
        with self._conn() as c:
            r = c.execute("""insert into admin_alerts (kind, title, message, detail) values (%s,%s,%s,%s)
                             returning id, created_at""", (kind, title, message, json.dumps(detail))).fetchone()
        return {"id": str(r["id"]), "kind": kind, "title": title, "message": message, "detail": detail,
                "created_at": r["created_at"].isoformat()}

    def open_alerts(self):
        with self._conn() as c:
            rows = c.execute("""select id, kind, title, message, detail, created_at from admin_alerts
                                where dismissed_at is null order by created_at desc limit 50""").fetchall()
        return [{**r, "id": str(r["id"]), "created_at": r["created_at"].isoformat()} for r in rows]

    def dismiss_alert(self, aid, actor):
        with self._conn() as c:
            c.execute("update admin_alerts set dismissed_at=now(), dismissed_by=%s where id=%s",
                      (_uuid(actor), str(aid)))


def _uuid(v):
    try:
        return str(uuid.UUID(str(v)))
    except (ValueError, TypeError):
        return None
