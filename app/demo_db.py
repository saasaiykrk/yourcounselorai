"""Webinar demo codes (owner, 27 December 2026; migration 035). See app/demo.py for the rules.

A demo gives a new account Growth Studio with a few credits and a demo booking page for some hours. Never the
clinical assistant or AI-Guided reports (those need a verified registration). The account is never deleted: when the
demo ends without a plan it waits on "Choose a plan"; its demo page and test bookings go when a plan is bought, or
7 days after the demo ended, together with the scripts made in the demo."""
from __future__ import annotations

import secrets
import string
from datetime import timedelta

from . import demo
from .db import _conn

_INDIA_DAY = "(now() at time zone 'Asia/Kolkata')::date"
_ON = "to_regclass('public.demo_redemptions') is not null"
_FIELDS = ("label", "max_signups", "daily_limit", "starts_at", "ends_at", "credits", "hours", "enabled")


def _ready(c) -> bool:
    """Migration 035 has run (before it, no demos: everything else works as before)."""
    return bool(c.execute(f"select {_ON} as ready").fetchone()["ready"])


# --- the admin's codes ------------------------------------------------------------------------
def create_code(admin_id, d: dict) -> dict:
    with _conn() as c, c.transaction():
        if c.execute("select 1 from demo_codes where code=%s", (d["code"],)).fetchone():
            raise demo.DemoError("code_taken", "That code is already used. Try another.")
        row = c.execute(
            """insert into demo_codes (code, label, max_signups, daily_limit, starts_at, ends_at, credits, hours,
                                       enabled, created_by)
               values (%(code)s,%(label)s,%(max_signups)s,%(daily_limit)s,%(starts_at)s,%(ends_at)s,%(credits)s,
                       %(hours)s,%(enabled)s,%(admin)s) returning *""", {**d, "admin": str(admin_id)}).fetchone()
        _audit(c, admin_id, "demo_code_create", row["id"], {"code": row["code"]})
        return dict(row)


def update_code(admin_id, code_id, d: dict) -> dict | None:
    sets = ", ".join(f"{k}=%({k})s" for k in _FIELDS)
    with _conn() as c, c.transaction():
        row = c.execute(f"update demo_codes set {sets} where id=%(id)s returning *",
                        {**{k: d[k] for k in _FIELDS}, "id": str(code_id)}).fetchone()
        if row:
            _audit(c, admin_id, "demo_code_update", row["id"], {"code": row["code"], "enabled": row["enabled"]})
        return dict(row) if row else None


def list_codes() -> list[dict]:
    """Every code, newest first, with its sign-ups (in all and today, India time), how many bought a plan and how many
    demos are running now."""
    with _conn() as c:
        if not _ready(c):
            return []
        return [dict(r) for r in c.execute(
            f"""select d.*, count(r.id) as signups,
                       count(r.id) filter (where (r.created_at at time zone 'Asia/Kolkata')::date = {_INDIA_DAY})
                         as signups_today,
                       count(r.id) filter (where r.paid_at is not null) as paid,
                       count(r.id) filter (where r.ends_at > now()) as running
                from demo_codes d left join demo_redemptions r on r.code_id = d.id
                group by d.id order by d.created_at desc""").fetchall()]


def signups(code_id) -> list[dict]:
    """Who signed up with this code, for the owner's follow-up: name, email, mobile, when, and whether they paid."""
    with _conn() as c:
        return [dict(r) for r in c.execute(
            """select r.created_at, r.ends_at, r.paid_at, c.full_name, u.email, r.mobile, c.verification_status
               from demo_redemptions r join clinicians c on c.id = r.clinician_id
               left join auth.users u on u.id = r.clinician_id
               where r.code_id=%s order by r.created_at desc""", (str(code_id),)).fetchall()]


# --- a counsellor's demo -----------------------------------------------------------------------
def redeem(cid, code: str, mobile: str, display_name: str, device: str | None = None) -> dict:
    """Starts this account's demo, or raises demo.DemoError. One demo per account and per mobile number. The code's
    limits are checked under a lock on the code, so two sign-ups at once cannot both take the last place."""
    from . import billing_db
    with _conn() as c, c.transaction():
        d = c.execute("select * from demo_codes where code=%s for update", (code,)).fetchone()
        if not d:
            raise demo.DemoError("not_found", demo.NOT_FOUND)
        if c.execute("select 1 from demo_redemptions where clinician_id=%s", (str(cid),)).fetchone():
            raise demo.DemoError("already_used", demo.ALREADY_USED)
        if c.execute("select 1 from demo_redemptions where mobile=%s", (mobile,)).fetchone():
            raise demo.DemoError("already_used", demo.ALREADY_USED)
        if device and c.execute("select 1 from demo_redemptions where device=%s", (device,)).fetchone():
            raise demo.DemoError("already_used", demo.DEVICE_USED)          # one demo per phone (migration 040)
        n = c.execute(f"""select count(*) as total,
                                 count(*) filter (where (created_at at time zone 'Asia/Kolkata')::date = {_INDIA_DAY})
                                   as today, now() as now
                          from demo_redemptions where code_id=%s""", (str(d["id"]),)).fetchone()
        if not demo.open_now(d, n["now"], n["total"], n["today"]):
            raise demo.DemoError("full", demo.FULL)
        ends = n["now"] + timedelta(hours=d["hours"])
        r = c.execute("""insert into demo_redemptions (code_id, clinician_id, mobile, starts_at, ends_at, device)
                         values (%s,%s,%s,%s,%s,%s) returning *""",
                      (str(d["id"]), str(cid), mobile, n["now"], ends, device)).fetchone()
        if d["credits"]:
            billing_db._insert_ent(c, cid, "demo", "growth", None, d["credits"], n["now"], ends, None,
                                   f"Webinar demo {d['code']}", None, None)
        slug = _demo_page(c, cid, display_name)
        return {**dict(r), "slug": slug, "credits": d["credits"]}


