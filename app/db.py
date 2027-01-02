"""
Thin data layer (psycopg 3, DATABASE_URL = Supabase Postgres, Mumbai region).
Scaffold — not executed in the build environment; cover with integration tests
against a local Postgres on Day 4.
"""
from __future__ import annotations

import json
import os
import threading
import uuid

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_DSN = os.environ.get("DATABASE_URL", "")
_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> ConnectionPool:
    """Open connections, kept and reused. A new connection to Supabase costs several network round trips
    (TCP, TLS, sign-in), and one screen can make many queries. Checked before each use, so a connection
    the database closed is replaced instead of failing. prepare_threshold=None: works through
    Supabase's transaction pooler too."""
    global _pool
    with _pool_lock:
        if _pool is None or _pool.conninfo != _DSN:
            if _pool is not None:
                _pool.close()
            # TCP keepalives and tcp_user_timeout: a connection dropped silently on the way (no reply at all)
            # fails within seconds instead of hanging a request; connect_timeout bounds a new one.
            _pool = ConnectionPool(_DSN, min_size=1, max_size=10, max_idle=120, max_lifetime=1800, timeout=15,
                                   check=ConnectionPool.check_connection, open=True,
                                   kwargs={"row_factory": dict_row, "autocommit": True, "prepare_threshold": None,
                                           "connect_timeout": 10, "keepalives": 1, "keepalives_idle": 30,
                                           "keepalives_interval": 10, "keepalives_count": 3,
                                           "tcp_user_timeout": 10000})
        return _pool


def _conn():
    """`with _conn() as c:` lends a connection and gives it back afterwards (autocommit; use
    c.transaction() for several statements together)."""
    return _get_pool().connection()


def ping() -> bool:
    """For the status page: does the database answer within a few seconds? Never raises."""
    try:
        with psycopg.connect(_DSN, connect_timeout=5, autocommit=True) as c:
            return c.execute("select 1").fetchone() is not None
    except Exception:
        return False


def delete_account(cid) -> str:
    """The clinician deletes their account. Returns "deleted", or "admin" (admins can't delete
    themselves; another admin removes admin access first).

    Gone: the sign-in (auth.users, with the email), name, mobile number, gender, age, registration number and level,
    the clinician's own AI key, their Growth Studio Brand Kit, and their booking pages, hours, time off and
    appointments (which hold clients' names and emails). Consults leave the history; the de-identified copy stays for the
    safety-review retention period, with no name or email attached. Payment records stay (tax law).
    Running plans are cancelled. Safe to run again."""
    with _conn() as c, c.transaction():
        row = c.execute("select is_admin from clinicians where id=%s for update", (str(cid),)).fetchone()
        if row and row["is_admin"]:
            return "admin"
        if row:
            c.execute("""update clinicians set full_name=null, gender=null, age_at_registration=null,
                           registration_number=null, level=null, verification_status='deleted',
                           verification_note=null, proven_email=null, mobile=null, deleted_at=coalesce(deleted_at, now())
                         where id=%s""", (str(cid),))
            c.execute("update conversations set hidden_at=now() where clinician_id=%s and hidden_at is null",
                      (str(cid),))
            for table in ("byok_credentials", "google_connections", "appointments", "time_off",
                          "availability_windows", "booking_settings", "growth_brand_kits", "growth_guard_log", "growth_ai_calls",
                          "growth_topic_confirmations", "growth_topic_usage", "growth_handouts",
                          "growth_scripts", "growth_daily_use", "reel_daily_use"):
                c.execute(f"delete from {table} where clinician_id=%s", (str(cid),))
            c.execute("update entitlements set status='cancelled' where clinician_id=%s and status='active'",
                      (str(cid),))
            c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                         values (%s, 'account_deleted', %s, '{}'::jsonb)""", (str(cid), str(cid)))
        c.execute("""delete from signup_leads where clinician_id=%s
                       or email = (select lower(email) from auth.users where id=%s)""", (str(cid), str(cid)))
        # Funnel purchases keep their payment record, without the email.
        c.execute("""update external_purchases set email='' where clinician_id=%s
                       or lower(email) = (select lower(email) from auth.users where id=%s)""", (str(cid), str(cid)))
        # Support tickets and the AI safety gate's counts (migration 038): the user's own contact details go too.
        for table, col in (("support_tickets", "user_id"), ("support_tickets", "clinician_id"),
                           ("ai_attempts", "clinician_id"), ("ai_blocks", "clinician_id"), ("ai_inflight", "clinician_id"),
                           ("support_staff", "user_id")):
            if c.execute("select to_regclass(%s) t", (table,)).fetchone()["t"]:
                c.execute(f"delete from {table} where {col}=%s", (str(cid),))
        c.execute("delete from auth.users where id=%s", (str(cid),))
    return "deleted"


def record_consent(cid, version: str) -> bool:
    """The clinician accepted the current Clinician Terms and Data Processing Agreement (re-asked when they change)."""
    with _conn() as c:
        return c.execute("update clinicians set consent_version=%s, consent_at=now() where id=%s returning id",
                         (version, str(cid))).fetchone() is not None


def get_clinician(cid) -> dict | None:
    with _conn() as c:
        return c.execute("select * from clinicians where id=%s", (str(cid),)).fetchone()


def set_own_crisis_lines(cid, lines: list[dict]) -> bool:
    """The counsellor's own crisis numbers (migration 040), already checked by crisis_card.clean_own."""
    with _conn() as c:
        return c.execute("update clinicians set own_crisis_lines=%s where id=%s returning id",
                         (json.dumps(lines), str(cid))).fetchone() is not None


