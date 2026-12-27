"""
Billing data (migration 006): pricing versions, orders, entitlements, the credit ledger, webhook
events and BYOK credentials. Every credit movement runs in one transaction under a per-clinician
advisory lock, so two report requests at the same moment can never spend the same credit, and a
payment event that arrives twice can never grant twice (one entitlement per order).

Tested against a real Postgres: tests/test_billing_db.py (skipped without TEST_DATABASE_URL).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

from . import billing
from .billing import AlreadyCharged, InProgress, NoCredit  # noqa: F401  (raised here; defined without a database)
from .db import _conn

STALE_RESERVATION = timedelta(minutes=20)   # a report that never finished gives its credit back
CREDIT_PLANS = ("per_report", "scale", "launch", "scale_extra", "manual", "sub_30", "sub_50", "growth_pack", "reel_pack",
                "daily")
# Which credits pay for which report. sub_30/sub_50 are retired plans: any grant still running keeps working.
# Growth Studio credits (owner, 26 Dec 2026): one wallet, rows with report_type 'growth' (bought, granted, Launch's,
# today's free ones: "daily"). Rows of a Complete reel bought before then ('reel') no longer pay for anything.
_PAYS = {"guided": ("scale", "launch", "byok_scale", "scale_extra", "manual", "sub_30", "sub_50"), "direct": ("manual", "sub_30", "sub_50"),
         "growth": ("growth_pack", "reel_pack", "daily", "demo"), "reel": ()}
_TIERS_SQL = "('learn','practice','launch','byok_scale','scale')"


def _counts_credits(e: dict) -> bool:
    """Rows that hold credits (and so can run out). A plan's own row (Learn, Practice, ...) holds none:
    it is the access; Scale's reports are in its monthly allowance rows."""
    return e["plan"] in ("per_report", "scale_extra", "manual", "sub_30", "sub_50", "growth_pack", "reel_pack",
                         "daily", "demo") or (
        e["plan"] in ("scale", "launch", "byok_scale") and e.get("period") == "allowance")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _lock(c, cid) -> None:
    c.execute("select pg_advisory_xact_lock(hashtextextended(%s, 0))", ("billing:" + str(cid),))


# --- pricing configuration ---------------------------------------------------------------
def get_config() -> tuple[int, dict]:
    import psycopg
    try:
        with _conn() as c:
            row = c.execute("select version, config from pricing_config order by version desc limit 1").fetchone()
    except psycopg.errors.UndefinedTable:
        row = None            # migration 006 not applied yet: pricing cannot have been switched on
    if not row:
        return 0, billing.validate({})
    return row["version"], billing.validate(billing.from_storage(row["config"]))


def save_config(cfg: dict, admin_id, changes: dict) -> int:
    with _conn() as c, c.transaction():
        v = c.execute("insert into pricing_config (config, changed_by) values (%s,%s) returning version",
                      (json.dumps(cfg), str(admin_id))).fetchone()["version"]
        c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,'pricing_config',null,%s)",
                  (str(admin_id), json.dumps({"version": v, "changes": changes})))
        return v


def pricing_history(limit: int = 30) -> list[dict]:
    """Who changed the pricing, when, and which values (old → new)."""
    with _conn() as c:
        return c.execute("""select a.created_at, a.detail, u.email as actor_email from admin_audit a
                            left join auth.users u on u.id = a.actor_id
                            where a.action='pricing_config' order by a.id desc limit %s""", (limit,)).fetchall()


def active_counts() -> dict[str, int]:
    """Clinicians with a current entitlement per plan (for "this plan has N active subscribers")."""
    with _conn() as c:
        rows = c.execute(
            """select plan, count(distinct clinician_id) n from entitlements
               where status='active' and starts_at <= now() and (expires_at is null or expires_at > now())
                 and coalesce(period, '') <> 'allowance'
                 and (credits_total = 0 or credits_used + credits_reserved < credits_total)
               group by plan""").fetchall()
    return {r["plan"]: r["n"] for r in rows}


# --- orders ----------------------------------------------------------------------------
_ORDER_COLS = """o.id, o.clinician_id, o.plan, o.report_type, o.item, o.period, o.amount, o.currency, o.config_version, o.provider,
                 o.provider_order_id, o.provider_payment_id, o.status, o.failure_reason, o.refund_status,
                 o.refunded_amount, o.created_at, o.paid_at, o.updated_at, o.quantity"""


def create_order(cid, price: billing.Price, config_version: int) -> dict:
    with _conn() as c:
        return c.execute(
            f"""insert into billing_orders as o (clinician_id, plan, report_type, item, period, amount, currency,
                                                 config_version, quantity)
                values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning {_ORDER_COLS}""",
            (str(cid), price.plan, price.report_type, price.item, price.period, price.amount, price.currency,
             config_version, price.quantity)).fetchone()


def set_provider_order(order_id, provider_order_id: str) -> None:
    with _conn() as c:
        c.execute("update billing_orders set provider_order_id=%s, updated_at=now() where id=%s",
                  (provider_order_id, str(order_id)))


def get_order(order_id, cid=None) -> dict | None:
    with _conn() as c:
        if cid is None:
            return c.execute(f"select {_ORDER_COLS} from billing_orders o where o.id=%s", (str(order_id),)).fetchone()
        return c.execute(f"select {_ORDER_COLS} from billing_orders o where o.id=%s and o.clinician_id=%s",
                         (str(order_id), str(cid))).fetchone()


def get_order_by_provider(provider_order_id: str) -> dict | None:
    with _conn() as c:
        return c.execute(f"select {_ORDER_COLS} from billing_orders o where o.provider_order_id=%s",
                         (provider_order_id,)).fetchone()


def mark_order(order_id, status: str, payment_id: str | None = None, reason: str | None = None) -> None:
    """pending / failed / cancelled. A paid order never goes back."""
    with _conn() as c:
        c.execute(
            """update billing_orders set status=%s, provider_payment_id=coalesce(%s, provider_payment_id),
                 failure_reason=%s, updated_at=now()
               where id=%s and status <> 'paid'""",
            (status, payment_id, (reason or "")[:300] or None, str(order_id)))


def cancel_order(order_id, cid) -> bool:
    with _conn() as c:
        row = c.execute("""update billing_orders set status='cancelled', updated_at=now()
                           where id=%s and clinician_id=%s and status='created' returning id""",
                        (str(order_id), str(cid))).fetchone()
        return row is not None


ONCE_REFUND = "Once per account: refunded"
# Owner, 27 Dec 2026: a ₹ price paid with a card from outside India (the mobile number said India) is refunded in full
# and unlocks nothing: prices outside India are in dollars.
FOREIGN_REFUND = ("Refunded in full: ₹ prices are for Indian cards only. With a card from outside India, use your own "
                  "mobile number to get dollar prices.")
_REFUNDED = (ONCE_REFUND, FOREIGN_REFUND)