def _demo_page(c, cid, display_name: str) -> str | None:
    """The demo booking page: a random demo-xxxx link (never one a counsellor can choose), switched on, bookings
    confirmed at once, and every day 9:00 to 21:00 until the counsellor changes the hours."""
    if c.execute("select 1 from booking_settings where clinician_id=%s", (str(cid),)).fetchone():
        return None
    name = (display_name or "").strip()[:80]
    if len(name) < 2:
        name = "Demo counsellor"
    for _ in range(5):
        slug = demo.SLUG_PREFIX + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))
        if c.execute("""insert into booking_settings (clinician_id, slug, enabled, display_name, approval,
                                                       min_notice_minutes)
                        values (%s,%s,true,%s,'auto',60) on conflict (slug) do nothing returning slug""",
                     (str(cid), slug, name)).fetchone():
            if not c.execute("select 1 from availability_windows where clinician_id=%s", (str(cid),)).fetchone():
                for day in range(7):
                    c.execute("""insert into availability_windows (clinician_id, weekday, start_time, end_time)
                                 values (%s,%s,'09:00','21:00')""", (str(cid), day))
            return slug
    return None


def status(cid) -> dict | None:
    """This account's demo: {"active", "ends_at", "paid", "slug"}, or None (never had one, or migration 035 not run)."""
    with _conn() as c:
        if not _ready(c):
            return None
        r = c.execute("""select r.ends_at, r.paid_at, r.cleaned_at, r.ends_at > now() as active, s.slug
                         from demo_redemptions r left join booking_settings s
                           on s.clinician_id = r.clinician_id and s.slug like 'demo-%%'
                         where r.clinician_id=%s""", (str(cid),)).fetchone()
        return dict(r) if r else None


def remove_page(c, cid) -> None:
    """The demo page and its test bookings go (a plan was bought, or the demo ended a week ago). Every appointment of a
    demo account is a test booking: only the demo page could take them."""
    if not c.execute("select 1 from booking_settings where clinician_id=%s and slug like 'demo-%%'",
                     (str(cid),)).fetchone():
        return
    c.execute("delete from appointments where clinician_id=%s", (str(cid),))
    c.execute("delete from booking_settings where clinician_id=%s", (str(cid),))


def after_payment(c, cid) -> None:
    """In the payment's own transaction: a plan was bought during or after a demo. The account and its work stay; the
    demo page and its test bookings go (the real page goes live after verification, as usual)."""
    if not _ready(c):
        return
    if c.execute("""update demo_redemptions set paid_at = now(), cleaned_at = now()
                    where clinician_id=%s and paid_at is null returning id""", (str(cid),)).fetchone():
        remove_page(c, cid)


def cleanup() -> int:
    """Demos that ended a week ago without a plan: the demo page, its test bookings and the scripts made in the demo
    go. The account stays (locked on "Choose a plan"). Returns how many were cleaned."""
    with _conn() as c, c.transaction():
        if not _ready(c):
            return 0
        rows = c.execute(f"""update demo_redemptions set cleaned_at = now()
                             where cleaned_at is null and paid_at is null
                               and ends_at < now() - interval '{demo.KEEP_DAYS} days'
                             returning clinician_id, starts_at""").fetchall()
        for r in rows:
            remove_page(c, r["clinician_id"])
            # Scripts made during the demo (their free guides go with them); none can exist from before: a demo
            # account had no Growth Studio before its demo.
            c.execute("delete from growth_scripts where clinician_id=%s and created_at >= %s",
                      (str(r["clinician_id"]), r["starts_at"]))
        return len(rows)


def _audit(c, admin_id, action: str, target, detail: dict) -> None:
    import json
    c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,%s,%s,%s)",
              (str(admin_id), action, str(target), json.dumps(detail, default=str)))