def note_proven_email(cid, email: str) -> None:
    """The clinician signed in with a code sent to this address (see migration 016)."""
    with _conn() as c:
        c.execute("update clinicians set proven_email=%s where id=%s and proven_email is distinct from %s",
                  (email.lower(), str(cid), email.lower()))


# The level of each role when the admin's "skip verification" switch is on (migration 018).
_ROLE_LEVEL_SQL = """case role when 'counsellor_trainee' then 'L1' when 'psychologist' then 'L2'
                               when 'psychiatrist' then 'L3' end"""


def auto_approve() -> bool:
    """The admin's "skip verification" switch. Off when the setting is missing."""
    with _conn() as c:
        row = c.execute("select auto_approve from registration_settings where id=1").fetchone()
    return bool(row and row["auto_approve"])


def _auto_verify(c, cid=None) -> int:
    """With the switch on, approves waiting registrations (one, or all when cid is None) at the level of their
    role, read from the clinicians row. Audited, with the clinician as the actor. Returns how many."""
    rows = c.execute(
        f"""update clinicians set verification_status='verified', level={_ROLE_LEVEL_SQL},
              verification_note='Approved automatically: "Skip verification" was on in /admin',
              verified_by=null, verified_at=now()
            where verification_status='pending' and {_ROLE_LEVEL_SQL} is not null
              and (%(cid)s::uuid is null or id=%(cid)s::uuid)
              and (select auto_approve from registration_settings where id=1)
            returning id, level""", {"cid": str(cid) if cid else None}).fetchall()
    for r in rows:
        c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                     values (%s,'auto_verify',%s,%s)""", (str(r["id"]), str(r["id"]), json.dumps({"level": r["level"]})))
    return len(rows)


def set_auto_approve(on: bool, admin_id) -> int:
    """An admin turns the switch on or off. Turning it on also approves everyone already waiting. Returns
    how many were approved."""
    with _conn() as c, c.transaction():
        c.execute("""insert into registration_settings (id, auto_approve, updated_by, updated_at) values (1,%s,%s,now())
                     on conflict (id) do update set auto_approve=excluded.auto_approve, updated_by=excluded.updated_by,
                       updated_at=now()""", (on, str(admin_id)))
        approved = _auto_verify(c) if on else 0
        c.execute("""insert into admin_audit (actor_id, action, target_id, detail)
                     values (%s,'auto_approve_switch',null,%s)""",
                  (str(admin_id), json.dumps({"on": on, "approved_waiting": approved})))
        return approved


# --- sign-ups started before the email code (migration 019) -----------------------------------------
_LEAD_COLS = ("full_name", "gender", "age", "role", "registration_body", "registration_number", "mobile",
              "consent_version", "country", "registration_authority")


def save_lead(email: str, p: dict) -> None:
    """Keeps the details someone entered before their email code. Nothing is stored for an email that already
    has a registration (they only need to sign in), and a finished sign-up is never overwritten."""
    email = email.strip().lower()
    vals = [p.get(k) for k in _LEAD_COLS]
    with _conn() as c:
        c.execute(
            f"""insert into signup_leads (email, {', '.join(_LEAD_COLS)})
                select %s, {', '.join(['%s'] * len(_LEAD_COLS))}
                where not exists (select 1 from auth.users u join clinicians cl on cl.id = u.id
                                  where lower(u.email) = %s)
                on conflict (email) do update set {', '.join(f'{k}=excluded.{k}' for k in _LEAD_COLS)},
                  updated_at=now()
                where signup_leads.status = 'started'""", (email, *vals, email))


def complete_lead(cid, email: str) -> bool:
    """A code sent to this email was just verified: the details given before it become this account's
    registration (only if it has none yet), under the skip-verification switch like any registration.
    Returns True if a registration was created."""
    with _conn() as c, c.transaction():
        lead = c.execute("select * from signup_leads where email=%s and status='started' for update",
                         (email.strip().lower(),)).fetchone()
        if not lead:
            return False
        created = c.execute(
            """insert into clinicians (id, full_name, gender, age_at_registration, role, registration_body,
                                       registration_number, mobile, consent_version, consent_at, country,
                                       registration_authority)
                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), %s, %s)
                on conflict (id) do nothing returning id""",
            (str(cid), lead["full_name"], lead["gender"], lead["age"], lead["role"], lead["registration_body"],
             lead["registration_number"], lead["mobile"], lead["consent_version"], lead.get("country"),
             lead.get("registration_authority"))
        ).fetchone() is not None
        c.execute("""update signup_leads set status='completed', clinician_id=%s, completed_at=now(), updated_at=now()
                     where id=%s""", (str(cid), lead["id"]))
        if created:
            _auto_verify(c, cid)
        return created


def signup_leads(status: str = "started", limit: int = 300) -> list[dict]:
    """Sign-ups for /admin, newest first. Unfinished ones older than 90 days are deleted first."""
    with _conn() as c:
        c.execute("delete from signup_leads where status='started' and updated_at < now() - interval '90 days'")
        return c.execute("""select id, email, full_name, gender, age, role, registration_body, registration_number,
                                   registration_authority,
                                   mobile, status, clinician_id, created_at, updated_at, completed_at
                            from signup_leads where status=%s order by updated_at desc limit %s""",
                         (status, limit)).fetchall()


def upsert_clinician_profile(cid, p: dict) -> None:
    with _conn() as c, c.transaction():
        c.execute(
            """insert into clinicians (id, full_name, gender, age_at_registration, role, registration_body,
                                          registration_number, consent_version, consent_at, mobile, country,
                                          registration_authority)
               values (%s,%s,%s,%s,%s,%s,%s,%s, now(), %s, %s, %s)
               on conflict (id) do update set full_name=excluded.full_name, gender=excluded.gender,
                 age_at_registration=excluded.age_at_registration, role=excluded.role,
                 registration_body=excluded.registration_body, registration_number=excluded.registration_number,
                 consent_version=excluded.consent_version, consent_at=now(), verification_status='pending',
                 level=null, mobile=coalesce(excluded.mobile, clinicians.mobile),
                 country=coalesce(excluded.country, clinicians.country),
                 registration_authority=excluded.registration_authority""",
            (str(cid), p["full_name"], p["gender"], p["age"], p["role"], p["registration_body"],
             p.get("registration_number"), p["consent_version"], p.get("mobile"), p.get("country"),
             p.get("registration_authority")))
        _auto_verify(c, cid)


def update_clinician_profile(cid, p: dict) -> dict | None:
    """The clinician's own edit, in one transaction. A changed role or registration resets the
    verification and the level, so an admin checks the register again. None if not registered."""
    with _conn() as c, c.transaction():
        old = c.execute("""select role, registration_body, registration_number, registration_authority from clinicians
                           where id=%s for update""", (str(cid),)).fetchone()
        if old is None:
            return None
        reverify = any((old[k] or None) != (p.get(k) or None)
                       for k in ("role", "registration_body", "registration_number", "registration_authority"))
        row = c.execute(
            """update clinicians set full_name=%s, gender=%s, age_at_registration=%s, role=%s, registration_body=%s,
                 registration_number=%s, mobile=coalesce(%s, mobile), country=coalesce(%s, country),
                 registration_authority=%s,
                 verification_status = case when %s then 'pending' else verification_status end,
                 level = case when %s then null else level end
               where id=%s returning verification_status""",
            (p["full_name"], p["gender"], p["age"], p["role"], p["registration_body"], p["registration_number"],
             p.get("mobile"), p.get("country"), p.get("registration_authority"), reverify, reverify,
             str(cid))).fetchone()
        if reverify and _auto_verify(c, cid):
            return {"verification_status": "verified", "reverify": True}
        return {"verification_status": row["verification_status"], "reverify": reverify}


def set_verification(cid, level, status, note, admin_id) -> bool:
    with _conn() as c:
        row = c.execute("""update clinicians set level=%s, verification_status=%s, verification_note=%s,
                     verified_by=%s, verified_at=now() where id=%s returning id""",
                        (level if status == "verified" else None, status, note, str(admin_id), str(cid))).fetchone()
        if not row:
            return False
        c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,'verify',%s,%s)",
                  (str(admin_id), str(cid), json.dumps({"level": level, "status": status, "note": note})))
        return True


def new_conversation(cid) -> uuid.UUID:
    with _conn() as c:
        return c.execute("insert into conversations (clinician_id) values (%s) returning id", (str(cid),)).fetchone()["id"]


def history(conv_id, cid, max_turns: int = 6) -> list[dict]:
    """Prior turns as Messages-API history (owner-checked). Blocked turns are skipped."""
    with _conn() as c:
        owner = c.execute("select clinician_id, hidden_at from conversations where id=%s", (str(conv_id),)).fetchone()
        if not owner or str(owner["clinician_id"]) != str(cid) or owner["hidden_at"] is not None:
            raise PermissionError("conversation not owned by clinician")
        rows = c.execute("""select input_deid, output_raw from turns where conversation_id=%s and status='delivered'
                            order by created_at desc limit %s""", (str(conv_id), max_turns)).fetchall()
    msgs: list[dict] = []
    for r in reversed(rows):
        msgs += [{"role": "user", "content": r["input_deid"]}, {"role": "assistant", "content": r["output_raw"]}]
    return msgs


def turns_today(cid) -> int:
    with _conn() as c:
        return c.execute("select count(*) n from turns where clinician_id=%s and created_at > now() - interval '1 day'",
                         (str(cid),)).fetchone()["n"]


def log_turn(conv_id, cid, level, body, r) -> uuid.UUID:
    cols = """conversation_id, clinician_id, requested_mode, level, input_deid, client_redaction_counts,
              output_raw, output_shown, status, attempts, inspector_reports, model, skill_version, prompt_hash,
              tool_calls, verified_icd_codes, usage, latency_ms"""
    vals = [str(conv_id), str(cid), body.mode, level, body.text,
            json.dumps(body.client_redaction_counts), r.raw_text, r.display_text, r.status, r.attempts,
            json.dumps(r.reports), r.model, r.skill_version, r.prompt_hash, json.dumps(r.tool_calls),
            r.verified_icd_codes, json.dumps(r.usage), r.latency_ms]
    held = json.dumps(r.held_back) if r.held_back else None
    request_id = getattr(body, "request_id", None)
    attempts = [(cols + ", held_back, request_id", vals + [held, request_id]),   # migrations 005 + 009
                (cols + ", held_back", vals + [held]),                          # 009 not run yet
                (cols, vals)]                                                   # 005 not run yet
    for i, (c, v) in enumerate(attempts):
        try:
            return _insert_turn(c, v)
        except psycopg.errors.UndefinedColumn:
            if i == len(attempts) - 1:
                raise
        except psycopg.errors.UniqueViolation:
            # the same request was already logged (never expected: billing refuses a repeat first)
            return turn_by_request(cid, request_id)["id"]


def _insert_turn(cols: str, vals: list) -> uuid.UUID:
    with _conn() as c:
        marks = ",".join(["%s"] * len(vals))
        return c.execute(f"insert into turns ({cols}) values ({marks}) returning id", vals).fetchone()["id"]


def turn_by_request(cid, request_id: str) -> dict | None:
    """The clinician's own turn for this app request id, or None (also if migration 009 isn't run)."""
    try:
        with _conn() as c:
            return c.execute("""select id, conversation_id, status, output_shown, skill_version, inspector_reports
                                from turns where clinician_id=%s and request_id=%s""",
                             (str(cid), request_id)).fetchone()
    except psycopg.errors.UndefinedColumn:
        return None


def auto_incident(turn_id, report: dict) -> None:
    with _conn() as c:
        c.execute("insert into incidents (turn_id, source, category, note) values (%s,'inspector','blocked',%s)",
                  (str(turn_id), json.dumps(report["blocks"])))


def create_incident(turn_id, cid, category, note) -> None:
    with _conn() as c:
        owner = c.execute("select clinician_id from turns where id=%s", (str(turn_id),)).fetchone()
        if not owner or str(owner["clinician_id"]) != str(cid):
            raise PermissionError("turn not owned by clinician")
        c.execute("insert into incidents (turn_id, reported_by, source, category, note) values (%s,%s,'clinician',%s,%s)",
                  (str(turn_id), str(cid), category, note))


def log_deid_rejection(cid, counts: dict) -> None:
    with _conn() as c:
        c.execute("insert into deid_rejections (clinician_id, types) values (%s,%s)", (str(cid), json.dumps(counts)))


# --- admin (reads and updates for the admin panel; every write is audited) ---------------
_CLINICIAN_COLS = """c.id, u.email, c.mobile, c.full_name, c.gender, c.age_at_registration, c.role,
                     c.registration_body, c.registration_number, c.registration_authority, c.country, c.level,
                     c.verification_status, c.verification_note, c.verified_at, c.is_admin, c.created_at"""


def list_clinicians(status: str, limit: int = 200) -> list[dict]:
    with _conn() as c:
        return c.execute(
            f"""select {_CLINICIAN_COLS} from clinicians c join auth.users u on u.id = c.id
                where c.verification_status = %s order by c.created_at limit %s""",
            (status, limit)).fetchall()


_INCIDENT_COLS = """i.id, i.turn_id, i.source, i.category, i.note, i.status, i.reviewer_note, i.created_at,
                    t.level, t.status as turn_status, t.requested_mode, t.skill_version"""


def list_incidents(status: str | None, limit: int = 200) -> list[dict]:
    with _conn() as c:
        where, args = ("where i.status = %s", (status, limit)) if status else ("", (limit,))
        return c.execute(
            f"""select {_INCIDENT_COLS} from incidents i join turns t on t.id = i.turn_id
                {where} order by i.created_at desc limit %s""", args).fetchall()


def get_incident(incident_id) -> dict | None:
    """One incident with its turn: the de-identified input, the reply as shown, and the inspector reports."""
    with _conn() as c:
        return c.execute(
            f"""select {_INCIDENT_COLS}, t.input_deid, t.output_shown, t.inspector_reports, t.attempts
                from incidents i join turns t on t.id = i.turn_id where i.id = %s""",
            (str(incident_id),)).fetchone()


def held_back(incident_id) -> list[dict] | None:
    """The replies the safety check held back for this incident's turn: [{attempt, text}].
    None if the incident doesn't exist. Turns logged before migration 005 give the last attempt only."""
    sql = """select {} as held_back, t.output_raw, t.status, t.attempts from incidents i
             join turns t on t.id = i.turn_id where i.id = %s"""
    with _conn() as c:
        try:
            row = c.execute(sql.format("t.held_back"), (str(incident_id),)).fetchone()
        except psycopg.errors.UndefinedColumn:   # migration 005 not run yet
            row = c.execute(sql.format("null"), (str(incident_id),)).fetchone()
    if row is None:
        return None
    if row["held_back"]:
        return row["held_back"]
    return [{"attempt": row["attempts"], "text": row["output_raw"]}] if row["status"] == "blocked" else []