def note_auto_refund(order_id, refund_id: str | None) -> None:
    """The automatic refund of a second once-per-account payment: Razorpay's refund id (settled by its webhook
    or at once), or None when the refund request failed, so an admin can refund it from Payments."""
    with _conn() as c:
        if refund_id:
            c.execute("update billing_orders set provider_refund_id=%s, updated_at=now() where id=%s",
                      (refund_id, str(order_id)))
        else:
            c.execute("""update billing_orders set refund_status='failed', updated_at=now()
                         where id=%s and refund_status='pending'""", (str(order_id),))


def fulfil(order_id, payment_id: str, cfg: dict, foreign_card: bool = False) -> dict:
    """Marks the order paid and grants its entitlement, once. Safe to call again for the same order
    (checkout callback, webhook, retry): it returns the entitlement already granted. foreign_card: a ₹ order paid with
    a card from outside India: nothing is granted and the whole payment is refunded (refund_due, once)."""
    with _conn() as c, c.transaction():
        o = c.execute("select * from billing_orders where id=%s for update", (str(order_id),)).fetchone()
        if o is None:
            raise LookupError("order not found")
        _lock(c, o["clinician_id"])
        ent = c.execute("select * from entitlements where order_id=%s", (str(order_id),)).fetchone()
        if ent:
            return dict(ent)
        if o["status"] == "paid" and (o["failure_reason"] or "").startswith(_REFUNDED):
            return {"refund_due": False}          # already handled: refunded (or being refunded), nothing granted
        if o["status"] == "paid":
            raise RuntimeError("paid order without an entitlement")
        if foreign_card and o["currency"] == "INR":
            c.execute("""update billing_orders set status='paid', provider_payment_id=coalesce(%s, provider_payment_id),
                           paid_at=now(), failure_reason=%s, refund_status='pending', updated_at=now()
                         where id=%s""", (payment_id, FOREIGN_REFUND, str(order_id)))
            return {"refund_due": True}
        if o["plan"] in billing.ONCE_PLANS and c.execute(
                """select 1 from entitlements where clinician_id=%s and plan=%s and parent_id is null limit 1""",
                (str(o["clinician_id"]), o["plan"])).fetchone():
            # A second checkout for a once-per-account plan, opened before the first was paid: the money was
            # taken, so the order is paid, but nothing is granted and the whole payment is refunded (the caller
            # asks Razorpay; refund_due is returned once, under this row lock).
            c.execute("""update billing_orders set status='paid', provider_payment_id=coalesce(%s, provider_payment_id),
                           paid_at=now(), failure_reason=%s, refund_status='pending', updated_at=now()
                         where id=%s""", (payment_id, ONCE_REFUND + " (already had this plan)", str(order_id)))
            return {"refund_due": True}
        c.execute("""update billing_orders set status='paid', provider_payment_id=coalesce(%s, provider_payment_id),
                       paid_at=now(), failure_reason=null, updated_at=now() where id=%s""",
                  (payment_id, str(order_id)))
        return _grant(c, o["clinician_id"], o["plan"], o, cfg)


def _grant(c, cid, plan: str, order: dict | None, cfg: dict, *, credits: int | None = None, days: int | None = None,
           actor=None, note: str | None = None) -> dict:
    if plan in billing.TIERS:
        from . import demo_db
        demo_db.after_payment(c, cid)       # a webinar demo: its demo page and test bookings go (the account stays)
        return _grant_tier(c, cid, plan, order, cfg, days=days, actor=actor, note=note)
    now = _now()
    p = cfg["plans"].get(plan, {})
    expires, report_type, item = None, None, None
    if plan == "print":
        credits, item = 0, order["item"]
        expires = now + timedelta(hours=p["hours"])
    elif plan == "per_report":
        credits, report_type = 1, order["report_type"]
    elif plan == "scale_extra":
        credits, report_type = 1, "guided"
    elif plan in ("growth_pack", "reel_pack"):
        # Credits (blocks of 50, or members' top-ups of 4). Bought: the size and validity at the time of the order.
        # Granted by an admin: as given.
        report_type = "growth"
        qty = int(order.get("quantity") or 1) if order else 1
        credits = credits or (order["credits"] if order and order.get("credits") else p["credits"] * qty)
        expires = now + timedelta(days=days or p["days"])
    else:  # manual
        expires = now + timedelta(days=days) if days else None
    return dict(_insert_ent(c, cid, plan, report_type, item, credits, now, expires, order, note, actor, None))


def _insert_ent(c, cid, plan, report_type, item, credits, starts, expires, order, note, actor, period, parent=None):
    ent = c.execute(
        """insert into entitlements (clinician_id, plan, report_type, item, credits_total, starts_at, expires_at,
                                      order_id, note, created_by, period, parent_id)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
        (str(cid), plan, report_type, item, credits, starts, expires, str(order["id"]) if order else None, note,
         str(actor) if actor else None, period, str(parent) if parent else None)).fetchone()
    if credits:
        c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, report_type, order_id,
                                                actor_id, reason) values (%s,%s,'grant',%s,%s,%s,%s,%s)""",
                  (str(cid), str(ent["id"]), credits, report_type, str(order["id"]) if order else None,
                   str(actor) if actor else None, note))
    return ent


def _grant_tier(c, cid, plan, order, cfg, *, days=None, actor=None, note=None) -> dict:
    """A month or a year of a plan (or an admin's days). A renewal of the same plan starts when the
    current period ends, so paying early never loses days. Scale also gets its monthly allowances."""
    now = _now()
    period = order["period"] if order else "admin"
    days = days or (cfg[f"{period}_days"] if period in billing.PERIODS else cfg["month_days"])
    last = c.execute("""select max(expires_at) e from entitlements where clinician_id=%s and plan=%s
                          and status='active' and coalesce(period, '') not in ('allowance','trial')
                          and expires_at > %s""", (str(cid), plan, now)).fetchone()["e"]
    starts = max(now, last) if last else now
    ent = _insert_ent(c, cid, plan, None, None, 0, starts, starts + timedelta(days=days), order, note, actor, period)
    if plan == "scale":
        n = billing.allowance_windows(days)
        step = timedelta(days=days) / n
        for i in range(n):
            _insert_ent(c, cid, "scale", None, None, cfg["plans"]["scale"]["guided_per_month"], starts + step * i,
                        starts + step * (i + 1), None, "Scale: AI-Guided reports for this month", actor,
                        "allowance", parent=ent["id"])
    if plan == "byok_scale" and period == "month" and cfg["plans"]["byok_scale"].get("month_reports"):
        # Bought by the month: a few AI-Guided reports on the platform key too (owner, 26 December 2026).
        _insert_ent(c, cid, "byok_scale", None, None, cfg["plans"]["byok_scale"]["month_reports"], starts,
                    starts + timedelta(days=days), None, "BYOK Scale: AI-Guided reports for this month", actor,
                    "allowance", parent=ent["id"])
    n = cfg["plans"][plan].get("recharge_credits", 0) if plan in billing.RECHARGE_PLANS else 0
    if n and period in billing.PERIODS:
        # Free Growth credits with every payment (owner, 27 Dec 2026): usable at once, ending with the period paid for.
        # A child of the plan row (one order, one entitlement): a refund of the plan ends them too.
        _insert_ent(c, cid, "growth_pack", "growth", None, n * (12 if period == "year" else 1), now,
                    starts + timedelta(days=days), None, f"{cfg['plans'][plan]['name']}: free credits with your plan",
                    actor, None, parent=ent["id"])
    if plan == "launch":
        # Its reports and credits last as long as the trial, and end with it (children of the plan row).
        p, ends = cfg["plans"]["launch"], starts + timedelta(days=days)
        if p["guided_reports"]:
            _insert_ent(c, cid, "launch", None, None, p["guided_reports"], starts, ends, None,
                        "Launch Trial: AI-Guided reports", actor, "allowance", parent=ent["id"])
        if p.get("credits"):
            _insert_ent(c, cid, "growth_pack", "growth", None, p["credits"], starts, ends, None,
                        "Launch Trial: credits", actor, None, parent=ent["id"])
    return dict(ent)


