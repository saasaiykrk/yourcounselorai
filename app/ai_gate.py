"""The AI safety gate (owner, 27 December 2026). docs/AI-LIMITS.md explains every rule for the admin.

Why: a failed AI request gives the counsellor's credits back, but the AI provider (or our video worker) has already
been paid. A bug (27 Dec 2026: Marathi scripts written and then lost on saving) or someone misusing an account could
repeat that without end. The gate stops it, says why, and tells the admin:

  * switches: each AI feature (scripts, guides, videos, consult) can be turned off for everyone in the web admin;
  * a counsellor's AI (scripts, guides, Consult) stops after `failures_per_day` failed requests in a day, their video
    edits after `video_failures_per_day` failed videos; a support ticket opens for them and the stop lifts as soon as
    that ticket is resolved (or an admin switches them back on). Never "come back tomorrow";
  * misuse: one AI request at a time per account (one for writing, one for Consult), at most `burst_count` in
    `burst_minutes` per account and `network_count` in `network_minutes` per network; an account that hits those
    limits `misuse_hits` times in a day has all its AI switched off until an admin switches it back on;
  * a pause for everyone: when at least `global_counsellors` different counsellors fail within `window_minutes` and
    `global_percent`% of all requests failed, AI (scripts, guides, Consult) pauses until an admin presses Resume now;
    videos the same with `video_global_counsellors`;
  * a daily spending ceiling for all AI on our key (`daily_spend_inr`, 0 = none) and a daily ceiling of video minutes
    (`video_minutes_per_day`, 0 = none). Counsellors' own keys (BYOK) don't count. "Allow for today" lifts either one
    for the rest of the day; it resets at midnight India time.

Every stop shows in the web admin (System health, AI status) with a button to fix it, and writes an alert. Nothing here
sees or stores what was written: counts, times and short error codes only. The network is stored as a hash.
Standard library only; the database side is DbStore and DbVideos below, MemoryStore is for tests and DEV_MODE.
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
SCOPE = {"scripts": "ai", "guides": "ai", "consult": "ai", "videos": "videos"}
SCOPE_FEATURES = {"ai": ("scripts", "guides", "consult"), "videos": ("videos",)}
SCOPE_NAMES = {"ai": "AI (scripts, guides and Consult)", "videos": "AI video edits", "all": "All AI"}
BURST_FEATURES = ("scripts", "guides")                                       # counted by the request limits
LANE = {"scripts": "writing", "guides": "writing", "consult": "consult"}      # one request at a time per lane
DEFAULT_LIMITS = {
    "failures_per_day": 2, "video_failures_per_day": 2,
    "burst_count": 10, "burst_minutes": 10, "network_count": 30, "network_minutes": 10, "misuse_hits": 3,
    "global_counsellors": 5, "video_global_counsellors": 3, "global_percent": 50, "window_minutes": 15,
    "daily_spend_inr": 2000, "video_minutes_per_day": 300, "remind_hours": 4,
    "alert_emails_per_hour": 5, "public_blocks_alert": 100,
}
LIMIT_RANGES = {
    "failures_per_day": (1, 50), "video_failures_per_day": (1, 50), "burst_count": (1, 200), "burst_minutes": (1, 120),
    "network_count": (1, 1000), "network_minutes": (1, 120), "misuse_hits": (1, 50), "global_counsellors": (1, 1000),
    "video_global_counsellors": (1, 1000), "global_percent": (1, 100), "window_minutes": (1, 240),
    "daily_spend_inr": (0, 10_000_000), "video_minutes_per_day": (0, 100_000), "remind_hours": (1, 72),
    "alert_emails_per_hour": (1, 60), "public_blocks_alert": (1, 1_000_000),
}
LIMIT_NAMES = {
    "failures_per_day": "Failed AI requests (scripts, guides, Consult) before a counsellor's AI stops",
    "video_failures_per_day": "Failed videos before a counsellor's video edits stop",
    "burst_count": "AI requests per account in the time below", "burst_minutes": "… minutes",
    "network_count": "AI requests per network in the time below", "network_minutes": "… minutes",
    "misuse_hits": "Times an account may hit those limits in a day before its AI is switched off",
    "global_counsellors": "Different counsellors failing before AI pauses for everyone",
    "video_global_counsellors": "Different counsellors' videos failing before video edits pause for everyone",
    "global_percent": "… and at least this % of all requests failing", "window_minutes": "… within minutes",
    "daily_spend_inr": "Daily AI spending ceiling, ₹ (0 = none)",
    "video_minutes_per_day": "Video minutes a day for everyone (0 = none)",
    "remind_hours": "Hours a stopped counsellor waits before the ticket turns Urgent and support is reminded",
    "alert_emails_per_hour": "Alert emails an hour at most (the rest go in one summary)",
    "public_blocks_alert": "Blocked sign-up and booking requests a day before it shows red (bots)",
}
STALE_INFLIGHT = timedelta(minutes=3)    # a request that never finished (server restart) frees the slot
WARN_AT = 0.8                            # amber at 80% of a ceiling
KEEP_DAYS = 90                           # ai_attempts older than this are deleted

# What the counsellor sees (app mechanics, no clinical content). Never "come back tomorrow" (owner, 27 Dec 2026).
TECH_ISSUE = ("We're facing a technical issue on our servers. Our team is already working on it and it will be fixed "
              "soon. Your credits are back.")
MISUSE_OFF = ("AI on your account has been paused after a very large number of requests. Write to "
              "yourcounselor@fabeminds.com and we'll switch it back on.")
TOO_FAST = "That's a lot of requests in a few minutes. Please wait a few minutes and try again."
BUSY = "Your last request is still being written. Please wait for it to finish."


class GateRefused(Exception):
    """A request the gate stops. The API turns it into HTTP `status` with {"error": code, "message": message}."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def tech_issue(code: str = "ai_paused") -> GateRefused:
    return GateRefused(503, code, TECH_ISSUE)