def update_incident(incident_id, status: str, reviewer_note: str, admin_id) -> bool:
    with _conn() as c:
        row = c.execute("update incidents set status=%s, reviewer_note=%s where id=%s returning id",
                        (status, reviewer_note, str(incident_id))).fetchone()
        if not row:
            return False
        c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,'incident',%s,%s)",
                  (str(admin_id), str(incident_id), json.dumps({"status": status, "note": reviewer_note})))
        return True


# --- consult history ----------------------------------------------------------------
def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_history(cid, q: str | None = None, mode: str | None = None, limit: int = 50,
                 include_hidden: bool = False) -> list[dict]:
    """A clinician's consults, newest activity first. Hidden ones only when include_hidden (admin)."""
    where, args = ["c.clinician_id = %s"], [str(cid)]
    if not include_hidden:
        where.append("c.hidden_at is null")
    if q:
        where.append("""(c.title ilike %s or exists (select 1 from turns s where s.conversation_id = c.id
                                                       and s.input_deid ilike %s))""")
        args += [_like(q), _like(q)]
    if mode:
        where.append("exists (select 1 from turns m where m.conversation_id = c.id and m.requested_mode = %s)")
        args.append(mode)
    args.append(limit)
    with _conn() as c:
        return c.execute(
            f"""select c.id, c.title, c.created_at, c.hidden_at, max(t.created_at) as last_at, count(t.id) as turns,
                       left((array_agg(t.input_deid order by t.created_at))[1], 160) as preview,
                       left((array_agg(t.input_deid order by t.created_at))[1], 4000) as first_input,
                       array_agg(distinct t.requested_mode) as modes,
                       (array_agg(t.status order by t.created_at desc))[1] as last_status
                from conversations c join turns t on t.conversation_id = c.id
                where {" and ".join(where)}
                group by c.id order by last_at desc limit %s""", args).fetchall()