def had_plan(cid, plan: str) -> bool:
    """Ever had this plan (bought or given, running, ended or cancelled): once-per-account offers."""
    with _conn() as c:
        return c.execute("""select 1 from entitlements where clinician_id=%s and plan=%s and parent_id is null
                            limit 1""", (str(cid), plan)).fetchone() is not None


def _cancel_children(c, cid, parent_id, actor, reason: str, order_id=None) -> None:
    """A plan's monthly allowances end with it (refund or deactivation)."""
    for e in c.execute("select * from entitlements where parent_id=%s and status='active' for update",
                       (str(parent_id),)).fetchall():
        c.execute("update entitlements set status='cancelled' where id=%s", (str(e["id"]),))
        remaining = e["credits_total"] - e["credits_used"] - e["credits_reserved"]
        if remaining > 0:
            c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, order_id, actor_id,
                           reason) values (%s,%s,'revoke',%s,%s,%s,%s)""",
                      (str(cid), str(e["id"]), -remaining, str(order_id) if order_id else None,
                       str(actor) if actor else None, reason))


# --- plans bought outside the app (funnels) ----------------------------------------------
def record_external(e: dict) -> tuple[dict, bool]:
    """Stores one purchase event. Returns (row, new); a repeated event_id returns the stored row, unchanged."""
    with _conn() as c:
        row = c.execute(
            """insert into external_purchases (event_id, source, email, plan, period, report_type, amount, currency,
                                               payment_ref)
               values (%(event_id)s, %(source)s, %(email)s, %(plan)s, %(period)s, %(report_type)s, %(amount)s,
                       %(currency)s, %(payment_ref)s)
               on conflict (event_id) do nothing returning *""", e).fetchone()
        if row:
            return dict(row), True
        return dict(c.execute("select * from external_purchases where event_id=%s", (e["event_id"],)).fetchone()), False


def _apply_external(c, cid, cfg: dict) -> int:
    """Grants every waiting purchase for this clinician's sign-in email, once they have proved they own it by
    signing in with a code sent to it (clinicians.proven_email; inside the caller's transaction, under the
    clinician's lock). Each becomes a paid order (provider 'external') and its plan or credit."""
    rows = c.execute("""select p.* from external_purchases p join auth.users u on lower(u.email) = lower(p.email)
                        join clinicians pc on pc.id = u.id and pc.proven_email = lower(u.email)
                        where u.id=%s and p.status='pending' order by p.id for update of p""", (str(cid),)).fetchall()
    for p in rows:
        order = c.execute(
            f"""insert into billing_orders as o (clinician_id, plan, report_type, period, amount, currency, config_version,
                                                 provider, provider_order_id, provider_payment_id, status, paid_at)
                values (%s,%s,%s,%s,%s,%s,0,'external',%s,%s,'paid',now()) returning {_ORDER_COLS}""",
            (str(cid), p["plan"], p["report_type"], p["period"], p["amount"], p["currency"], "ext:" + p["event_id"],
             ("ext:" + p["payment_ref"]) if p["payment_ref"] else None)).fetchone()
        _grant(c, cid, p["plan"], dict(order), cfg, note=f"Bought outside the app ({p['source'] or 'funnel'})")
        c.execute("""update external_purchases set status='applied', clinician_id=%s, order_id=%s, applied_at=now()
                     where id=%s""", (str(cid), str(order["id"]), p["id"]))
    return len(rows)


def apply_external_for_email(email: str, cfg: dict) -> str | None:
    """If an account with this email exists (registered, and has signed in with a code sent to it), applies
    its waiting purchases now. Returns the clinician id, or None (the purchase waits for them to sign up)."""
    with _conn() as c, c.transaction():
        row = c.execute("""select c.id from auth.users u join clinicians c on c.id = u.id
                           where lower(u.email) = lower(%s) and c.proven_email = lower(u.email) limit 1""",
                        (email,)).fetchone()
        if not row:
            return None
        _lock(c, row["id"])
        _apply_external(c, row["id"], cfg)
        return str(row["id"])


def get_external(event_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("select * from external_purchases where event_id=%s", (event_id,)).fetchone()
    return dict(row) if row else None


def external_purchases(status: str | None = None, limit: int = 300) -> list[dict]:
    with _conn() as c:
        return c.execute("""select p.*, c.full_name from external_purchases p left join clinicians c on c.id = p.clinician_id
                            where (%(s)s::text is null or p.status = %(s)s) order by p.id desc limit %(n)s""",
                         {"s": status, "n": limit}).fetchall()


def cancel_external(pid: int, admin_id, reason: str) -> bool:
    """An admin cancels a purchase that is still waiting (e.g. refunded in the funnel). Applied ones are
    handled like any plan: Subscriptions & Users → Deactivate."""
    with _conn() as c, c.transaction():
        row = c.execute("""update external_purchases set status='cancelled', note=%s where id=%s and status='pending'
                           returning id""", (reason[:300], pid)).fetchone()
        if row:
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s,'external_purchase_cancel',null,%s)""",
                      (str(admin_id), json.dumps({"purchase": pid, "reason": reason})))
        return row is not None


def clinician_mobile(cid) -> str | None:
    """The registered mobile number: its country decides ₹ or $ prices (billing.currency_for)."""
    try:
        uuid.UUID(str(cid))
    except ValueError:
        return None
    with _conn() as c:
        row = c.execute("select mobile from clinicians where id=%s", (str(cid),)).fetchone()
    return row["mobile"] if row else None


def clinician_country(cid) -> str | None:
    """The country chosen at sign-up (migration 036): it decides ₹ or $ prices before the mobile number does."""
    try:
        uuid.UUID(str(cid))
    except ValueError:
        return None
    with _conn() as c:
        if c.execute("select 1 from information_schema.columns where table_name='clinicians' and column_name='country'"
                     ).fetchone() is None:
            return None                       # before migration 036
        row = c.execute("select country from clinicians where id=%s", (str(cid),)).fetchone()
    return row["country"] if row else None


def has_paid(cid) -> bool:
    """Ever paid for anything: the country (and so the currency) is then locked."""
    with _conn() as c:
        return c.execute("select 1 from billing_orders where clinician_id=%s and status='paid' limit 1",
                         (str(cid),)).fetchone() is not None


# --- what a clinician's plan unlocks --------------------------------------------------------
def plan_features(cid, cfg: dict) -> dict:
    """{"features": set, "plans": [running plan rows, latest end first]}. Gives Learn's free months the
    first time a verified clinician is checked: once per account, never again after they end."""
    try:
        uuid.UUID(str(cid))
    except ValueError:
        return {"features": set(), "plans": []}
    learn = cfg["plans"]["learn"]
    with _conn() as c, c.transaction():
        # Bought in a funnel before signing up: it starts now. Its own transaction, so the check below (whose
        # now() is its own start) sees the new plan as already started.
        if c.execute("""select 1 from external_purchases p join auth.users u on lower(u.email) = lower(p.email)
                        join clinicians pc on pc.id = u.id and pc.proven_email = lower(u.email)
                        where u.id=%s and p.status='pending' limit 1""", (str(cid),)).fetchone():
            _lock(c, cid)
            _apply_external(c, cid, cfg)
    with _conn() as c, c.transaction():
        if learn["enabled"] and learn["trial_days"] > 0:
            c.execute("""insert into entitlements (clinician_id, plan, credits_total, starts_at, expires_at, note, period)
                         select id, 'learn', 0, now(), now() + make_interval(days => %s), 'Free months', 'trial'
                         from clinicians where id=%s and verification_status='verified'
                         on conflict (clinician_id) where period = 'trial' do nothing""",
                      (learn["trial_days"], str(cid)))
        rows = c.execute(f"""select * from entitlements where clinician_id=%s and plan in {_TIERS_SQL}
                               and status='active' and coalesce(period, '') <> 'allowance'
                               and starts_at <= now() and expires_at > now()
                             order by expires_at desc""", (str(cid),)).fetchall()
        # A webinar demo running (no plan bought yet): its demo booking page and the calendar (app/demo.py).
        demo = c.execute("""select 1 as on_ from demo_redemptions where clinician_id=%s and ends_at > now()
                              and paid_at is null""", (str(cid),)).fetchone() if c.execute(
            "select to_regclass('public.demo_redemptions') is not null as ok").fetchone()["ok"] else None
    feats: set[str] = set()
    for r in rows:
        feats.update(billing.plan_features(r["plan"], r["period"]))
    if demo:
        feats.update(billing.DEMO_FEATURES)
    return {"features": feats, "plans": [dict(r) for r in rows]}


def scale_active(cid) -> bool:
    """On Scale now (the plan's own row, not an allowance): may buy extra AI-Guided reports."""
    with _conn() as c:
        return c.execute("""select 1 from entitlements where clinician_id=%s and plan='scale' and status='active'
                              and coalesce(period, '') <> 'allowance' and starts_at <= now() and expires_at > now()
                            limit 1""", (str(cid),)).fetchone() is not None


# --- webhook events ----------------------------------------------------------------------
def first_time_event(event_id: str, event: str, provider_order_id: str | None, payment_id: str | None) -> bool:
    """True the first time a webhook event id is seen; False for Razorpay's retries."""
    with _conn() as c:
        row = c.execute(
            """insert into payment_events (id, event, provider_order_id, provider_payment_id) values (%s,%s,%s,%s)
               on conflict (id) do nothing returning id""",
            (event_id, event, provider_order_id, payment_id)).fetchone()
        return row is not None


def event_outcome(event_id: str, outcome: str) -> None:
    with _conn() as c:
        c.execute("update payment_events set outcome=%s where id=%s", (outcome[:200], event_id))


def forget_event(event_id: str) -> None:
    """Processing failed: let Razorpay's retry run it again."""
    with _conn() as c:
        c.execute("delete from payment_events where id=%s", (event_id,))


# --- credits ---------------------------------------------------------------------------
def _release_stale(c, cid) -> None:
    keys = c.execute("""select distinct request_key from credit_ledger where clinician_id=%s and kind='reserve'
                          and request_key is not null and created_at < %s and created_at > %s""",
                     (str(cid), _now() - STALE_RESERVATION, _now() - timedelta(days=30))).fetchall()
    for k in keys:
        for ent_id, amount in _open_reservation(c, cid, k["request_key"]):
            _undo_reserve(c, cid, k["request_key"], ent_id, amount, "stale reservation released")


def _open_reservation(c, cid, key: str) -> list[tuple[str, int]]:
    """The credits still held for this request: [(entitlement, how many)]. A request can hold several credits
    (an AI video edit) from several rows; they are spent or given back together."""
    rows = c.execute("""select kind, entitlement_id, amount from credit_ledger where clinician_id=%s and request_key=%s
                        order by id""", (str(cid), key)).fetchall()
    held: list[tuple[str, int]] = []
    for r in rows:
        if r["kind"] == "reserve":
            held.append((r["entitlement_id"], max(1, -int(r["amount"] or -1))))
        elif r["kind"] == "consume":                  # one row spends everything held (one per request in the db)
            held = []
        elif r["kind"] == "release":
            for i, (e, _) in enumerate(held):
                if str(e) == str(r["entitlement_id"]):
                    del held[i]
                    break
    return held


def _undo_reserve(c, cid, key, ent_id, amount: int, reason: str) -> None:
    c.execute("""update entitlements set credits_reserved = greatest(0, credits_reserved - %s) where id=%s""",
              (amount, str(ent_id)))
    c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, request_key, reason)
                 values (%s,%s,'release',%s,%s,%s)""", (str(cid), str(ent_id), amount, key, reason[:200]))


def reserve(cid, report_type: str, request_key: str, amount: int = 1, reason: str | None = None) -> str:
    """Holds `amount` credits for this request (soonest-ending first: today's free credits, then bought ones).
    Raises AlreadyCharged, InProgress or NoCredit (nothing is held unless all of them can be)."""
    amount = max(1, int(amount))
    with _conn() as c, c.transaction():
        _lock(c, cid)
        _release_stale(c, cid)
        if c.execute("select 1 from credit_ledger where clinician_id=%s and request_key=%s and kind='consume'",
                     (str(cid), request_key)).fetchone():
            raise AlreadyCharged()
        if _open_reservation(c, cid, request_key):
            raise InProgress()
        type_sql = "report_type='growth'" if report_type == "growth" else "true"
        ents = c.execute(
            f"""select id, credits_total - credits_used - credits_reserved as left from entitlements
               where clinician_id=%s and status='active' and starts_at <= now()
                 and (expires_at is null or expires_at > now())
                 and credits_used + credits_reserved < credits_total
                 and ((plan = any(%s) and {type_sql}) or (plan='per_report' and report_type=%s))
               order by expires_at nulls last, created_at for update""",
            (str(cid), list(_PAYS[report_type]), report_type)).fetchall()
        if sum(e["left"] for e in ents) < amount:
            raise NoCredit()
        need, first = amount, None
        for e in ents:
            take = min(need, e["left"])
            c.execute("update entitlements set credits_reserved = credits_reserved + %s where id=%s",
                      (take, str(e["id"])))
            c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, report_type, request_key,
                                                    reason) values (%s,%s,'reserve',%s,%s,%s,%s)""",
                      (str(cid), str(e["id"]), -take, report_type, request_key, (reason or "")[:200] or None))
            first, need = first or str(e["id"]), need - take
            if not need:
                break
        return first


def consume(cid, request_key: str) -> None:
    """Delivered: the held credits are spent."""
    with _conn() as c, c.transaction():
        _lock(c, cid)
        held_now = _open_reservation(c, cid, request_key)
        for ent_id, amount in held_now:
            c.execute("""update entitlements set credits_reserved = greatest(0, credits_reserved - %s),
                                                 credits_used = credits_used + %s where id=%s""",
                      (amount, amount, str(ent_id)))
        if held_now:
            c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, request_key)
                         values (%s,%s,'consume',0,%s)""", (str(cid), str(held_now[0][0]), request_key))


def release(cid, request_key: str, reason: str) -> None:
    """Failed or held back: the held credits are given back."""
    with _conn() as c, c.transaction():
        _lock(c, cid)
        for ent_id, amount in _open_reservation(c, cid, request_key):
            _undo_reserve(c, cid, request_key, ent_id, amount, reason)


def held(cid, request_key: str) -> int:
    """Credits held for this request now."""
    with _conn() as c:
        return sum(a for _, a in _open_reservation(c, cid, request_key))


# --- today's free credits (Scale 4, BYOK Scale 2; owner, 26 Dec 2026) -------------------------
def daily_ensure(cid, credits: int) -> None:
    """Today's free credits (India time) as a row that ends at midnight, so they are spent first and never carry
    over. Made on first use each day; a day already started is not changed."""
    if credits <= 0:
        return
    with _conn() as c, c.transaction():
        _lock(c, cid)
        start = c.execute(f"select ({_INDIA_DAY})::timestamp at time zone 'Asia/Kolkata' s").fetchone()["s"]
        if c.execute("select 1 from entitlements where clinician_id=%s and plan='daily' and starts_at=%s",
                     (str(cid), start)).fetchone():
            return
        _insert_ent(c, cid, "daily", "growth", None, credits, start, start + timedelta(days=1), None,
                    "Today's free credits", None, None)


def daily_left(cid) -> int | None:
    """Today's free credits not yet used; None if today's row isn't made yet."""
    with _conn() as c:
        row = c.execute(f"""select credits_total - credits_used - credits_reserved l from entitlements
                            where clinician_id=%s and plan='daily'
                              and starts_at = ({_INDIA_DAY})::timestamp at time zone 'Asia/Kolkata'""",
                        (str(cid),)).fetchone()
    return None if row is None else max(0, row["l"])


