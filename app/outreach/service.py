"""
The outreach list: import, who to message today, what was sent, and the link to the sales CRM.

Nothing here talks to LinkedIn. The admin downloads their own connections file, pastes each message and presses
Send on LinkedIn; this only prepares the text and remembers what was sent.
"""
from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from . import core
from .crm import Crm, CrmError
from .store import status_for

UTC = timezone.utc
TZ = ZoneInfo("Asia/Kolkata")
ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
CLOSE = ("replied", "booked", "not_interested", "skipped")


class OutreachError(Exception):
    def __init__(self, message: str, status: int = 409, code: str = "outreach"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


class OutreachService:
    def __init__(self, store, crm: Crm, clock=None):
        self.store, self.crm = store, crm
        self.now = clock or (lambda: datetime.now(UTC))

    # settings
    def settings(self) -> core.Settings:
        try:
            return core.Settings(**self.store.settings())
        except ValidationError:                      # saved by another version: fall back rather than lock the tab
            return core.Settings()

    # time, always India time
    def today(self) -> date:
        return self.now().astimezone(TZ).date()

    def day_start(self) -> datetime:
        return datetime.combine(self.today(), datetime.min.time(), TZ)

    # import
    def import_rows(self, rows: list[dict], has_titles: bool, dry_run: bool, actor) -> dict:
        s, today = self.settings(), self.today()
        oldest = today - timedelta(days=s.window_days)
        n = dict.fromkeys(("ready", "likely", "check", "other", "already", "older", "unreadable"), 0)
        fresh: dict[str, dict] = {}
        for r in rows:
            url, day = core.profile_url(r["url"]), core.parse_day(r["connected_on"])
            name = core.clean(f"{r['first_name']} {r['last_name']}", 160)
            if url is None or day is None or day > today + timedelta(days=1) or not name:
                n["unreadable"] += 1
            elif day < oldest:
                n["older"] += 1
            elif url not in fresh:
                fresh[url] = {"profile_url": url, "first_name": core.clean(r["first_name"], 80), "name": name,
                              "title": core.clean(r["title"], 200), "company": core.clean(r["company"], 200),
                              "connected_on": day}
        known = self.store.known(list(fresh)) if fresh else set()
        n["already"] = len(known)
        add = []
        for url, p in fresh.items():
            if url in known:
                continue
            kind = core.classify(p["name"], p["title"], s.title_words, has_titles)
            if kind == "other":
                n["other"] += 1
                continue
            n["check" if kind == "check" else "ready"] += 1
            n["likely"] += kind == "psych"
            add.append({**p, "likely": kind == "psych", "status": "check" if kind == "check" else "todo",
                        "code": "".join(secrets.choice(ALPHABET) for _ in range(10))})
        added = 0 if dry_run or not add else self.store.add(add, actor)
        return {"rows": len(rows), **n, "window_days": s.window_days, "added": added}

    # the list
    def due_on(self, p: dict, s: core.Settings) -> date | None:
        if p["status"] != "active" or not p["last_sent_at"]:
            return None
        gap = s.follow_up_1_days if p["steps"] == 1 else s.follow_up_2_days
        return p["last_sent_at"].astimezone(TZ).date() + timedelta(days=gap)

    def blocked(self, s: core.Settings, sent_today: int) -> str:
        if not s.ready:
            return "Fill in your name and demo link in Settings first."
        if sent_today >= s.daily_limit:
            return (f"You've reached today's limit of {s.daily_limit} messages. Carry on tomorrow: "
                    "a steady pace keeps your LinkedIn account safe.")
        return ""

    def view(self, p: dict, s: core.Settings, blocked: str) -> dict:
        due = self.due_on(p, s)
        turn = p["status"] == "todo" or (due is not None and due <= self.today())
        step = p["steps"] + 1 if turn else 0
        template = {1: s.first_message, 2: s.follow_up_1, 3: s.follow_up_2}.get(step) if not blocked else None
        if p["status"] == "replied" and s.ready:     # answering someone isn't a new outreach message: no limit
            template = s.demo_invite
        message = core.fill(template, name=core.greeting_name(p["first_name"], p["name"]),
                            link=core.booking_link(s.demo_link, p["code"]), me=s.my_name) if template else ""
        return {"id": p["id"], "name": p["name"], "title": p["title"], "company": p["company"],
                "profile_url": p["profile_url"], "likely": p["likely"], "connected_on": p["connected_on"].isoformat(),
                "status": p["status"], "steps": p["steps"], "step": step, "message": message,
                "last_sent_on": p["last_sent_at"].astimezone(TZ).date().isoformat() if p["last_sent_at"] else None,
                "due_on": due.isoformat() if due else None,
                "demo_on": p["demo_on"].isoformat() if p["demo_on"] else None, "crm": p["crm_state"]}

    def home(self) -> dict:
        s = self.settings()
        sent = self.store.sent_since(self.day_start())
        blocked = self.blocked(s, sent)
        people = [self.view(p, s, blocked) for p in self.store.people()]
        people.sort(key=lambda p: not p["likely"])   # stable: clear matches first, then newest connections
        return {"enabled": True, "today": self.today().isoformat(), "sent_today": sent, "daily_limit": s.daily_limit,
                "blocked": blocked, "ready": s.ready, "crm_ready": self.crm.ready, "settings": s.model_dump(),
                "detailed_message": core.DETAILED_MESSAGE, "people": people}

    # what happened
    def person(self, pid: str) -> dict:
        p = self.store.person(pid)
        if p is None:
            raise OutreachError("This person is no longer in the list.", 404)
        return p

    def sent(self, pid: str, step: int, over_limit: bool, actor) -> None:
        p, s = self.person(pid), self.settings()
        due = self.due_on(p, s)
        if due and due > self.today():
            raise OutreachError("This follow-up isn't due yet.", code="stale")
        # A message that really went out is always recorded, or the person could get it twice. Past the limit the
        # admin has to say so first.
        r = self.store.record_sent(pid, step, self.now(), self.day_start(), None if over_limit else s.daily_limit,
                                   core.STEPS, actor)
        if r == "stale":
            raise OutreachError("This was already recorded. The list has been updated.", code="stale")
        if r == "limit":
            raise OutreachError(f"Today's limit of {s.daily_limit} is already reached.", code="limit")

    def undo(self, pid: str) -> None:
        self.person(pid)
        if not self.store.undo_sent(pid, core.STEPS):
            raise OutreachError("There is no sent message to undo.")

    def set_status(self, pid: str, status: str, phone: str = "") -> None:
        p = self.person(pid)
        if status == "open":                         # back to where the messages sent so far put them
            self.store.update(pid, status=status_for(p["steps"], core.STEPS), demo_on=None)
            return
        assert status in CLOSE
        if status == "booked" and phone:             # the phone goes to the CRM and is not kept here
            self._crm_or_fail(p, phone)
            self.store.update(pid, status=status, crm_state="sent")
            return
        if status == "replied" and p["crm_state"] != "sent":
            self.store.update(pid, status=status, crm_state="pending")
            self._push(p)
            return
        # A lead still waiting for the CRM no longer goes there once the person turns out not to be interested.
        drop = {"crm_state": ""} if p["crm_state"] == "pending" and status in ("not_interested", "skipped") else {}
        self.store.update(pid, status=status, **drop)

    def _crm_or_fail(self, p: dict, phone: str) -> None:
        if not self.crm.ready:
            raise OutreachError("The CRM isn't connected yet. Leave the phone number empty.", 503)
        try:
            self.crm.add_lead(p, phone)
        except CrmError as e:
            raise OutreachError(f"{e} Nothing was changed. Try again.", 502) from None

    def _push(self, p: dict) -> bool:
        if not self.crm.ready:
            return False
        try:
            self.crm.add_lead(p)
        except CrmError:
            return False
        self.store.update(p["id"], crm_state="sent")
        return True

    def sync(self) -> dict:
        """Send waiting leads to the CRM and pick up demos booked through a person's link."""
        out = {"crm_ready": self.crm.ready, "ok": True, "booked": 0, "sent": 0}
        if not self.crm.ready:
            return out
        people = self.store.people()
        for p in [p for p in people if p["crm_state"] == "pending"][:20]:
            if not self._push(p):
                return {**out, "ok": False}
            out["sent"] += 1
        try:
            booked = self.crm.booked()
        except CrmError:
            return {**out, "ok": False}
        for p in people:
            if p["code"] in booked:
                day = core.parse_day(booked[p["code"]])
                if p["status"] != "booked" or p["demo_on"] != day:
                    self.store.update(p["id"], status="booked", demo_on=day, crm_state="sent")
                    out["booked"] += p["status"] != "booked"
        return out
