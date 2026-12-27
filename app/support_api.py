"""Support tickets and the Support portal (owner, 27 December 2026; the portal is app/support_web, served at /support).

  POST /v1/support/tickets              Report a problem (the app). We add who they are from their account.
  GET  /v1/support/tickets              the user's own reports and where each stands

  The Support portal: admins, and the support team an admin adds (support_staff), nothing else of the admin.
  GET  /v1/support-desk/me
  GET  /v1/support-desk/tickets         ?status=pending|open|in_progress|resolved|all &q= &mine= &priority=
  GET  /v1/support-desk/tickets/{id}    the ticket, its history and the same person's other tickets
  PUT  /v1/support-desk/tickets/{id}    status (Resolve, Reopen, In progress), priority, assign to me / nobody
  POST /v1/support-desk/tickets/{id}/notes        an internal note
  GET · POST /v1/support-desk/staff · DELETE /v1/support-desk/staff/{user_id}     admins only

A ticket carries the user's own name, email and mobile (from their account, never from the request), the screen and the
error. Never case text or client details: a note with identifiers is refused (CLAUDE.md rule 5).
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

LOG = logging.getLogger("yc.support")
SUPPORT_EMAIL = "yourcounselor@fabeminds.com"
TICKETS_PER_DAY = 10
STATUSES = {"open": "Open", "in_progress": "In progress", "resolved": "Resolved"}
PRIORITIES = {"normal": "Normal", "high": "High", "urgent": "Urgent"}
FIELDS = ("screen", "error_code", "error_message", "note", "app_version", "device")


def ticket_text(t: dict) -> str:
    rows = [("Ticket", t["id"]), ("From", "the app" if t["source"] == "user" else "automatic (AI safety gate)"),
            ("Name", t.get("name")), ("Email", t.get("email")), ("Mobile", t.get("mobile")),
            ("Screen", t.get("screen")),
            ("Error", " · ".join(x for x in (t.get("error_code"), t.get("error_message")) if x)),
            ("Note", t.get("note")), ("App", t.get("app_version")), ("Phone", t.get("device"))]
    return "\n".join(f"{k}: {v}" for k, v in rows if v) + "\n\nOpen the Support portal (/support) to answer it."


class Support:
    """What the routes and the AI safety gate use: `store` is MemoryTickets or DbTickets; `mailer` sends to support."""

    def __init__(self, store, mailer=None):
        self.store, self.mailer = store, mailer
        self.on_resolved = lambda ticket, actor: None     # the AI safety gate lifts the stop behind the ticket

    def send_to(self, to: str, subject: str, body: str) -> None:
        if self.mailer is None or not to:
            return
        try:
            self.mailer.send(to, subject, body)
        except Exception as e:     # noqa: BLE001 - an email failure never fails the request
            LOG.warning("email not sent: %s", type(e).__name__)

    def mail(self, subject: str, body: str) -> None:
        if self.mailer is None:
            return
        try:
            self.mailer.send(SUPPORT_EMAIL, subject, body)
        except Exception as e:     # noqa: BLE001 - an email failure never fails the request
            LOG.warning("support email not sent: %s", type(e).__name__)

    def open(self, uid, source: str, fields: dict) -> dict:
        who = self.store.who(uid)
        t = self.store.add({"user_id": str(uid), "clinician_id": who.get("clinician_id"), "source": source,
                            "name": who.get("name"), "email": who.get("email"), "mobile": who.get("mobile"),
                            **{k: (fields.get(k) or None) for k in FIELDS},
                            "priority": "high" if source == "auto" else "normal"})
        self.store.event(t["id"], None, None, "created",
                         "Reported in the app" if source == "user" else "Opened by the AI safety gate")
        what = "support ticket" if source == "user" else "automatic ticket"
        self.mail(f"YourCounselor {what}: {t.get('screen') or 'app'}", ticket_text(t))
        return t

    def auto(self, cid: str, screen: str, error: str) -> str:
        """The AI safety gate stopped a counsellor after repeated failures: a ticket they didn't have to write.
        Resolving it switches them back on."""
        return self.open(cid, "auto", {"screen": screen, "error_code": (error or "failed")[:60],
                                       "error_message": "Repeated failures: paused on this account until this "
                                                        "ticket is resolved."})["id"]

    def resolved(self, t: dict, actor: dict | None) -> None:
        """After a ticket is resolved (Support portal or AI status)."""
        try:
            self.on_resolved(t, actor)
        except Exception:      # noqa: BLE001 - the ticket stays resolved; the admin still has Switch back on
            LOG.exception("couldn't lift the stop behind a resolved ticket")

    def resolve(self, tid: str, actor: dict | None, note: str) -> None:
        """Resolve a ticket from elsewhere (an admin switched the counsellor back on in AI status)."""
        t = self.store.get(tid)
        if t is None or t["status"] == "resolved":
            return
        self.store.update(tid, status="resolved")
        self.store.event(tid, (actor or {}).get("id"), (actor or {}).get("email"), "status", f"Resolved: {note}")
        self.notify_fixed(t)

    def escalate(self, tid: str) -> None:
        """A stopped counsellor has waited too long: the ticket turns Urgent."""
        t = self.store.get(tid)
        if t and t["status"] != "resolved" and t["priority"] != "urgent":
            self.store.update(tid, priority="urgent")
            self.store.event(tid, None, None, "priority", "Urgent (waiting too long)")

    def notify_fixed(self, t: dict) -> None:
        """Tell the counsellor their automatic stop is over."""
        if t.get("source") != "auto":
            return
        hello = f"Hello {t['name']}," if t.get("name") else "Hello,"
        self.send_to(t.get("email"), "YourCounselor: the issue is fixed",
                     f"{hello}\n\nThe technical issue you ran into in {t.get('screen') or 'YourCounselor'} is fixed. "
                     f"You can use it again now.\n\nThank you for your patience,\nThe YourCounselor team")


def install(app, support: Support, *, current_user, is_admin, clean_note=None):
    """`is_admin(user)` says whether the signed-in user is an admin; `clean_note(text)` raises on identifiers."""
    from fastapi import Depends, HTTPException, Query
    from pydantic import BaseModel, ConfigDict, Field

    store = support.store

    def agent(user: dict = Depends(current_user)) -> dict:
        admin = bool(is_admin(user))
        if not admin and not store.is_staff(user["id"]):
            raise HTTPException(403, "support team only")
        return {**user, "is_admin": admin, "email": user.get("email") or store.email_of(user["id"])}

    def admin_only(a: dict = Depends(agent)) -> dict:
        if not a["is_admin"]:
            raise HTTPException(403, "admin only")
        return a

    def no_identifiers(text: str) -> None:
        if text.strip() and clean_note is not None:
            try:
                clean_note(text)
            except Exception:      # noqa: BLE001 - the cleaner found names, numbers or IDs: never stored
                raise HTTPException(422, {"error": "identifiers_detected",
                                          "message": "Please leave out names, phone numbers and other details about "
                                                     "clients. Describe only what happened in the app."})

    class TicketIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        screen: str = Field(default="", max_length=60)
        error_code: str = Field(default="", max_length=60)
        error_message: str = Field(default="", max_length=300)
        note: str = Field(default="", max_length=1000)
        app_version: str = Field(default="", max_length=30)
        device: str = Field(default="", max_length=60)

    class TicketEditIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        status: str | None = Field(default=None, pattern="^(open|in_progress|resolved)$")
        priority: str | None = Field(default=None, pattern="^(normal|high|urgent)$")
        assign: str | None = Field(default=None, pattern="^(me|none)$")

    class NoteIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        note: str = Field(min_length=1, max_length=1000)

    class StaffIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        email: str = Field(min_length=3, max_length=200)

    @app.post("/v1/support/tickets")
    def report(body: TicketIn, user: dict = Depends(current_user)):
        no_identifiers(body.note)
        if store.count_today(user["id"]) >= TICKETS_PER_DAY:
            raise HTTPException(429, {"error": "too_many", "message": "You've sent a lot of reports today. Please "
                                                                      f"write to {SUPPORT_EMAIL}."})
        t = support.open(user["id"], "user", {k: getattr(body, k).strip() for k in FIELDS})
        return {"id": t["id"], "message": "Thanks. Your report reached our team. We'll get back to you by email or "
                                          "phone."}

    @app.get("/v1/support/tickets")
    def my_reports(user: dict = Depends(current_user)):
        return {"tickets": [{k: t.get(k) for k in ("id", "screen", "error_message", "note", "status", "created_at",
                                                    "updated_at")} for t in store.mine(user["id"])]}

    @app.get("/v1/support-desk/me")
    def desk_me(a: dict = Depends(agent)):
        return {"email": a["email"], "is_admin": a["is_admin"]}

    @app.get("/v1/support-desk/tickets")
    def desk_list(status: str = Query("pending", pattern="^(pending|open|in_progress|resolved|all)$"),
                  q: str = Query("", max_length=100), mine: bool = False,
                  priority: str = Query("", pattern="^(|normal|high|urgent)$"), a: dict = Depends(agent)):
        return {"tickets": store.list(status, q.strip(), str(a["id"]) if mine else None, priority or None),
                "counts": store.counts(), "statuses": STATUSES, "priorities": PRIORITIES}

    def one(ticket_id) -> dict:
        t = store.get(str(ticket_id))
        if t is None:
            raise HTTPException(404, "no such ticket")
        return t

    def full(t: dict) -> dict:
        return {"ticket": t, "events": store.events(t["id"]),
                "history": [x for x in store.mine(t["user_id"]) if x["id"] != t["id"]] if t.get("user_id") else []}

    @app.get("/v1/support-desk/tickets/{ticket_id}")
    def desk_get(ticket_id: uuid.UUID, _: dict = Depends(agent)):
        return full(one(ticket_id))

    @app.put("/v1/support-desk/tickets/{ticket_id}")
    def desk_edit(ticket_id: uuid.UUID, body: TicketEditIn, a: dict = Depends(agent)):
        t = one(ticket_id)
        if body.status and body.status != t["status"]:
            store.update(t["id"], status=body.status)
            store.event(t["id"], a["id"], a["email"], "status", STATUSES[body.status])
            if body.status == "resolved":
                support.resolved(t, a)
        if body.priority and body.priority != t["priority"]:
            store.update(t["id"], priority=body.priority)
            store.event(t["id"], a["id"], a["email"], "priority", PRIORITIES[body.priority])
        if body.assign:
            to = str(a["id"]) if body.assign == "me" else None
            if to != t.get("assigned_to"):
                store.update(t["id"], assigned_to=to)
                store.event(t["id"], a["id"], a["email"], "assigned", f"Assigned to {a['email']}" if to else
                            "Unassigned")
        return full(one(ticket_id))

    @app.post("/v1/support-desk/tickets/{ticket_id}/notes")
    def desk_note(ticket_id: uuid.UUID, body: NoteIn, a: dict = Depends(agent)):
        t = one(ticket_id)
        no_identifiers(body.note)
        store.event(t["id"], a["id"], a["email"], "note", body.note.strip())
        store.update(t["id"])
        return full(one(ticket_id))

    @app.get("/v1/support-desk/staff")
    def staff_list(_: dict = Depends(admin_only)):
        return {"staff": store.staff()}

    @app.post("/v1/support-desk/staff")
    def staff_add(body: StaffIn, a: dict = Depends(admin_only)):
        if not store.add_staff(body.email.strip().lower(), a["id"]):
            raise HTTPException(404, {"error": "no_account", "message": "No account uses this email. Ask them to "
                                                                       "sign up in the app first, then add them."})
        return {"staff": store.staff()}

    @app.delete("/v1/support-desk/staff/{user_id}")
    def staff_remove(user_id: uuid.UUID, _: dict = Depends(admin_only)):
        store.remove_staff(str(user_id))
        return {"staff": store.staff()}

    return support


# --- storage ----------------------------------------------------------------------------------------------------
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryTickets:
    """DEV_MODE and tests."""

    def __init__(self, people: dict | None = None):
        self.rows: list[dict] = []
        self.events_: list[dict] = []
        self.staff_: dict[str, dict] = {}
        self.people = people or {}       # user id -> {name, email, mobile}

    def who(self, uid) -> dict:
        p = self.people.get(str(uid), {"name": "Dev Clinician", "email": "dev@example.com", "mobile": None})
        return {"clinician_id": str(uid), **p}

    def email_of(self, uid):
        return self.who(uid).get("email")

    def add(self, t: dict) -> dict:
        now = _now()
        row = {**t, "id": str(uuid.uuid4()), "status": "open", "assigned_to": None, "resolved_at": None,
               "created_at": now, "updated_at": now}
        self.rows.append(row)
        return row

    def get(self, tid):
        return next((dict(r) for r in self.rows if r["id"] == tid), None)

    def event(self, tid, actor, email, action, detail):
        self.events_.append({"ticket_id": tid, "actor_id": str(actor) if actor else None, "actor_email": email,
                             "action": action, "detail": detail, "created_at": _now()})

    def events(self, tid):
        return [e for e in self.events_ if e["ticket_id"] == tid]

    def count_today(self, uid) -> int:
        since = datetime.now(timezone.utc) - timedelta(days=1)
        return sum(1 for r in self.rows if r["user_id"] == str(uid) and r["source"] == "user"
                   and datetime.fromisoformat(r["created_at"]) > since)

    def mine(self, uid):
        return [dict(r) for r in reversed(self.rows) if r["user_id"] == str(uid)]

    def list(self, status, q, assigned, priority):
        want = ("open", "in_progress") if status == "pending" else None if status == "all" else (status,)
        q = q.lower()
        return [dict(r) for r in reversed(self.rows)
                if (want is None or r["status"] in want) and (assigned is None or r["assigned_to"] == assigned)
                and (priority is None or r["priority"] == priority)
                and (not q or any(q in str(r.get(k) or "").lower() for k in
                                  ("name", "email", "mobile", "screen", "error_code", "error_message", "note")))]

    def counts(self):
        out = {"open": 0, "in_progress": 0, "resolved": 0}
        for r in self.rows:
            out[r["status"]] += 1
        return {**out, "pending": out["open"] + out["in_progress"], "all": len(self.rows)}

    def update(self, tid, **changes):
        for r in self.rows:
            if r["id"] == tid:
                if "status" in changes:
                    r["resolved_at"] = _now() if changes["status"] == "resolved" else None
                r.update(changes, updated_at=_now())

    def is_staff(self, uid):
        return str(uid) in self.staff_

    def staff(self):
        return list(self.staff_.values())

    def add_staff(self, email, actor):
        uid = next((u for u, p in self.people.items() if (p.get("email") or "").lower() == email), None)
        if uid is None:
            return False
        self.staff_[uid] = {"user_id": uid, "email": email, "created_at": _now()}
        return True

    def remove_staff(self, uid):
        self.staff_.pop(uid, None)


class DbTickets:
    """support_tickets, support_ticket_events, support_staff (migration 038). `conn()` is db._conn."""

    COLS = ("user_id", "clinician_id", "source", "name", "email", "mobile", "screen", "error_code", "error_message",
            "note", "app_version", "device", "priority")

    def __init__(self, conn):
        self._conn = conn

    def who(self, uid) -> dict:
        with self._conn() as c:
            r = c.execute("""select cl.id clinician_id, cl.full_name name, cl.mobile, u.email
                             from auth.users u left join clinicians cl on cl.id = u.id where u.id=%s""",
                          (str(uid),)).fetchone()
        return {**r, "clinician_id": str(r["clinician_id"]) if r["clinician_id"] else None} if r else {}

    def email_of(self, uid):
        with self._conn() as c:
            r = c.execute("select email from auth.users where id=%s", (str(uid),)).fetchone()
        return r["email"] if r else None

    def add(self, t: dict) -> dict:
        with self._conn() as c:
            row = c.execute(f"""insert into support_tickets ({", ".join(self.COLS)})
                                values ({", ".join(["%s"] * len(self.COLS))}) returning *""",
                            tuple(t.get(k) for k in self.COLS)).fetchone()
        return _row(row)

    def get(self, tid):
        with self._conn() as c:
            r = c.execute("""select t.*, u.email assigned_email from support_tickets t
                             left join auth.users u on u.id = t.assigned_to where t.id=%s""", (tid,)).fetchone()
        return _row(r) if r else None

    def event(self, tid, actor, email, action, detail):
        with self._conn() as c:
            c.execute("""insert into support_ticket_events (ticket_id, actor_id, actor_email, action, detail)
                         values (%s,%s,%s,%s,%s)""", (tid, str(actor) if actor else None, email, action, detail))

    def events(self, tid):
        with self._conn() as c:
            rows = c.execute("""select actor_email, action, detail, created_at from support_ticket_events
                                where ticket_id=%s order by created_at""", (tid,)).fetchall()
        return [_row(r) for r in rows]

    def count_today(self, uid) -> int:
        with self._conn() as c:
            return c.execute("""select count(*) n from support_tickets where user_id=%s and source='user'
                                and created_at > now() - interval '1 day'""", (str(uid),)).fetchone()["n"]

    def mine(self, uid):
        with self._conn() as c:
            rows = c.execute("""select * from support_tickets where user_id=%s order by created_at desc limit 50""",
                             (str(uid),)).fetchall()
        return [_row(r) for r in rows]

    def list(self, status, q, assigned, priority):
        want = ["open", "in_progress"] if status == "pending" else None if status == "all" else [status]
        like = f"%{q}%" if q else None
        with self._conn() as c:
            rows = c.execute("""select t.*, u.email assigned_email from support_tickets t
                                left join auth.users u on u.id = t.assigned_to
                                where (%s::text[] is null or t.status = any(%s::text[]))
                                  and (%s::uuid is null or t.assigned_to = %s::uuid)
                                  and (%s::text is null or t.priority = %s::text)
                                  and (%s::text is null or concat_ws(' ', t.name, t.email, t.mobile, t.screen,
                                        t.error_code, t.error_message, t.note) ilike %s::text)
                                order by case t.priority when 'urgent' then 0 when 'high' then 1 else 2 end,
                                         t.created_at desc limit 300""",
                             (want, want, assigned, assigned, priority, priority, like, like)).fetchall()
        return [_row(r) for r in rows]

    def counts(self):
        with self._conn() as c:
            rows = c.execute("select status, count(*) n from support_tickets group by status").fetchall()
        out = {"open": 0, "in_progress": 0, "resolved": 0, **{r["status"]: r["n"] for r in rows}}
        return {**out, "pending": out["open"] + out["in_progress"], "all": sum(out.values())}

    def update(self, tid, **changes):
        sets, vals = ["updated_at=now()"], []
        for k in ("status", "priority", "assigned_to"):
            if k in changes:
                sets.append(f"{k}=%s")
                vals.append(changes[k])
        if "status" in changes:
            sets.append("resolved_at = case when %s = 'resolved' then now() else null end")
            vals.append(changes["status"])
        with self._conn() as c:
            c.execute(f"update support_tickets set {', '.join(sets)} where id=%s", (*vals, tid))

    def is_staff(self, uid):
        try:
            uuid.UUID(str(uid))
        except ValueError:
            return False
        with self._conn() as c:
            return c.execute("select 1 from support_staff where user_id=%s", (str(uid),)).fetchone() is not None

    def staff(self):
        with self._conn() as c:
            rows = c.execute("select user_id, email, created_at from support_staff order by created_at").fetchall()
        return [_row(r) for r in rows]

    def add_staff(self, email, actor):
        with self._conn() as c:
            u = c.execute("select id from auth.users where lower(email)=%s", (email,)).fetchone()
            if not u:
                return False
            c.execute("""insert into support_staff (user_id, email, added_by) values (%s,%s,%s)
                         on conflict (user_id) do nothing""", (u["id"], email, str(actor)))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'support_staff_added',%s,'{}'::jsonb)""", (str(actor), u["id"]))
        return True

    def remove_staff(self, uid):
        with self._conn() as c:
            c.execute("delete from support_staff where user_id=%s", (uid,))


def _row(r: dict) -> dict:
    out = dict(r)
    for k in ("id", "user_id", "clinician_id", "assigned_to", "ticket_id"):
        if out.get(k) is not None:
            out[k] = str(out[k])
    for k in ("created_at", "updated_at", "resolved_at"):
        if hasattr(out.get(k), "isoformat"):
            out[k] = out[k].isoformat()
    return out