def was_charged(cid, request_key: str) -> bool:
    with _conn() as c:
        return c.execute("select 1 from credit_ledger where clinician_id=%s and request_key=%s and kind='consume'",
                         (str(cid), request_key)).fetchone() is not None


def print_passes(cid) -> dict:
    """Pages this clinician bought a single print for, still running: {page slug: ends at}."""
    try:
        uuid.UUID(str(cid))
    except ValueError:
        return {}
    with _conn() as c:
        rows = c.execute("""select item, max(expires_at) e from entitlements where clinician_id=%s and plan='print'
                              and status='active' and starts_at <= now() and expires_at > now()
                            group by item""", (str(cid),)).fetchall()
    return {r["item"]: r["e"] for r in rows}


def _state(e: dict, now: datetime) -> str:
    if e["status"] == "cancelled":
        return "cancelled"
    if e["expires_at"] and e["expires_at"] <= now:
        return "expired"
    if e["starts_at"] > now:
        return "scheduled"
    if _counts_credits(e) and e["credits_used"] + e["credits_reserved"] >= e["credits_total"]:
        return "exhausted"
    return "active"


def entitlements(cid, include_old: bool = True) -> list[dict]:
    """Every entitlement with its state and remaining credits; records expiry in the ledger once."""
    now = _now()
    with _conn() as c, c.transaction():
        rows = [dict(r) for r in c.execute("select * from entitlements where clinician_id=%s order by created_at desc",
                                           (str(cid),)).fetchall()]
        for e in rows:
            e["state"] = _state(e, now)
            e["remaining"] = max(0, e["credits_total"] - e["credits_used"] - e["credits_reserved"])
            if e["state"] == "expired" and e["remaining"] > 0 and e["plan"] != "daily":
                c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, reason)
                             values (%s,%s,'expire',%s,'period ended') on conflict do nothing""",
                          (str(cid), str(e["id"]), -e["remaining"]))
    return [e for e in rows if include_old or e["state"] in ("active", "scheduled")]


def balance(cid) -> dict:
    """Usable credits now: {"guided": n, "direct": n, "any": n} (any = admin credits, for either type)."""
    ents = [e for e in entitlements(cid) if e["state"] == "active" and _counts_credits(e)]
    anyc = sum(e["remaining"] for e in ents if e["plan"] in _PAYS["direct"])
    out = {"any": anyc}
    for t in billing.REPORT_TYPES:
        out[t] = sum(e["remaining"] for e in ents if e["plan"] in _PAYS[t]
                     or (e["plan"] == "per_report" and e["report_type"] == t))
    out["growth"] = sum(e["remaining"] for e in ents if e["plan"] in _PAYS["growth"] and e["report_type"] == "growth")
    out["daily"] = sum(e["remaining"] for e in ents if e["plan"] == "daily")
    out["reel"] = 0
    return out


# --- Growth Studio's free script a day (Scale, BYOK Scale; migration 027) --------------------
_INDIA_DAY = "(now() at time zone 'Asia/Kolkata')::date"


def growth_daily_take(cid, request_key: str) -> bool:
    """Takes today's free script (India time) for this request. False if it was already taken today."""
    with _conn() as c, c.transaction():
        return c.execute(f"""insert into growth_daily_use (clinician_id, day, request_key)
                             values (%s, {_INDIA_DAY}, %s) on conflict do nothing returning day""",
                         (str(cid), request_key)).fetchone() is not None