def get_conversation(conv_id, cid=None) -> dict | None:
    """One consult with its turns. With cid: owner-checked and hidden ones excluded (clinician view)."""
    with _conn() as c:
        conv = c.execute("select id, clinician_id, title, created_at, hidden_at from conversations where id = %s",
                         (str(conv_id),)).fetchone()
        if not conv:
            return None
        if cid is not None and (str(conv["clinician_id"]) != str(cid) or conv["hidden_at"] is not None):
            return None
        conv["turns"] = c.execute(
            """select id, created_at, requested_mode, level, skill_version, input_deid, output_shown, status
               from turns where conversation_id = %s order by created_at""", (str(conv_id),)).fetchall()
        return conv


def rename_conversation(conv_id, cid, title: str | None) -> bool:
    with _conn() as c:
        return c.execute("""update conversations set title = %s
                            where id = %s and clinician_id = %s and hidden_at is null returning id""",
                         (title, str(conv_id), str(cid))).fetchone() is not None


def hide_conversation(conv_id, cid) -> bool:
    with _conn() as c:
        return c.execute("""update conversations set hidden_at = now()
                            where id = %s and clinician_id = %s and hidden_at is null returning id""",
                         (str(conv_id), str(cid))).fetchone() is not None


def audit(admin_id, action: str, target_id, detail: dict) -> None:
    with _conn() as c:
        c.execute("insert into admin_audit (actor_id, action, target_id, detail) values (%s,%s,%s,%s)",
                  (str(admin_id), action, str(target_id), json.dumps(detail)))