def net_hash(ip: str | None) -> str | None:
    """The network, never stored as the address itself."""
    return hashlib.sha256(f"yc-net:{ip}".encode()).hexdigest()[:16] if ip else None


def ist_midnight(now: datetime) -> datetime:
    """The next midnight, India time (as UTC)."""
    local = now.astimezone(IST)
    return (local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).astimezone(timezone.utc)


def day_start(now: datetime) -> datetime:
    return ist_midnight(now) - timedelta(days=1)


def ist_day(now: datetime) -> str:
    return now.astimezone(IST).date().isoformat()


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


def waited(since: datetime | None, now: datetime) -> str:
    if since is None:
        return ""
    mins = max(0, int((now - since).total_seconds() // 60))
    return f"{mins} min" if mins < 60 else f"{mins // 60} h {mins % 60} min"


def _dt(v):
    if v is None or isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v))


@dataclass
class Ticket:
    """One AI request in progress: what `finish` needs."""
    id: str
    feature: str
    cid: str
    own: bool


class Gate:
    """`store` keeps the state (MemoryStore or DbStore); `spend_today()` is today's estimated AI spend on our key in ₹;
    `videos` (DbVideos) reads how video edits went; `on_alert(alert)` is told about every new alert;
    `open_ticket(cid, feature, error) -> ticket id` opens the automatic support ticket; `on_remind(block)` turns a
    ticket Urgent and reminds support; `on_flush()` sends alert emails held back by the hourly limit."""

    def __init__(self, store, *, spend_today: Callable[[], float] = lambda: 0.0, videos=None,
                 on_alert: Callable[[dict], None] = lambda a: None,
                 open_ticket: Callable[[str, str, str], str | None] = lambda cid, f, e: None,
                 on_remind: Callable[[dict], None] = lambda b: None, on_flush: Callable[[], None] = lambda: None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.store, self.spend_today, self.videos, self.on_alert, self.open_ticket = \
            store, spend_today, videos, on_alert, open_ticket
        self.on_remind, self.on_flush, self.clock = on_remind, on_flush, clock
        self._swept: datetime | None = None
        self._pruned: datetime | None = None

    # --- settings ------------------------------------------------------------------------------
    def settings(self) -> dict:
        s = self.store.settings() or {}
        limits = {**DEFAULT_LIMITS, **{k: v for k, v in (s.get("limits") or {}).items() if k in DEFAULT_LIMITS}}
        features = {f: bool((s.get("features") or {}).get(f, True)) for f in FEATURES}
        return {"limits": limits, "features": features, "overrides": dict(s.get("overrides") or {})}

    def _save(self, st: dict, actor) -> None:
        self.store.save_settings(st["limits"], st["features"], st["overrides"], actor)

    def _alert(self, kind: str, key: str, title: str, message: str, detail: dict | None = None) -> None:
        a = self.store.add_alert(kind, key, title, message, detail or {})
        if a is None:            # the same alert is already open
            return
        try:
            self.on_alert(a)
        except Exception:     # noqa: BLE001 - an email failure never changes what the gate decided
            pass

    def _spend(self) -> float | None:
        try:
            return float(self.spend_today())
        except Exception:      # noqa: BLE001 - spend can't be read: no ceiling rather than no AI
            return None

    def _minutes(self, now) -> float:
        try:
            return float(self.videos.minutes_today(day_start(now))) if self.videos else 0.0
        except Exception:      # noqa: BLE001
            return 0.0

    # --- before a request ----------------------------------------------------------------------
    def require_on(self, feature: str) -> None:
        """The admin's switch only."""
        if not self.settings()["features"].get(feature, True):
            raise tech_issue("feature_off")

    def begin(self, feature: str, cid, ip: str | None = None, own: bool = False, minutes: float = 0.0) -> Ticket:
        """Every check, then the slot for this account. Raises GateRefused."""
        now, cid = self.clock(), str(cid)
        st = self.settings()
        lim, scope, today = st["limits"], SCOPE[feature], ist_day(now)
        if not st["features"].get(feature, True):
            raise tech_issue("feature_off")
        self.sweep()
        if self.store.active_pause(scope):
            raise tech_issue("ai_paused")
        if scope == "ai" and not own and lim["daily_spend_inr"] and st["overrides"].get("spend") != today:
            spend = self._spend()
            if spend is not None and spend >= lim["daily_spend_inr"]:
                self._alert("spend", f"spend:{today}", "Daily AI spending ceiling reached",
                            f"Today's AI spend reached the ceiling of ₹{lim['daily_spend_inr']:,}. AI (scripts, "
                            f"guides, Consult) is paused for counsellors without their own key. Press Allow for "
                            f"today or raise the ceiling in AI status. It resets at midnight (India time).",
                            {"ceiling": lim["daily_spend_inr"]})
                raise tech_issue("ai_paused")
        if scope == "videos" and lim["video_minutes_per_day"] and st["overrides"].get("minutes") != today:
            if self._minutes(now) + minutes > lim["video_minutes_per_day"]:
                self._alert("minutes", f"minutes:{today}", "Daily video minutes reached",
                            f"Today's video edits reached {lim['video_minutes_per_day']} minutes. New video edits "
                            f"wait. Press Allow for today or raise the limit in AI status. It resets at midnight "
                            f"(India time).", {"limit": lim["video_minutes_per_day"]})
                raise tech_issue("ai_paused")
        if scope == "videos":
            self._video_counsellor(cid, now, lim)
        b = self.store.active_block(cid, scope)
        if b:
            if b["reason"] == "misuse":
                raise GateRefused(429, "ai_stopped", MISUSE_OFF)
            raise tech_issue("ai_stopped")
        net = net_hash(ip)
        # Consult isn't counted here: a guided consultation is many quick answers, one at a time (its lane), and
        # Consult has its own daily limit. Videos are limited by minutes.
        too_many = False
        if feature in BURST_FEATURES:
            too_many = self.store.count_started(cid=cid, since=now - timedelta(minutes=lim["burst_minutes"]),
                                                features=BURST_FEATURES) >= lim["burst_count"]
            if not too_many and net:
                too_many = self.store.count_started(net=net, since=now - timedelta(minutes=lim["network_minutes"]),
                                                    features=BURST_FEATURES) >= lim["network_count"]
        if too_many:
            self.store.add_attempt(cid, feature, "limited", own, net, None, now, 0)
            if self.store.count_outcome(cid, "limited", day_start(now)) >= lim["misuse_hits"]:
                self.store.add_block(cid, "all", "misuse", None)
                self._alert("misuse", f"misuse:{cid}", "An account's AI was switched off",
                            f"An account hit the request limits {lim['misuse_hits']} times today, so all its AI is "
                            f"switched off until an admin switches it back on (AI status → Stopped accounts).",
                            {"clinician_id": cid})
                raise GateRefused(429, "ai_stopped", MISUSE_OFF)
            raise GateRefused(429, "too_fast", TOO_FAST)
        lane = LANE.get(feature)
        if lane and not self.store.take_slot(cid, lane, now, STALE_INFLIGHT):
            raise GateRefused(409, "busy", BUSY)
        aid = self.store.add_attempt(cid, feature, "started", own, net, None, now, round(float(minutes), 2))
        return Ticket(aid, feature, cid, own)

    # --- after it ------------------------------------------------------------------------------
    def finish(self, t: Ticket, failed: bool, error: str | None = None, refused: bool = False) -> GateRefused | None:
        """Records how it ended. A failure may stop this counsellor (returns what to tell them instead of the error)
        and may pause AI for everyone."""
        now = self.clock()
        lane = LANE.get(t.feature)
        if lane:
            self.store.free_slot(t.cid, lane)
        outcome = "refused" if refused else "failed" if failed else "ok"
        self.store.end_attempt(t.id, outcome, (error or "")[:60] or None)
        if not failed or t.own:
            return None
        lim = self.settings()["limits"]
        scope = SCOPE[t.feature]
        feats = SCOPE_FEATURES[scope]
        stop = None
        if self.store.count_outcome(t.cid, "failed", day_start(now), own=False, features=feats) \
                >= lim["failures_per_day"] and not self.store.active_block(t.cid, scope):
            self._stop(t.cid, scope, t.feature, error or "failed", lim["failures_per_day"])
            stop = tech_issue("ai_stopped")
        since = now - timedelta(minutes=lim["window_minutes"])
        failing, total, people = self.store.window(since, feats)
        if people >= lim["global_counsellors"] and total and failing * 100 >= lim["global_percent"] * total \
                and not self.store.active_pause(scope):
            self._pause(scope, failing, total, people, lim["window_minutes"], error)
        return stop

    def _stop(self, cid: str, scope: str, feature: str, error: str, n: int) -> None:
        try:
            ticket_id = self.open_ticket(cid, feature, error)
        except Exception:  # noqa: BLE001 - the stop holds even if the ticket can't be written
            ticket_id = None
        self.store.add_block(cid, scope, "failures", ticket_id)
        self._alert("counsellor_stopped", f"stopped:{cid}:{scope}", f"A counsellor's {SCOPE_NAMES[scope]} stopped",
                    f"{n} {FEATURES[feature].lower()} requests failed for one counsellor today (last error: {error}). "
                    f"They see \"a technical issue, our team is working on it\". It lifts as soon as their automatic "
                    f"ticket is resolved in the Support portal, or you press Switch back on.",
                    {"clinician_id": cid, "scope": scope, "error": error, "ticket_id": ticket_id})

    def _pause(self, scope: str, failing: int, total: int, people: int, window: int, error: str | None) -> None:
        detail = {"failed": failing, "total": total, "counsellors": people, "last_error": error}
        pid = self.store.add_pause(scope, "failures", detail)
        self._alert("paused", f"pause:{scope}:{pid}", f"{SCOPE_NAMES[scope]} paused for everyone",
                    f"{failing} of {total} requests failed in {window} minutes, from {people} counsellors (last "
                    f"error: {error or 'unknown'}). Counsellors see \"a technical issue, our team is working on it\". "
                    f"Press Test now in AI status; when it works, press Resume now.", detail)

    # --- checks that don't wait for a request (videos, reminders, clean-up) ------------------------
    def sweep(self, force: bool = False) -> None:
        """Video stops and pauses (from how video edits went), reminders for long stops, old records, held-back
        alert emails. At most once a minute unless forced (the cron and the admin pages force it)."""
        now = self.clock()
        if not force and self._swept and now - self._swept < timedelta(seconds=60):
            return
        self._swept = now
        lim = self.settings()["limits"]
        try:
            self._sweep_videos(now, lim)
        except Exception:      # noqa: BLE001 - one part failing never stops the rest
            pass
        try:
            for b in self.store.blocks():
                since = _dt(b.get("since"))
                if b["reason"] == "failures" and not b.get("reminded") and since \
                        and now - since >= timedelta(hours=lim["remind_hours"]):
                    self.store.mark_reminded(b["id"])
                    self.on_remind(b)
        except Exception:      # noqa: BLE001
            pass
        if not self._pruned or now - self._pruned > timedelta(hours=24):
            self._pruned = now
            try:
                self.store.prune(now - timedelta(days=KEEP_DAYS))
            except Exception:  # noqa: BLE001
                pass
        try:
            self.on_flush()
        except Exception:      # noqa: BLE001
            pass

    def _video_counsellor(self, cid, now, lim) -> None:
        """Stops this counsellor's video edits after too many failed videos today (since they were last switched
        back on)."""
        if not self.videos or self.store.active_block(cid, "videos"):
            return
        start = day_start(now)
        try:
            since = max(start, _dt(self.store.last_cleared(cid, "videos")) or start)
            n = self.videos.failed_since(cid, since)
        except Exception:      # noqa: BLE001
            return
        if n >= lim["video_failures_per_day"]:
            self._stop(cid, "videos", "videos", "video_failed", n)

    def _sweep_videos(self, now, lim) -> None:
        if not self.videos:
            return
        for cid, n in self.videos.failed_counts(day_start(now)).items():
            if n >= lim["video_failures_per_day"]:
                self._video_counsellor(cid, now, lim)
        if not self.store.active_pause("videos"):
            since = now - timedelta(minutes=lim["window_minutes"])
            since = max(since, _dt(self.store.last_pause_cleared("videos")) or since)
            failing, total, people = self.videos.window(since)
            if people >= lim["video_global_counsellors"] and total and \
                    failing * 100 >= lim["global_percent"] * total:
                self._pause("videos", failing, total, people, lim["window_minutes"], "video_failed")

    # --- the admin -----------------------------------------------------------------------------
    def status(self, server: dict | None = None) -> dict:
        self.sweep(force=True)
        now = self.clock()
        st = self.settings()
        lim, today = st["limits"], ist_day(now)
        counts = self.store.today_counts(day_start(now))
        if self.videos:
            try:
                counts["videos"] = self.videos.today(day_start(now))
            except Exception:  # noqa: BLE001
                pass
        pauses = {s: self.store.active_pause(s) for s in ("ai", "videos")}
        spend = self._spend()
        minutes = round(self._minutes(now), 1)
        spend_hit = bool(lim["daily_spend_inr"] and spend is not None and spend >= lim["daily_spend_inr"]
                         and st["overrides"].get("spend") != today)
        minutes_hit = bool(lim["video_minutes_per_day"] and minutes >= lim["video_minutes_per_day"]
                           and st["overrides"].get("minutes") != today)
        feats = []
        for f, name in FEATURES.items():
            on, scope = st["features"][f], SCOPE[f]
            reason = (None if not on else
                      "Too many failures across counsellors" if pauses[scope] else
                      "Daily spending ceiling reached" if scope == "ai" and spend_hit else
                      "Daily video minutes reached" if scope == "videos" and minutes_hit else None)
            c = counts.get(f, {})
            feats.append({"id": f, "name": name, "on": on, "scope": scope,
                          "state": "Off" if not on else "Paused" if reason else "Working", "reason": reason,
                          "since": (pauses[scope] or {}).get("since"),
                          "today": {"ok": c.get("ok", 0), "failed": c.get("failed", 0),
                                    "limited": c.get("limited", 0)}})
        stopped = self.store.blocks()
        public = self.store.public_blocks(today)
        out = {"features": feats, "limits": lim, "limit_names": LIMIT_NAMES, "overrides": st["overrides"],
               "spend_today_inr": None if spend is None else round(spend, 2), "spend_hit": spend_hit,
               "video_minutes_today": minutes, "minutes_hit": minutes_hit,
               "pauses": {s: _iso(p) for s, p in pauses.items()}, "stopped": [_iso(b) for b in stopped],
               "public_blocks_today": public, "server": server or {}}
        out["health"] = self._health(out, now)
        return out

    def _health(self, s: dict, now) -> list[dict]:
        """What the admin must look at, red first, then amber. Each item says what, why, since when and what to do."""
        lim, red, amber = s["limits"], [], []
        for f in s["features"]:
            if not f["on"]:
                red.append({"level": "red", "kind": "feature_off", "title": f"{f['name']} is switched off for everyone",
                            "message": "Counsellors see \"a technical issue, our team is working on it\".",
                            "action": {"label": "Switch on", "do": "feature", "feature": f["id"], "on": True}})
        for scope, p in s["pauses"].items():
            if p:
                d = p.get("detail") or {}
                red.append({"level": "red", "kind": "paused", "since": p.get("since"),
                            "title": f"{SCOPE_NAMES[scope]} paused for everyone: too many failures",
                            "message": f"{d.get('failed', '?')} of {d.get('total', '?')} requests failed, from "
                                       f"{d.get('counsellors', '?')} counsellors (last error: "
                                       f"{d.get('last_error') or 'unknown'}). Press Test now in AI status; when it "
                                       f"works, press Resume now.",
                            "action": {"label": "Resume now", "do": "resume", "scope": scope}})
        spend, cap = s["spend_today_inr"], lim["daily_spend_inr"]
        if s["spend_hit"]:
            red.append({"level": "red", "kind": "spend", "title": "Daily AI spending ceiling reached",
                        "message": f"₹{spend:,.0f} of ₹{cap:,} today. AI (scripts, guides, Consult) is paused for "
                                   f"counsellors without their own key until midnight, unless you allow it.",
                        "action": {"label": "Allow for today", "do": "override", "what": "spend"},
                        "action2": {"label": "Change the ceiling", "do": "limits"}})
        elif cap and spend is not None and spend >= WARN_AT * cap and s["overrides"].get("spend") != ist_day(now):
            amber.append({"level": "amber", "kind": "spend", "title": "AI spend is close to today's ceiling",
                          "message": f"₹{spend:,.0f} of ₹{cap:,}. At the ceiling, AI pauses until midnight.",
                          "action": {"label": "Change the ceiling", "do": "limits"}})
        mins, mcap = s["video_minutes_today"], lim["video_minutes_per_day"]
        if s["minutes_hit"]:
            red.append({"level": "red", "kind": "minutes", "title": "Daily video minutes reached",
                        "message": f"{mins:g} of {mcap} minutes today. New video edits wait until midnight, unless "
                                   f"you allow it.",
                        "action": {"label": "Allow for today", "do": "override", "what": "minutes"},
                        "action2": {"label": "Change the limit", "do": "limits"}})
        elif mcap and mins >= WARN_AT * mcap and s["overrides"].get("minutes") != ist_day(now):
            amber.append({"level": "amber", "kind": "minutes", "title": "Video minutes are close to today's limit",
                          "message": f"{mins:g} of {mcap} minutes. At the limit, new video edits wait.",
                          "action": {"label": "Change the limit", "do": "limits"}})
        for b in s["stopped"]:
            who = b.get("name") or b.get("email") or b["clinician_id"][:8]
            since = _dt(b.get("since"))
            if b["reason"] == "misuse":
                msg = "Very many requests in a short time (possible misuse). Off until you switch it back on."
            else:
                msg = (f"Repeated failures. Waiting {waited(since, now)}. It lifts when their ticket is resolved in "
                       f"the Support portal.")
            red.append({"level": "red", "kind": "stopped", "since": b.get("since"),
                        "title": f"{who}: {SCOPE_NAMES.get(b['scope'], 'AI')} stopped", "message": msg,
                        "action": {"label": "Switch back on", "do": "unblock", "clinician_id": b["clinician_id"],
                                   "scope": b["scope"]},
                        "action2": ({"label": "Open ticket", "do": "ticket", "ticket_id": b["ticket_id"]}
                                    if b.get("ticket_id") else None)})
        blocked = sum(s["public_blocks_today"].values())
        if blocked >= lim["public_blocks_alert"]:
            red.append({"level": "red", "kind": "bots", "title": "Many blocked sign-up or booking requests today",
                        "message": f"{blocked} requests were refused by the per-network limits (usually bots). "
                                   f"Genuine users who are refused can still write to support.", "action": None})
        elif blocked >= max(1, lim["public_blocks_alert"] // 5):
            amber.append({"level": "amber", "kind": "bots", "title": "Some sign-up or booking requests were blocked",
                          "message": f"{blocked} today by the per-network limits.", "action": None})
        return red + amber

    def set_feature(self, feature: str, on: bool, actor) -> None:
        if feature not in FEATURES:
            raise ValueError("unknown feature")
        st = self.settings()
        st["features"][feature] = bool(on)
        self._save(st, actor)

    def set_limits(self, changes: dict, actor) -> dict:
        st = self.settings()
        st["limits"] = clean_limits(changes, st["limits"])
        self._save(st, actor)
        return st["limits"]

    def allow_today(self, what: str, actor) -> None:
        """Lift the spending ceiling ("spend") or the video minutes ("minutes") for the rest of today."""
        if what not in ("spend", "minutes"):
            raise ValueError("spend or minutes")
        st = self.settings()
        st["overrides"][what] = ist_day(self.clock())
        self._save(st, actor)

    def resume(self, actor, scope: str | None = None) -> None:
        self.store.clear_pauses(actor, scope)

    def unblock(self, cid, actor, scope: str | None = None) -> list[str]:
        """Switches a stopped account back on. Returns the ids of the automatic tickets linked to the stop."""
        return self.store.clear_blocks(str(cid), actor, scope)

    def unblock_ticket(self, ticket_id: str, actor) -> str | None:
        """The ticket behind a stop was resolved: lift that stop. Returns the counsellor's id, or None."""
        return self.store.clear_block_by_ticket(str(ticket_id), actor)


def _iso(row: dict | None) -> dict | None:
    if not row:
        return row
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in row.items()}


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
        self.slots: dict[tuple, datetime] = {}
        self.public: dict[tuple, int] = {}

    def settings(self):
        return self._settings

    def save_settings(self, limits, features, overrides, actor):
        self._settings = {"limits": dict(limits), "features": dict(features), "overrides": dict(overrides)}

    def add_attempt(self, cid, feature, outcome, own, net, error, now, units=0):
        with self._lock:
            aid = str(uuid.uuid4())
            self.attempts[aid] = {"cid": cid, "feature": feature, "outcome": outcome, "own": own, "net": net,
                                  "error": error, "at": now, "units": units}
            return aid

    def end_attempt(self, aid, outcome, error):
        with self._lock:
            if aid in self.attempts:
                self.attempts[aid].update(outcome=outcome, error=error)

    def count_started(self, *, since, cid=None, net=None, features=None):
        return sum(1 for a in list(self.attempts.values()) if a["at"] >= since and a["outcome"] != "limited"
                   and (cid is None or a["cid"] == cid) and (net is None or a["net"] == net)
                   and (features is None or a["feature"] in features))

    def count_outcome(self, cid, outcome, since, own=None, features=None):
        return sum(1 for a in list(self.attempts.values()) if a["cid"] == cid and a["outcome"] == outcome
                   and a["at"] >= since and (own is None or a["own"] == own)
                   and (features is None or a["feature"] in features))

    def window(self, since, features):
        rows = [a for a in list(self.attempts.values()) if a["at"] >= since and not a["own"]
                and a["outcome"] in ("ok", "failed") and a["feature"] in features]
        failed = [a for a in rows if a["outcome"] == "failed"]
        return len(failed), len(rows), len({a["cid"] for a in failed})

    def today_counts(self, since):
        out: dict = {}
        for a in list(self.attempts.values()):
            if a["at"] >= since:
                out.setdefault(a["feature"], {}).setdefault(a["outcome"], 0)
                out[a["feature"]][a["outcome"]] += 1
        return out

    def take_slot(self, cid, lane, now, stale):
        with self._lock:
            t = self.slots.get((cid, lane))
            if t and now - t < stale:
                return False
            self.slots[(cid, lane)] = now
            return True

    def free_slot(self, cid, lane):
        with self._lock:
            self.slots.pop((cid, lane), None)

    def add_block(self, cid, scope, reason, ticket_id):
        self.blocks_.append({"id": str(uuid.uuid4()), "clinician_id": cid, "scope": scope, "reason": reason,
                             "ticket_id": ticket_id, "since": datetime.now(timezone.utc), "cleared": None,
                             "reminded": False})

    def active_block(self, cid, scope):
        return next((b for b in self.blocks_ if b["clinician_id"] == cid and not b["cleared"]
                     and b["scope"] in (scope, "all")), None)

    def blocks(self):
        return [{"id": b["id"], "clinician_id": b["clinician_id"], "scope": b["scope"], "reason": b["reason"],
                 "ticket_id": b["ticket_id"], "since": b["since"], "reminded": b["reminded"], "name": None,
                 "email": None} for b in self.blocks_ if not b["cleared"]]

    def mark_reminded(self, bid):
        for b in self.blocks_:
            if b["id"] == bid:
                b["reminded"] = True

    def _clear(self, b):
        b["cleared"] = datetime.now(timezone.utc)
        for a in self.attempts.values():
            if a["cid"] == b["clinician_id"] and a["outcome"] in ("failed", "limited") and \
                    (b["scope"] == "all" or a["feature"] in SCOPE_FEATURES.get(b["scope"], ())):
                a["outcome"] = "cleared"

    def clear_blocks(self, cid, actor, scope=None):
        out = []
        for b in self.blocks_:
            if b["clinician_id"] == cid and not b["cleared"] and (scope is None or b["scope"] == scope):
                self._clear(b)
                if b["ticket_id"]:
                    out.append(b["ticket_id"])
        return out

    def clear_block_by_ticket(self, ticket_id, actor):
        for b in self.blocks_:
            if b["ticket_id"] == ticket_id and not b["cleared"]:
                self._clear(b)
                return b["clinician_id"]
        return None

    def last_cleared(self, cid, scope):
        times = [b["cleared"] for b in self.blocks_ if b["clinician_id"] == cid and b["scope"] == scope
                 and b["cleared"]]
        return max(times) if times else None

    def add_pause(self, scope, reason, detail):
        pid = str(uuid.uuid4())
        self.pauses.append({"id": pid, "scope": scope, "reason": reason, "detail": detail,
                            "since": datetime.now(timezone.utc), "cleared": None})
        return pid

    def active_pause(self, scope):
        return next(({"reason": p["reason"], "detail": p["detail"], "since": p["since"]} for p in self.pauses
                     if not p["cleared"] and p["scope"] == scope), None)

    def last_pause_cleared(self, scope):
        times = [p["cleared"] for p in self.pauses if p["scope"] == scope and p["cleared"]]
        return max(times) if times else None

    def clear_pauses(self, actor, scope=None):
        blocked = {b["clinician_id"] for b in self.blocks_ if not b["cleared"]}
        for p in self.pauses:
            if not p["cleared"] and (scope is None or p["scope"] == scope):
                p["cleared"] = datetime.now(timezone.utc)
                for a in self.attempts.values():
                    if a["outcome"] == "failed" and a["feature"] in SCOPE_FEATURES[p["scope"]] \
                            and a["cid"] not in blocked:
                        a["outcome"] = "cleared"

    def add_alert(self, kind, key, title, message, detail):
        if any(a["key"] == key and not a["dismissed"] for a in self.alerts):
            return None
        a = {"id": str(uuid.uuid4()), "kind": kind, "key": key, "title": title, "message": message, "detail": detail,
             "created_at": datetime.now(timezone.utc).isoformat(), "dismissed": False, "emailed": False}
        self.alerts.append(a)
        return a

    def open_alerts(self):
        return [a for a in reversed(self.alerts) if not a["dismissed"]]

    def dismiss_alert(self, aid, actor):
        for a in self.alerts:
            if a["id"] == aid:
                a["dismissed"] = True

    def unemailed_alerts(self):
        return [a for a in self.alerts if not a["emailed"]]

    def emailed_since(self, since):
        return len({a["emailed"] for a in self.alerts if a["emailed"] and a["emailed"] >= since})

    def mark_emailed(self, ids, when):
        for a in self.alerts:
            if a["id"] in ids:
                a["emailed"] = when

    def public_block(self, group, day):
        self.public[(day, group)] = self.public.get((day, group), 0) + 1

    def public_blocks(self, day):
        return {g: n for (d, g), n in self.public.items() if d == day}

    def prune(self, before):
        for k in [k for k, a in self.attempts.items() if a["at"] < before]:
            del self.attempts[k]


class DbStore:
    """Postgres (migrations 038, 039). `conn()` is db._conn."""

    def __init__(self, conn):
        self._conn = conn

    def settings(self):
        with self._conn() as c:
            return c.execute("select limits, features, overrides from ai_gate_settings where id=1").fetchone()

    def save_settings(self, limits, features, overrides, actor):
        with self._conn() as c:
            c.execute("""insert into ai_gate_settings (id, limits, features, overrides, updated_by, updated_at)
                         values (1, %s, %s, %s, %s, now())
                         on conflict (id) do update set limits=excluded.limits, features=excluded.features,
                           overrides=excluded.overrides, updated_by=excluded.updated_by, updated_at=now()""",
                      (json.dumps(limits), json.dumps(features), json.dumps(overrides), _uuid(actor)))
            if _uuid(actor):
                c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                             values (%s,'ai_gate',null,%s)""",
                          (_uuid(actor), json.dumps({"limits": limits, "features": features,
                                                     "overrides": overrides})))

    def add_attempt(self, cid, feature, outcome, own, net, error, now, units=0):
        with self._conn() as c:
            return str(c.execute("""insert into ai_attempts (clinician_id, feature, outcome, own_key, net, error,
                                      created_at, units) values (%s,%s,%s,%s,%s,%s,%s,%s) returning id""",
                                 (cid, feature, outcome, own, net, error, now, units)).fetchone()["id"])

    def end_attempt(self, aid, outcome, error):
        with self._conn() as c:
            c.execute("update ai_attempts set outcome=%s, error=%s, finished_at=now() where id=%s",
                      (outcome, error, aid))

    def count_started(self, *, since, cid=None, net=None, features=None):
        col, val = ("clinician_id", cid) if cid is not None else ("net", net)
        with self._conn() as c:
            return c.execute(f"""select count(*) n from ai_attempts where {col}=%s and created_at >= %s
                                 and outcome <> 'limited'
                                 and (%s::text[] is null or feature = any(%s::text[]))""",
                             (val, since, _list(features), _list(features))).fetchone()["n"]

    def count_outcome(self, cid, outcome, since, own=None, features=None):
        with self._conn() as c:
            return c.execute("""select count(*) n from ai_attempts where clinician_id=%s and outcome=%s
                                and created_at >= %s and (%s::boolean is null or own_key = %s::boolean)
                                and (%s::text[] is null or feature = any(%s::text[]))""",
                             (cid, outcome, since, own, own, _list(features), _list(features))).fetchone()["n"]

    def window(self, since, features):
        with self._conn() as c:
            r = c.execute("""select count(*) filter (where outcome='failed') failed, count(*) total,
                                    count(distinct clinician_id) filter (where outcome='failed') people
                             from ai_attempts where created_at >= %s and not own_key
                               and outcome in ('ok','failed') and feature = any(%s::text[])""",
                          (since, list(features))).fetchone()
        return r["failed"], r["total"], r["people"]

    def today_counts(self, since):
        with self._conn() as c:
            rows = c.execute("""select feature, outcome, count(*) n from ai_attempts where created_at >= %s
                                group by feature, outcome""", (since,)).fetchall()
        out: dict = {}
        for r in rows:
            out.setdefault(r["feature"], {})[r["outcome"]] = r["n"]
        return out

    def take_slot(self, cid, lane, now, stale):
        with self._conn() as c:
            return c.execute("""insert into ai_inflight (clinician_id, lane, started_at) values (%s, %s, %s)
                                on conflict (clinician_id, lane) do update set started_at=excluded.started_at
                                  where ai_inflight.started_at < %s
                                returning clinician_id""", (cid, lane, now, now - stale)).fetchone() is not None

    def free_slot(self, cid, lane):
        with self._conn() as c:
            c.execute("delete from ai_inflight where clinician_id=%s and lane=%s", (cid, lane))

    def add_block(self, cid, scope, reason, ticket_id):
        with self._conn() as c:
            c.execute("insert into ai_blocks (clinician_id, scope, reason, ticket_id) values (%s,%s,%s,%s)",
                      (cid, scope, reason, _uuid(ticket_id)))

    def active_block(self, cid, scope):
        with self._conn() as c:
            return c.execute("""select reason, scope from ai_blocks where clinician_id=%s and cleared_at is null
                                and (until is null or until > now()) and scope in (%s, 'all')
                                order by created_at desc limit 1""", (cid, scope)).fetchone()

    def blocks(self):
        with self._conn() as c:
            rows = c.execute("""select b.id, b.clinician_id, b.scope, b.reason, b.ticket_id, b.created_at since,
                                       b.reminded_at is not null reminded, cl.full_name name, u.email
                                from ai_blocks b left join clinicians cl on cl.id = b.clinician_id
                                left join auth.users u on u.id = b.clinician_id
                                where b.cleared_at is null and (b.until is null or b.until > now())
                                order by b.created_at limit 200""").fetchall()
        return [{**r, "id": str(r["id"]), "clinician_id": str(r["clinician_id"]),
                 "ticket_id": str(r["ticket_id"]) if r["ticket_id"] else None} for r in rows]

    def mark_reminded(self, bid):
        with self._conn() as c:
            c.execute("update ai_blocks set reminded_at=now() where id=%s", (bid,))

    def _cleared_attempts(self, c, cid, scope):
        feats = list(SCOPE_FEATURES.get(scope, FEATURES)) if scope != "all" else list(FEATURES)
        c.execute("""update ai_attempts set outcome='cleared' where clinician_id=%s
                     and outcome in ('failed','limited') and created_at > now() - interval '1 day'
                     and feature = any(%s::text[])""", (cid, feats))

    def clear_blocks(self, cid, actor, scope=None):
        with self._conn() as c:
            rows = c.execute("""update ai_blocks set cleared_at=now(), cleared_by=%s where clinician_id=%s
                                and cleared_at is null and (%s::text is null or scope=%s::text)
                                returning scope, ticket_id""", (_uuid(actor), cid, scope, scope)).fetchall()
            for r in rows:
                self._cleared_attempts(c, cid, r["scope"])
        return [str(r["ticket_id"]) for r in rows if r["ticket_id"]]

    def clear_block_by_ticket(self, ticket_id, actor):
        with self._conn() as c:
            r = c.execute("""update ai_blocks set cleared_at=now(), cleared_by=%s where ticket_id=%s
                             and cleared_at is null returning clinician_id, scope""",
                          (_uuid(actor), _uuid(ticket_id))).fetchone()
            if r:
                self._cleared_attempts(c, str(r["clinician_id"]), r["scope"])
        return str(r["clinician_id"]) if r else None

    def last_cleared(self, cid, scope):
        with self._conn() as c:
            return c.execute("""select max(cleared_at) t from ai_blocks where clinician_id=%s and scope=%s""",
                             (cid, scope)).fetchone()["t"]

    def add_pause(self, scope, reason, detail):
        with self._conn() as c:
            return str(c.execute("insert into ai_pauses (scope, reason, detail) values (%s,%s,%s) returning id",
                                 (scope, reason, json.dumps(detail))).fetchone()["id"])

    def active_pause(self, scope):
        with self._conn() as c:
            return c.execute("""select reason, detail, created_at since from ai_pauses where cleared_at is null
                                and scope=%s and (until is null or until > now())
                                order by created_at desc limit 1""", (scope,)).fetchone()

    def last_pause_cleared(self, scope):
        with self._conn() as c:
            return c.execute("select max(cleared_at) t from ai_pauses where scope=%s", (scope,)).fetchone()["t"]

    def clear_pauses(self, actor, scope=None):
        with self._conn() as c:
            rows = c.execute("""update ai_pauses set cleared_at=now(), cleared_by=%s where cleared_at is null
                                and (%s::text is null or scope=%s::text) returning scope""",
                             (_uuid(actor), scope, scope)).fetchall()
            for r in rows:      # the failures that caused the pause don't trigger it again at once
                c.execute("""update ai_attempts set outcome='cleared' where outcome='failed'
                             and created_at > now() - interval '1 day' and feature = any(%s::text[])
                             and clinician_id not in (select clinician_id from ai_blocks where cleared_at is null)""",
                          (list(SCOPE_FEATURES[r["scope"]]),))

    def add_alert(self, kind, key, title, message, detail):
        with self._conn() as c:
            if c.execute("select 1 from admin_alerts where key=%s and dismissed_at is null", (key,)).fetchone():
                return None
            r = c.execute("""insert into admin_alerts (kind, key, title, message, detail) values (%s,%s,%s,%s,%s)
                             returning id, created_at""", (kind, key, title, message, json.dumps(detail))).fetchone()
        return {"id": str(r["id"]), "kind": kind, "key": key, "title": title, "message": message, "detail": detail,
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

    def unemailed_alerts(self):
        with self._conn() as c:
            rows = c.execute("""select id, title, message, created_at from admin_alerts where emailed_at is null
                                and created_at > now() - interval '2 days' order by created_at""").fetchall()
        return [{**r, "id": str(r["id"])} for r in rows]

    def emailed_since(self, since):
        with self._conn() as c:
            return c.execute("select count(distinct emailed_at) n from admin_alerts where emailed_at >= %s",
                             (since,)).fetchone()["n"]

    def mark_emailed(self, ids, when):
        with self._conn() as c:
            c.execute("update admin_alerts set emailed_at=%s where id = any(%s::uuid[])", (when, list(ids)))

    def public_block(self, group, day):
        with self._conn() as c:
            c.execute("""insert into public_blocks (day, grp, n) values (%s,%s,1)
                         on conflict (day, grp) do update set n = public_blocks.n + 1""", (day, group))

    def public_blocks(self, day):
        with self._conn() as c:
            rows = c.execute("select grp, n from public_blocks where day=%s", (day,)).fetchall()
        return {r["grp"]: r["n"] for r in rows}

    def prune(self, before):
        with self._conn() as c:
            c.execute("delete from ai_attempts where created_at < %s", (before,))
            c.execute("delete from public_blocks where day < %s", (before.date(),))


class DbVideos:
    """How video edits went, from reel_jobs (migration 028): nothing new is stored for videos."""

    def __init__(self, conn):
        self._conn = conn

    def minutes_today(self, since) -> float:
        with self._conn() as c:
            r = c.execute("""select coalesce(sum(coalesce((options->>'seconds')::numeric, 60)), 0) / 60.0 m
                             from reel_jobs where created_at >= %s and status <> 'awaiting_upload'""",
                          (since,)).fetchone()
        return float(r["m"] or 0)

    def failed_counts(self, since) -> dict:
        with self._conn() as c:
            rows = c.execute("""select clinician_id, count(*) n from reel_jobs where status='failed'
                                and updated_at >= %s group by clinician_id""", (since,)).fetchall()
        return {str(r["clinician_id"]): r["n"] for r in rows}

    def failed_since(self, cid, since) -> int:
        with self._conn() as c:
            return c.execute("""select count(*) n from reel_jobs where clinician_id=%s and status='failed'
                                and updated_at >= %s""", (cid, since)).fetchone()["n"]

    def window(self, since):
        with self._conn() as c:
            r = c.execute("""select count(*) filter (where status='failed') failed, count(*) total,
                                    count(distinct clinician_id) filter (where status='failed') people
                             from reel_jobs where updated_at >= %s and status in ('done','failed')""",
                          (since,)).fetchone()
        return r["failed"], r["total"], r["people"]

    def today(self, since) -> dict:
        with self._conn() as c:
            r = c.execute("""select count(*) filter (where status='done') ok,
                                    count(*) filter (where status='failed') failed from reel_jobs
                             where updated_at >= %s and status in ('done','failed')""", (since,)).fetchone()
        return {"ok": r["ok"], "failed": r["failed"], "limited": 0}


def _list(v):
    return list(v) if v is not None else None


def _uuid(v):
    try:
        return str(uuid.UUID(str(v)))
    except (ValueError, TypeError):
        return None