def growth_daily_give_back(cid, request_key: str) -> None:
    """The generation failed: today's free script can be used again."""
    with _conn() as c, c.transaction():
        c.execute("delete from growth_daily_use where clinician_id=%s and request_key=%s", (str(cid), request_key))


# --- AI Reel Studio's edit a day (monthly Scale and BYOK Scale; migration 032) ------------------
def reel_daily_take(cid, request_key: str) -> bool:
    """Takes today's free reel edit (India time) for this reel job. False if it was already taken today. True again
    for the same job (a repeated Start)."""
    with _conn() as c, c.transaction():
        if c.execute(f"""select 1 from reel_daily_use where clinician_id=%s and day = {_INDIA_DAY} and request_key=%s""",
                     (str(cid), request_key)).fetchone():
            return True
        return c.execute(f"""insert into reel_daily_use (clinician_id, day, request_key)
                             values (%s, {_INDIA_DAY}, %s) on conflict do nothing returning day""",
                         (str(cid), request_key)).fetchone() is not None


def reel_daily_give_back(cid, request_key: str) -> None:
    """The edit failed: today's free reel edit can be used again."""
    with _conn() as c, c.transaction():
        c.execute("delete from reel_daily_use where clinician_id=%s and request_key=%s", (str(cid), request_key))