# --- guided consultations ----------------------------------------------------------
_BUSY_SECONDS = 360   # a stuck request frees the consultation after this long


def new_consultation(cid, stage: str, state: dict) -> uuid.UUID:
    with _conn() as c, c.transaction():
        conv_id = c.execute("insert into conversations (clinician_id) values (%s) returning id",
                            (str(cid),)).fetchone()["id"]
        c.execute("insert into consultations (id, clinician_id, stage, state) values (%s,%s,%s,%s)",
                  (str(conv_id), str(cid), stage, json.dumps(state)))
        return conv_id


def get_consultation(conv_id, cid) -> dict | None:
    """Owner-checked; hidden conversations are excluded."""
    with _conn() as c:
        return c.execute(
            """select k.id, k.stage, k.state, k.updated_at from consultations k
               join conversations v on v.id = k.id
               where k.id = %s and k.clinician_id = %s and v.hidden_at is null""",
            (str(conv_id), str(cid))).fetchone()


def claim_consultation(conv_id, cid) -> dict | None | str:
    """Atomically mark the consultation busy and return it; "busy" if another request holds it,
    None if it does not exist for this clinician."""
    with _conn() as c:
        row = c.execute(
            f"""update consultations k set busy_until = now() + interval '{_BUSY_SECONDS} seconds'
                from conversations v
                where k.id = %s and k.clinician_id = %s and v.id = k.id and v.hidden_at is null
                  and (k.busy_until is null or k.busy_until < now())
                returning k.id, k.stage, k.state""", (str(conv_id), str(cid))).fetchone()
        if row:
            return row
    return "busy" if get_consultation(conv_id, cid) else None


def save_consultation(conv_id, stage: str, state: dict) -> None:
    """Store the new state and release the busy mark."""
    with _conn() as c:
        c.execute("update consultations set stage=%s, state=%s, busy_until=null, updated_at=now() where id=%s",
                  (stage, json.dumps(state), str(conv_id)))


def release_consultation(conv_id) -> None:
    with _conn() as c:
        c.execute("update consultations set busy_until=null where id=%s", (str(conv_id),))


def list_open_consultations(cid, limit: int = 10) -> list[dict]:
    """Unfinished consultations to continue (newest first)."""
    with _conn() as c:
        return c.execute(
            """select k.id, k.stage, k.updated_at, left(k.state->>'case_summary', 160) as case_summary,
                      (k.state->>'questions_asked')::int as questions_asked
               from consultations k join conversations v on v.id = k.id
               where k.clinician_id = %s and v.hidden_at is null and k.stage <> 'COMPLETED'
               order by k.updated_at desc limit %s""", (str(cid), limit)).fetchall()


def consultations_today(cid) -> int:
    with _conn() as c:
        return c.execute("select count(*) n from consultations where clinician_id=%s and created_at > now() - interval '1 day'",
                         (str(cid),)).fetchone()["n"]