def reel_daily_used(cid) -> bool:
    with _conn() as c:
        return c.execute(f"select 1 from reel_daily_use where clinician_id=%s and day = {_INDIA_DAY}",
                         (str(cid),)).fetchone() is not None


# --- Growth Studio's free-guide PDF a day (Scale; migration 033) ------------------------------
def guide_daily_take(cid, request_key: str) -> bool:
    """Takes today's free-guide PDF (India time) for this request. False if it was already taken today."""
    with _conn() as c, c.transaction():
        return c.execute(f"""insert into guide_daily_use (clinician_id, day, request_key)
                             values (%s, {_INDIA_DAY}, %s) on conflict do nothing returning day""",
                         (str(cid), request_key)).fetchone() is not None


def guide_daily_give_back(cid, request_key: str) -> None:
    with _conn() as c, c.transaction():
        c.execute("delete from guide_daily_use where clinician_id=%s and request_key=%s", (str(cid), request_key))


def guide_daily_used(cid) -> bool:
    with _conn() as c:
        return c.execute(f"select 1 from guide_daily_use where clinician_id=%s and day = {_INDIA_DAY}",
                         (str(cid),)).fetchone() is not None


# --- BYOK Scale's own-key scripts and guides: a quiet cap a day (migration 033) ---------------
def byok_day_take(cid, request_key: str, cap: int) -> bool:
    """Counts one own-key AI script or guide today (India time). False once `cap` were made today."""
    with _conn() as c, c.transaction():
        c.execute("select pg_advisory_xact_lock(hashtext('byok_day:' || %s))", (str(cid),))
        n = c.execute(f"select count(*) as n from byok_day_use where clinician_id=%s and day = {_INDIA_DAY}",
                      (str(cid),)).fetchone()["n"]
        if n >= cap:
            return False
        c.execute(f"""insert into byok_day_use (clinician_id, day, request_key) values (%s, {_INDIA_DAY}, %s)
                      on conflict do nothing""", (str(cid), request_key))
        return True


def byok_day_give_back(cid, request_key: str) -> None:
    with _conn() as c, c.transaction():
        c.execute("delete from byok_day_use where clinician_id=%s and request_key=%s", (str(cid), request_key))


def byok_day_count(cid) -> int:
    with _conn() as c:
        return c.execute(f"select count(*) as n from byok_day_use where clinician_id=%s and day = {_INDIA_DAY}",
                         (str(cid),)).fetchone()["n"]


def growth_daily_used(cid) -> bool:
    with _conn() as c:
        return c.execute(f"select 1 from growth_daily_use where clinician_id=%s and day = {_INDIA_DAY}",
                         (str(cid),)).fetchone() is not None


def ledger(cid, limit: int = 100) -> list[dict]:
    """The clinician's credit history, newest first. A "consume" row shows what was used and for what (its held
    rows carry the amount and the reason); "release" rows likewise say what was given back."""
    with _conn() as c:
        return c.execute(
            """select l.id, l.entitlement_id, l.kind,
                      case when l.kind = 'consume' then coalesce(
                        (select sum(r.amount) from credit_ledger r where r.clinician_id = l.clinician_id
                           and r.request_key = l.request_key and r.kind = 'reserve'), l.amount)
                      else l.amount end amount,
                      coalesce(l.report_type, e.report_type) report_type, l.order_id,
                      coalesce(l.reason, (select r.reason from credit_ledger r where r.clinician_id = l.clinician_id
                         and r.request_key = l.request_key and r.kind = 'reserve' order by r.id limit 1)) reason,
                      l.created_at
               from credit_ledger l left join entitlements e on e.id = l.entitlement_id
               where l.clinician_id=%s order by l.id desc limit %s""", (str(cid), limit)).fetchall()


def orders(cid, limit: int = 100) -> list[dict]:
    with _conn() as c:
        return c.execute(f"select {_ORDER_COLS} from billing_orders o where o.clinician_id=%s "
                         f"order by o.created_at desc limit %s", (str(cid), limit)).fetchall()


# --- admin -----------------------------------------------------------------------------
def admin_grant(cid, plan: str, admin_id, reason: str, cfg: dict, credits: int | None, days: int | None) -> dict:
    """Manual activation (no payment): a plan for some days (Scale with its monthly reports), or a
    "manual" credit grant."""
    with _conn() as c, c.transaction():
        _lock(c, cid)
        ent = _grant(c, cid, plan, None, cfg, credits=credits, days=days, actor=admin_id, note=reason)
        _audit(c, admin_id, "billing_grant", cid, {"plan": plan, "credits": ent["credits_total"],
                                                    "expires_at": str(ent["expires_at"]), "reason": reason})
        return ent


def admin_extend(ent_id, days: int, admin_id, reason: str) -> dict | None:
    with _conn() as c, c.transaction():
        e = c.execute("select * from entitlements where id=%s for update", (str(ent_id),)).fetchone()
        if not e:
            return None
        base = max(e["expires_at"] or _now(), _now())
        row = c.execute("update entitlements set expires_at=%s, status='active' where id=%s returning *",
                        (base + timedelta(days=days), str(ent_id))).fetchone()
        _audit(c, admin_id, "billing_extend", e["clinician_id"],
               {"entitlement": str(ent_id), "days": days, "old_expiry": str(e["expires_at"]),
                "new_expiry": str(row["expires_at"]), "reason": reason})
        return dict(row)


def admin_set_status(ent_id, active: bool, admin_id, reason: str) -> dict | None:
    """Deactivate (cancel) or reactivate an entitlement. Not a refund: no money moves."""
    with _conn() as c, c.transaction():
        e = c.execute("select * from entitlements where id=%s for update", (str(ent_id),)).fetchone()
        if not e:
            return None
        row = c.execute("update entitlements set status=%s where id=%s returning *",
                        ("active" if active else "cancelled", str(ent_id))).fetchone()
        if active:
            c.execute("update entitlements set status='active' where parent_id=%s", (str(ent_id),))
        else:
            _cancel_children(c, e["clinician_id"], ent_id, admin_id, reason)
        remaining = e["credits_total"] - e["credits_used"] - e["credits_reserved"]
        if not active and remaining > 0:
            c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, actor_id, reason)
                         values (%s,%s,'revoke',%s,%s,%s)""", (str(e["clinician_id"]), str(ent_id), -remaining,
                                                               str(admin_id), reason))
        _audit(c, admin_id, "billing_activate" if active else "billing_deactivate", e["clinician_id"],
               {"entitlement": str(ent_id), "reason": reason})
        return dict(row)


def admin_adjust(cid, delta: int, admin_id, reason: str, kind: str = "report") -> None:
    """+n: a manual grant of n credits (no expiry). −n: removes n unused credits, soonest-expiring first. `kind`
    "report" (report credits) or "growth" (Growth Studio credits, today's free ones included)."""
    growth = kind == "growth"
    with _conn() as c, c.transaction():
        _lock(c, cid)
        if delta > 0:
            ent = c.execute("""insert into entitlements (clinician_id, plan, report_type, credits_total, note, created_by)
                               values (%s,%s,%s,%s,%s,%s) returning id""",
                            (str(cid), "growth_pack" if growth else "manual", "growth" if growth else None, delta,
                             reason, str(admin_id))).fetchone()
            c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, actor_id, reason)
                         values (%s,%s,'adjust',%s,%s,%s)""", (str(cid), str(ent["id"]), delta, str(admin_id), reason))
        else:
            left = -delta
            rows = c.execute(
                """select id, credits_total - credits_used - credits_reserved r from entitlements
                   where clinician_id=%s and status='active' and starts_at <= now()
                     and (expires_at is null or expires_at > now())
                     and credits_used + credits_reserved < credits_total
                     and (coalesce(report_type, '') = 'growth') = %s and report_type is distinct from 'reel'
                   order by expires_at nulls last, created_at for update""", (str(cid), growth)).fetchall()
            if sum(r["r"] for r in rows) < left:
                raise NoCredit()
            for r in rows:
                take = min(left, r["r"])
                if take <= 0:
                    break
                c.execute("update entitlements set credits_total = credits_total - %s where id=%s", (take, str(r["id"])))
                c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, actor_id, reason)
                             values (%s,%s,'adjust',%s,%s,%s)""", (str(cid), str(r["id"]), -take, str(admin_id), reason))
                left -= take
        _audit(c, admin_id, "billing_adjust", cid, {"delta": delta, "kind": kind, "reason": reason})


def record_refund(order_id, refund_id: str, amount: int, admin_id, revoke: bool, reason: str) -> None:
    """A refund requested through Razorpay: pending until Razorpay reports it processed (refund_settled).
    Optionally cancels the order's remaining credits. Money only ever moves through Razorpay's refund."""
    with _conn() as c, c.transaction():
        o = c.execute("select * from billing_orders where id=%s for update", (str(order_id),)).fetchone()
        c.execute("""update billing_orders set refund_status='pending', provider_refund_id=%s, updated_at=now()
                     where id=%s""", (refund_id, str(order_id)))
        if revoke:
            e = c.execute("select * from entitlements where order_id=%s for update", (str(order_id),)).fetchone()
            if e and e["status"] == "active":
                c.execute("update entitlements set status='cancelled' where id=%s", (str(e["id"]),))
                remaining = e["credits_total"] - e["credits_used"] - e["credits_reserved"]
                if remaining > 0:
                    c.execute("""insert into credit_ledger (clinician_id, entitlement_id, kind, amount, order_id,
                                   actor_id, reason) values (%s,%s,'revoke',%s,%s,%s,%s)""",
                              (str(o["clinician_id"]), str(e["id"]), -remaining, str(order_id), str(admin_id),
                               "refund"))
                _cancel_children(c, o["clinician_id"], e["id"], admin_id, "refund", order_id)
        _audit(c, admin_id, "billing_refund", o["clinician_id"],
               {"order": str(order_id), "amount": amount, "refund": refund_id, "revoke": revoke, "reason": reason})


def refund_settled(provider_refund_id: str, amount: int, status: str) -> bool:
    """Razorpay says the refund was processed (or failed). Applied once per refund: a repeated
    report finds the refund no longer pending and changes nothing."""
    with _conn() as c:
        row = c.execute(
            """update billing_orders set
                 refunded_amount = refunded_amount + case when %(st)s='processed' then %(amt)s else 0 end,
                 refund_status = case when %(st)s <> 'processed' then 'failed'
                                      when refunded_amount + %(amt)s >= amount then 'refunded' else 'partial' end,
                 updated_at = now()
               where provider_refund_id=%(rid)s and refund_status='pending' returning id""",
            {"st": status, "amt": amount, "rid": provider_refund_id}).fetchone()
        return row is not None


def _audit(c, admin_id, action: str, target, detail: dict) -> None:
    c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,%s,%s,%s)",
              (str(admin_id), action, str(target), json.dumps(detail, default=str)))


def admin_users(plan: str | None, state: str | None, q: str | None, pay: str | None,
                since=None, until=None, limit: int = 200) -> list[dict]:
    """Clinicians with their latest subscription-type entitlement, credits and last payment."""
    with _conn() as c:
        rows = c.execute(
            """select c.id, c.full_name, u.email, c.level, c.verification_status,
                 (select row_to_json(e) from (select id, plan, status, credits_total, credits_used, credits_reserved,
                    starts_at, expires_at, created_at, period from entitlements where clinician_id=c.id
                    and plan not in ('per_report','print','scale_extra') and coalesce(period, '') <> 'allowance'
                    order by created_at desc limit 1) e) as latest,
                 (select coalesce(sum(credits_total - credits_used - credits_reserved), 0) from entitlements
                    where clinician_id=c.id and status='active' and starts_at <= now()
                      and (expires_at is null or expires_at > now())) as remaining,
                 (select count(*) from credit_ledger where clinician_id=c.id and kind='consume') as reports_charged,
                 (select row_to_json(o) from (select id, plan, status, amount, currency, provider_order_id,
                    provider_payment_id, created_at, paid_at, refund_status from billing_orders
                    where clinician_id=c.id order by created_at desc limit 1) o) as last_order,
                 (select status from byok_credentials where clinician_id=c.id) as byok_status
               from clinicians c left join auth.users u on u.id = c.id
               where (%(q)s::text is null or c.full_name ilike %(like)s or u.email ilike %(like)s
                      or c.id::text = %(q)s)
               order by c.created_at desc limit %(limit)s""",
            {"q": q, "like": f"%{q}%" if q else None, "limit": limit}).fetchall()
    now = _now()
    out = []
    for r in rows:
        r = dict(r)
        lat = r["latest"]
        if lat:
            for k in ("starts_at", "expires_at", "created_at"):
                if lat.get(k):
                    lat[k] = datetime.fromisoformat(lat[k])
            lat["state"] = _state(lat, now)
        r["state"] = lat["state"] if lat else "none"
        r["plan"] = lat["plan"] if lat else None
        lo = r["last_order"]
        if plan and r["plan"] != plan:
            continue
        if state and r["state"] != state:
            continue
        if pay and (not lo or lo["status"] != pay):
            continue
        if since and (not lat or lat["created_at"] < since):
            continue
        if until and (not lat or not lat.get("expires_at") or lat["expires_at"] > until):
            continue
        out.append(r)
    return out


def admin_user(cid) -> dict:
    with _conn() as c:
        audit = c.execute("""select a.created_at, a.action, a.detail, a.actor_id, u.email as actor_email
                             from admin_audit a left join auth.users u on u.id = a.actor_id
                             where a.target_id=%s and a.action like 'billing_%%' order by a.id desc limit 100""",
                          (str(cid),)).fetchall()
        byok = c.execute("select last4, status, last_error, validated_at, updated_at from byok_credentials "
                         "where clinician_id=%s", (str(cid),)).fetchone()
    return {"entitlements": entitlements(cid), "orders": orders(cid), "ledger": ledger(cid, 200),
            "audit": audit, "byok": byok}


def admin_orders(status: str | None, plan: str | None, q: str | None, since=None, until=None,
                 limit: int = 300) -> list[dict]:
    with _conn() as c:
        return c.execute(
            f"""select {_ORDER_COLS}, c.full_name, u.email, e.id as entitlement_id
                from billing_orders o join clinicians c on c.id=o.clinician_id left join auth.users u on u.id=c.id
                left join entitlements e on e.order_id=o.id
                where (%(status)s::text is null or o.status=%(status)s or (%(status)s='refunded' and o.refund_status is not null))
                  and (%(plan)s::text is null or o.plan=%(plan)s)
                  and (%(since)s::timestamptz is null or o.created_at >= %(since)s)
                  and (%(until)s::timestamptz is null or o.created_at < %(until)s)
                  and (%(q)s::text is null or o.id::text=%(q)s or o.provider_order_id=%(q)s or o.provider_payment_id=%(q)s
                       or c.full_name ilike %(like)s or u.email ilike %(like)s)
                order by o.created_at desc limit %(limit)s""",
            {"status": status, "plan": plan, "since": since, "until": until, "q": q,
             "like": f"%{q}%" if q else None, "limit": limit}).fetchall()


def revenue(since=None, until=None) -> dict:
    """Per plan: collected (paid minus refunded), refunded, pending and failed — in minor units.
    Only paid orders count as collected."""
    with _conn() as c:
        rows = c.execute(
            """select plan, currency,
                 coalesce(sum(amount - refunded_amount) filter (where status='paid'), 0) collected,
                 coalesce(sum(refunded_amount) filter (where status='paid'), 0) refunded,
                 count(*) filter (where status='paid') paid_count,
                 coalesce(sum(amount) filter (where status in ('created','pending')), 0) pending,
                 count(*) filter (where status in ('created','pending')) pending_count,
                 coalesce(sum(amount) filter (where status='failed'), 0) failed,
                 count(*) filter (where status='failed') failed_count
               from billing_orders
               where (%(since)s::timestamptz is null or created_at >= %(since)s)
                 and (%(until)s::timestamptz is null or created_at < %(until)s)
               group by plan, currency order by plan""", {"since": since, "until": until}).fetchall()
    return {"by_plan": rows}


def credits_usage(since=None, until=None) -> list[dict]:
    """Growth Studio credits spent, per action: how many times, credits in all, of which today's free ones.
    Only delivered work counts (held credits given back for a failure are not spent). Counts only, no case text."""
    with _conn() as c:
        return c.execute(
            # A longer video's extra hold ("<job>:more", "AI video edit (longer video)") is part of the same video.
            """select case when r.reason = 'AI video edit (longer video)' then 'AI video edit'
                           else coalesce(r.reason, 'Other') end action,
                      count(distinct regexp_replace(r.request_key, ':more$', '')) uses,
                      coalesce(sum(-r.amount), 0) credits,
                      coalesce(sum(-r.amount) filter (where e.plan = 'daily'), 0) free_credits
               from credit_ledger r join entitlements e on e.id = r.entitlement_id
               where r.kind = 'reserve' and e.report_type = 'growth'
                 and exists (select 1 from credit_ledger k where k.kind = 'consume' and k.clinician_id = r.clinician_id
                               and k.request_key = r.request_key)
                 and (%(since)s::timestamptz is null or r.created_at >= %(since)s)
                 and (%(until)s::timestamptz is null or r.created_at < %(until)s)
               group by 1 order by 3 desc""", {"since": since, "until": until}).fetchall()


# --- BYOK ------------------------------------------------------------------------------
def byok_get(cid) -> dict | None:
    with _conn() as c:
        return c.execute("select * from byok_credentials where clinician_id=%s", (str(cid),)).fetchone()


def byok_save(cid, sealed, status: str, error: str | None) -> None:
    with _conn() as c:
        c.execute(
            """insert into byok_credentials (clinician_id, ciphertext, nonce, key_version, last4, status, last_error,
                                              validated_at)
               values (%s,%s,%s,%s,%s,%s,%s, now())
               on conflict (clinician_id) do update set ciphertext=excluded.ciphertext, nonce=excluded.nonce,
                 key_version=excluded.key_version, last4=excluded.last4, status=excluded.status,
                 last_error=excluded.last_error, validated_at=now(), updated_at=now()""",
            (str(cid), sealed.ciphertext, sealed.nonce, sealed.key_version, sealed.last4, status, error))


def byok_mark(cid, status: str, error: str | None) -> None:
    with _conn() as c:
        c.execute("""update byok_credentials set status=%s, last_error=%s, validated_at=now(), updated_at=now()
                     where clinician_id=%s""", (status, error, str(cid)))


def byok_delete(cid) -> bool:
    with _conn() as c:
        return c.execute("delete from byok_credentials where clinician_id=%s returning clinician_id",
                         (str(cid),)).fetchone() is not None


def byok_log(cid, report_type: str, outcome: str) -> None:
    with _conn() as c:
        c.execute("insert into byok_usage (clinician_id, report_type, outcome) values (%s,%s,%s)",
                  (str(cid), report_type, outcome))


def byok_stats(days: int = 30) -> dict:
    with _conn() as c:
        rows = c.execute("""select outcome, report_type, count(*) n, count(distinct clinician_id) clinicians
                            from byok_usage where created_at > now() - make_interval(days => %s)
                            group by outcome, report_type order by outcome""", (days,)).fetchall()
        keys = c.execute("select status, count(*) n from byok_credentials group by status").fetchall()
    return {"days": days, "usage": rows, "keys": {r["status"]: r["n"] for r in keys}}


def new_request_key() -> str:
    return uuid.uuid4().hex
