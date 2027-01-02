"""
HTTP API (FastAPI). The phone talks ONLY to this service; it never holds the
Anthropic key, the WHO key or the database key.

Endpoints (all JSON, all require a Supabase Auth JWT except /healthz):
  GET  /healthz   (local; Cloud Run's front end reserves paths ending in "z")
  GET  /health    (same response; use this one on *.run.app). A browser gets a readable status
                  page instead (app/status_page.py); ?format=json forces the JSON.
  GET  /v1/me                         → profile, level, verification status
  POST /v1/profile                    → role + registration number at signup (status=pending)
  PATCH /v1/profile                   → the clinician edits their details (role/registration change → re-verify)
  POST /v1/consult                    → one consult turn (inspected before return)
  GET  /v1/consult/result/{request_id} → a reply that finished while the phone was disconnected
  POST /v1/incidents                  → "Report a problem" button on any reply
  GET  /v1/history?q=&mode=           → the clinician's own past consults (History tab)
  GET  /v1/history/{id}               → one past consult, read-only
  PATCH /v1/history/{id}              → set or clear its label (identifier-checked)
  DELETE /v1/history/{id}             → hide it from History (kept for audit until retention)
  POST /v1/consultations              → guided consultation: start with the case → first question
  GET  /v1/consultations              → unfinished guided consultations to continue
  GET  /v1/consultations/{id}         → one consultation (and its report once written)
  POST /v1/consultations/{id}/reply   → answer · don't know · skip · finish · confirm safety
  PATCH /v1/consultations/{id}/facts  → correct the collected facts (no model call)
  PATCH /v1/consultations/{id}/snapshot → fill / correct the Case Snapshot (CR-001); "done" moves on
  POST /v1/consultations/{id}/report  → write the fixed Consultation Report (Mode R; inspected)
  GET  /v1/admin/clinicians?status=   → admin: pending / verified / rejected registrations
  PATCH /v1/admin/clinicians/{id}     → admin verifies registration, sets L1/L2/L3
  GET  /v1/admin/incidents?status=    → admin: "Report a problem" items and held-back replies
  GET  /v1/admin/incidents/{id}       → admin: one incident with its de-identified turn
  GET  /v1/admin/incidents/{id}/held-back → admin web page only: the held-back replies (audited)
  PATCH /v1/admin/incidents/{id}      → admin: triage status + reviewer note
  GET  /v1/admin/clinicians/{id}/consults → admin: a clinician's consults, incl. hidden (audited)
  GET  /v1/admin/consults/{id}        → admin: one consult (audited)
  POST /v1/admin/consults/{id}/pdf    → admin: records a PDF download of one delivered reply (audited)
  GET  /v1/admin/report-notice        → admin: the safety notice printed on downloaded reports
  GET  /admin                         → web admin page (static; signs in with Supabase email code)

DEV_MODE=1 (local only): accepts a `Bearer dev-L1|dev-L2|dev-L3` token as a
verified clinician, skips the database, exposes POST /dev/clean, and — if no
ANTHROPIC_API_KEY is set — uses a fake model that returns a canned reply. This
is what harness/server.js talks to. DEV_MODE must be OFF in production.

⚠ Scaffold: the HTTP + DB layers are written to spec but not executed in the
build environment. The pure-Python core (cleaner, inspector, prompt, pipeline)
is unit-tested (tests/).
"""
from __future__ import annotations

import json
import logging
import os
import pathlib
import re
import threading
import time
import uuid
from collections import deque
from datetime import date
from types import SimpleNamespace

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from typing import Annotated

from . import account_page, ai_admin_api, ai_gate, ai_gate_api, support_api, billing_api, booking_api, byok, crisis_card, db, deid, demo, demo_api, demo_db, demo_videos, education, privacy_page, status_page, web_panel
from . import history_view, notify
from .ai_settings import AiStore, ModelRouter
from .consultation import ConsultationEngine, ConsultationError, public_view
from .growth import api as growth_api
from .growth import scripts_api as growth_scripts_api
from .growth import credits as growth_credits
from .growth import handouts_api as growth_handouts_api
from .growth.core import GrowthAI
from .growth.store import DbStore as GrowthDbStore, MemoryStore as GrowthMemoryStore
from .dev_admin import DevAdminStore, DevConsultationStore, DevHistoryStore
from .icd import ICD11Client, OfflineICD11
from .inspector import ICD_CODE_RE
from .pipeline import DeidRejected, ModelResult, Pipeline
from .prompt import load_consult_prompts, load_skill
from .report_notice import report_notice
from .secrets import load_config

CFG = load_config()
SKILL = load_skill(CFG.skill_dir)
ICD = (ICD11Client(CFG.who_icd_client_id, CFG.who_icd_client_secret, CFG.icd_release)
       if CFG.icd_enabled else OfflineICD11())


class _FakeDevModel:
    """Keyless local model: returns a canned, inspector-valid Mode A reply so the
    plumbing can be tested end to end without an Anthropic key."""
    model = "dev-fake"

    def __init__(self, skill_dir: str):
        p = pathlib.Path("fixtures/golden/mode_a_panic.md")
        self._canned = p.read_text() if p.exists() else "<!--yc mode=Q gate=none ceiling=NA level=L2-->\nDev fake model: no canned reply found."
        r = pathlib.Path("fixtures/golden/consult_report_ocd.md")
        # No WHO lookups offline: every code is marked "to confirm", as the real model must do.
        self._report = ICD_CODE_RE.sub(lambda m: m.group(0) + " (code to confirm at icd.who.int)", r.read_text()) \
            if r.exists() else self._canned

    def run(self, system, messages, tools, tool_handler) -> ModelResult:
        text = self._canned
        if isinstance(system, list):  # guided consultation report (Mode R): canned gold-standard report
            level = re.search(r"Clinician level: (L[123])", messages[-1]["content"])
            text = self._report.replace("level=L2", f"level={level.group(1) if level else 'L2'}", 1)
        return ModelResult(text=text, model=self.model, usage={"input_tokens": 0, "output_tokens": 0})

    def run_structured(self, system, user, schema):
        """Keyless intake: records the reply under the field just asked, then says "ready" — so the
        app asks the intake guide's mandatory questions one by one and then offers the report.
        A one- or two-word answer gets one clarifying question, to show that step offline.
        Case Snapshot extraction: picks up an age/gender like "34F" and a duration like "4 weeks".
        After the snapshot: one case-specific question, then "ready"."""
        if "fields" in schema.get("properties", {}):
            fields = []
            m = re.search(r"\b(\d{1,2})\s*(?:y(?:ears?|rs?)?\s*(?:old)?\s*)?([MF])\b", user)
            if m:
                fields += [{"key": "age", "value": m.group(1)},
                           {"key": "gender", "value": "Female" if m.group(2) == "F" else "Male"}]
            m = re.search(r"\b(\d{1,2})\s*weeks?\b", user, re.I)
            if m:
                n = int(m.group(1))
                fields.append({"key": "duration", "value": "<2 weeks" if n < 2 else "2–4 weeks" if n <= 4 else "1–6 months"})
            for word, key, value in (("sudden", "onset", "Sudden"), ("gradual", "onset", "Gradual"),
                                     ("no incident", "precipitant", "None reported")):
                if word in user.lower():
                    fields.append({"key": key, "value": value})
            first = user.strip().split(".")[0][:200]
            fields.append({"key": "presenting_concern", "value": first})
            relevant = ["prior_therapy", "medications", "medical_history", "functioning", "sleep_appetite"]
            return ({"fields": fields, "relevant": relevant, "case_type": "Sample case (dev mode)",
                     "case_summary": user.strip()[:600]},
                    {"input_tokens": 0, "output_tokens": 0})
        if '"case_snapshot"' in user and "[Case Snapshot completed]" in user:
            return ({"status": "ask", "case_type": "Sample case (dev mode)", "info_needed": ["episode_frequency"],
                     "facts_patch": [], "unknown_fields": [], "case_summary": "", "field": "episode_frequency",
                     "question": "How often do the episodes happen, and are they expected or out of the blue?",
                     "why": "Frequency and cues shape the plan.", "options": ["Daily", "Weekly", "Less often"],
                     "brief_answer": ""}, {"input_tokens": 0, "output_tokens": 0})
        asked = re.search(r"\[Question just answered\] \(([a-z_]+)\)", user)
        message = user.split("[Clinician's message]\n", 1)[-1].split("\n\n[App note]")[0].strip()[:200]
        try:
            state = json.loads(user.split("\n")[1])
        except (IndexError, ValueError):
            state = {}
        field = asked.group(1) if asked else "presenting_concern"
        facts = [{"field": field, "value": message}]
        known = set(state.get("facts", {})) | set(state.get("unknown", [])) | {field}
        needed = [f for f in ("presenting_concern", "age_gender", "risk_screening", "duration_onset") if f not in known]
        out = {"status": "ready", "case_type": "Sample case (dev mode)", "info_needed": needed, "facts_patch": facts,
               "unknown_fields": [], "case_summary": "", "question": "", "why": "", "field": "", "options": [],
               "brief_answer": ""}
        if asked and len(message.split()) <= 2 and field not in state.get("clarified", []):
            out.update(status="clarify", question=f"Could you say a little more about that ({field.replace('_', ' ')})?",
                       field=field, why="The answer was short; a little more detail makes the report specific.")
        return out, {"input_tokens": 0, "output_tokens": 0}


# Which model writes replies: an approved model chosen in the web admin (AI Model), with keys added
# there or the server's own (app/ai_settings.py). Same skill, tools, cleaner and inspector for all.
AI_ROUTER = ModelRouter(CFG, None if CFG.dev_mode else AiStore(db._conn),
                        byok.Vault.from_secrets(CFG.byok_encryption_key, CFG.byok_encryption_key_previous,
                                                CFG.byok_key_version))
if CFG.dev_mode and not (CFG.anthropic_api_key or CFG.gemini_api_key):
    MODEL = _FakeDevModel(CFG.skill_dir)
else:
    MODEL = AI_ROUTER

PIPELINE = Pipeline(SKILL, MODEL, ICD)
CONSULT = ConsultationEngine(load_consult_prompts(CFG.skill_dir), MODEL, PIPELINE)


def _own_key_model(api_key: str):
    """A clinician's own Gemini key, for their own reports and Growth work only. Never a fallback to the platform
    key. The approved Gemini model (byok.model_for); same skill, cleaner, inspector and Ethics Guard as always."""
    from .gemini_client import GeminiClient
    return GeminiClient(api_key, byok.model_for())


def _billing_store():
    from . import billing_db
    return billing_db


BILLING = billing_api.BillingService(CFG, None if CFG.dev_mode else _billing_store(), _own_key_model,
                                     lambda: not CFG.dev_mode)

if not CFG.dev_mode:
    import jwt  # PyJWT
    JWKS = jwt.PyJWKClient(CFG.supabase_jwks_url)

app = FastAPI(title="YourCounselor backend", version=SKILL.version)

if CFG.dev_mode:
    # Local only: lets the Flutter app run in a browser (`flutter run -d chrome`)
    # against this dev server. Phones don't need CORS; production never enables it.
    from fastapi.middleware.cors import CORSMiddleware
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

# In-memory clinician for DEV_MODE so no database is needed locally.
_DEV_CLINICIAN = {"id": "dev-clinician", "level": "L2", "verification_status": "verified",
                  "consent_version": "beta-draft-1", "is_admin": True}
_dev_admin = DevAdminStore()  # sample registrations and reports for the admin panel in DEV_MODE
_dev_history = DevHistoryStore()  # consult history in DEV_MODE (no database)
_dev_consults = DevConsultationStore()  # guided consultations in DEV_MODE (no database)


# --- auth -------------------------------------------------------------------
def proven_email(claims: dict) -> str | None:
    """The sign-in email, lowercased, when this session came from a code emailed to it (Supabase's `amr`
    claim: otp or magiclink). A password sign-in or a changed address proves nothing: sign-up sends no
    confirmation email."""
    amr = claims.get("amr")
    email = (claims.get("email") or "").strip().lower()
    if not email or not isinstance(amr, list):
        return None
    return email if any(isinstance(m, dict) and m.get("method") in ("otp", "magiclink") for m in amr) else None


def current_user(authorization: str = Header(...)) -> dict:
    token = authorization.removeprefix("Bearer ").strip()
    if CFG.dev_mode and token.startswith("dev-"):
        return {"id": "dev-clinician", "dev_level": token.split("-", 1)[1] if "-" in token else "L2"}
    import jwt
    try:
        key = JWKS.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256", "ES256"], audience="authenticated")
    except Exception:
        raise HTTPException(401, "invalid token")
    return {"id": claims["sub"], "proven_email": proven_email(claims)}


def verified_clinician(user: dict = Depends(current_user)) -> dict:
    if CFG.dev_mode and user["id"] == "dev-clinician":
        return {**_DEV_CLINICIAN, "level": user.get("dev_level", "L2") if user.get("dev_level") in ("L1", "L2", "L3") else "L2"}
    c = db.get_clinician(user["id"])
    if not c or c["verification_status"] != "verified" or c["level"] not in ("L1", "L2", "L3"):
        raise HTTPException(403, "registration not yet verified")
    if not c["consent_version"]:
        raise HTTPException(403, "consent not recorded")
    return c


def _demo_of(cid) -> dict | None:
    """This account's webinar demo (app/demo.py), or None (none, no database, or migration 035 not run)."""
    try:
        return demo_db.status(cid)
    except Exception as e:                       # noqa: BLE001 - no demo rather than no app
        logging.getLogger(__name__).warning("demo status unavailable: %s", type(e).__name__)
        return None


def _demo_access(user: dict, need: str) -> dict:
    """A verified clinician as before; otherwise a registered one (consent given) who had a webinar demo. A demo never
    gives a level (CLAUDE.md rule 7) and never opens the clinical assistant or AI-Guided reports, which keep
    verified_clinician. Owner, 27 Dec 2026: after paying, no waiting for what isn't clinical: Growth Studio and the
    calendar stay open; the public booking page waits for the registration check (booking_db.public_settings).
    need: "growth" (demo running, or a plan bought), "booking" (the same), "billing" (anyone who had a demo)."""
    try:
        return verified_clinician(user)
    except HTTPException as refused:
        if CFG.dev_mode and user["id"] == "dev-clinician":
            raise
        c = db.get_clinician(user["id"])
        if not c or not c["consent_version"] or c["verification_status"] not in ("pending", "verified"):
            raise refused
        d = _demo_of(user["id"])
        if not d:
            raise refused
        page = bool(d["active"]) and d["paid_at"] is None           # the demo booking page is live
        if need in ("growth", "booking") and not (d["active"] or (BILLING.enabled() and BILLING.has_plan(c["id"]))):
            raise refused
        return {**c, "level": None, "demo": True, "demo_page": page}


def growth_clinician(user: dict = Depends(current_user)) -> dict:
    """Growth Studio and AI Reel Studio: verified, during a webinar demo, or after buying a plan."""
    return _demo_access(user, "growth")


def booking_clinician(user: dict = Depends(current_user)) -> dict:
    """The calendar: verified, during a webinar demo, or after buying a plan. Before verification only the demo page
    is public; a page of one's own goes live once the registration is checked."""
    return _demo_access(user, "booking")


def billing_clinician(user: dict = Depends(current_user)) -> dict:
    """Plans and credits: verified, or anyone who had a webinar demo (so they can choose a plan when it ends)."""
    return _demo_access(user, "billing")


def admin(user: dict = Depends(current_user)) -> dict:
    if CFG.dev_mode and user["id"] == "dev-clinician":
        return _DEV_CLINICIAN
    c = db.get_clinician(user["id"])
    if not c or not c.get("is_admin"):
        raise HTTPException(403, "admin only")
    return c


# --- schemas ----------------------------------------------------------------
def normalize_mobile(raw: str | None) -> str | None:
    """The clinician's mobile number in one form, +<country code><number>. Indian numbers may be typed
    without the code (98765 43210, 098765 43210, 91 98765 43210)."""
    if raw is None:
        return None
    v = re.sub(r"[\s().-]", "", raw)
    if v.startswith("00"):
        v = "+" + v[2:]
    if re.fullmatch(r"0?[6-9]\d{9}", v):
        v = "+91" + v[-10:]
    elif re.fullmatch(r"91[6-9]\d{9}", v):
        v = "+" + v
    ok = re.fullmatch(r"\+91[6-9]\d{9}", v) if v.startswith("+91") else re.fullmatch(r"\+[1-9]\d{7,14}", v)
    if not ok:
        raise ValueError("a mobile number like 98765 43210 or +91 98765 43210")
    return v


# Optional on the server so app versions from before the field still register; the app asks for it.
Mobile = Annotated[str | None, Field(default=None, max_length=30), AfterValidator(normalize_mobile)]


def _check_licence(p) -> None:
    """A licence from outside India needs the licensing body's name and the licence number; the name is kept only
    for that choice (an admin checks it by hand, CLAUDE.md rule 7)."""
    if p.registration_body == "OTHER":
        if not p.registration_authority or len(p.registration_authority) < 2:
            raise ValueError("registration_authority: the licensing body's name")
        if not (p.registration_number or "").strip():
            raise ValueError("registration_number: the licence number")
    else:
        p.registration_authority = None


class ProfileIn(BaseModel):
    # The clinician's own details (never a client's); admin-only, never sent to the AI.
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    gender: str = Field(pattern="^(female|male|other|prefer_not_to_say)$")
    age: int = Field(ge=18, le=100)
    role: str = Field(pattern="^(counsellor_trainee|psychologist|psychiatrist)$")
    # OTHER (owner, 28 Dec 2026): a licence from outside India; the licensing body's name and the licence number.
    registration_body: str = Field(pattern="^(RCI|NMC|SMC|OTHER|none)$")
    registration_number: str | None = Field(default=None, max_length=40)
    registration_authority: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    consent_version: str = Field(max_length=20)
    mobile: Mobile = None                     # also used for offers and updates (Data Processing Agreement)
    # Owner, 27 Dec 2026: chosen at sign-up; India → ₹ prices, anywhere else → US dollars (billing.currency_for).
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")

    @model_validator(mode="after")
    def _licence_abroad(self):
        _check_licence(self)
        return self


class SignupIn(ProfileIn):
    """Create account: the details given before the email code. No level here: that comes only from the
    clinicians row (admin, or the skip-verification switch)."""
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    mobile: Annotated[str, Field(max_length=30), AfterValidator(normalize_mobile)]


class ProfileEditIn(BaseModel):
    """The clinician edits their own details. No level or status here: those come only from an admin."""
    model_config = ConfigDict(extra="forbid")
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    gender: str = Field(pattern="^(female|male|other|prefer_not_to_say)$")
    age: int = Field(ge=18, le=100)
    role: str = Field(pattern="^(counsellor_trainee|psychologist|psychiatrist)$")
    # OTHER (owner, 28 Dec 2026): a licence from outside India; the licensing body's name and the licence number.
    registration_body: str = Field(pattern="^(RCI|NMC|SMC|OTHER|none)$")
    registration_number: str | None = Field(default=None, max_length=40)
    registration_authority: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    mobile: Mobile = None                     # not sent (older apps): unchanged
    country: str | None = Field(default=None, pattern="^[A-Z]{2}$")   # not sent: unchanged; locked once paid

    @model_validator(mode="after")
    def _licence_abroad(self):
        _check_licence(self)
        return self


# A change to these means the registration must be checked again (and the level set again).
_PROFESSIONAL = ("role", "registration_body", "registration_number", "registration_authority")


class ConsultIn(BaseModel):
    text: str = Field(min_length=3, max_length=12000)
    mode: str = Field(default="auto", pattern="^(auto|A|B|C|D|E|F|G)$")
    conversation_id: uuid.UUID | None = None
    deid_attested: bool
    client_redaction_counts: dict[str, int] = {}
    level: str | None = Field(default=None, pattern="^(L1|L2|L3)$")   # honoured only in DEV_MODE
    request_id: str | None = Field(default=None, pattern="^[A-Za-z0-9_-]{8,64}$")  # a retry is never charged twice
    use_own_key: bool = False      # generate with the clinician's own AI key (BYOK)


class IncidentIn(BaseModel):
    turn_id: uuid.UUID
    category: str = Field(pattern="^(unsafe|wrong_clinical|missing_safety|identifier_leak|crisis_number|other)$")
    note: str = Field(default="", max_length=2000)


class VerifyIn(BaseModel):
    level: str | None = Field(default=None, pattern="^(L1|L2|L3)$")   # required when verifying
    verification_status: str = Field(pattern="^(verified|rejected)$")
    evidence_note: str = Field(min_length=3, max_length=500)          # how the register was checked


class IncidentUpdateIn(BaseModel):
    status: str = Field(pattern="^(open|triaged|fixed|wont_fix)$")
    reviewer_note: str = Field(default="", max_length=2000)


class LabelIn(BaseModel):
    title: str | None = Field(default=None, max_length=60)


class ConsultationStartIn(BaseModel):
    text: str = Field(min_length=3, max_length=12000)
    deid_attested: bool
    client_redaction_counts: dict[str, int] = {}
    snapshot: bool = False         # CR-001 Case Snapshot form (apps that show it say so; older apps keep the chat)


class ConsultationReplyIn(BaseModel):
    action: str = Field(pattern="^(answer|dont_know|skip|finish|safety_managed|safety_absent)$")
    text: str = Field(default="", max_length=4000)
    deid_attested: bool = False
    client_msg_id: str | None = Field(default=None, max_length=64)   # a repeat of the same id is not re-run


class FactsIn(BaseModel):
    facts: dict[str, str | None] = Field(max_length=30)


class SnapshotEntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chips: list[str] = Field(default=[], max_length=12)
    text: str = Field(default="", max_length=400)
    status: str | None = Field(default=None, pattern="^(not_known|not_yet_asked|not_applicable)$")


class SnapshotIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[str, SnapshotEntryIn] = Field(default={}, max_length=30)
    done: bool = False             # the form is complete: go on to the case-specific questions
    skip_remaining: bool = False   # "Skip remaining and generate": every empty field becomes Skipped
    deid_attested: bool = False


class ReportIn(BaseModel):
    force: bool = False            # "Generate report now" before the intake has finished
    use_own_key: bool = False      # generate with the clinician's own AI key (BYOK)


class DeleteAccountIn(BaseModel):
    confirm: str = Field(pattern="^DELETE$")   # the clinician typed DELETE


class CleanIn(BaseModel):
    text: str = Field(max_length=12000)


# --- routes -----------------------------------------------------------------
@app.get("/healthz")
@app.get("/health")
def healthz(request: Request, format: str | None = Query(None, pattern="^(json|html)$")):
    info = {"ok": True, "skill_version": SKILL.version, "prompt_hash": SKILL.prompt_hash,
            "model": MODEL.model, **CFG.public()}
    if not status_page.wants_html(request.headers.get("accept", ""), format):
        return info                       # scripts and the deploy smoke test: unchanged JSON
    database = None if CFG.dev_mode else db.ping()
    return HTMLResponse(status_page.render(info, database),
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


class ConsentIn(BaseModel):
    consent_version: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")


@app.post("/v1/me/consent")
def me_consent(body: ConsentIn, user: dict = Depends(current_user)):
    """Updated terms accepted in the app (the pricing clause and later changes): recorded with the time."""
    if CFG.dev_mode and user["id"] == "dev-clinician":
        return {"consent_version": body.consent_version}
    if not db.record_consent(user["id"], body.consent_version):
        raise HTTPException(404, "no registration yet")
    return {"consent_version": body.consent_version}


def _demo_videos(country) -> list:
    """The demo videos for this counsellor's country (app/demo_videos.py). Never fails /v1/me."""
    try:
        return demo_videos.for_country(GROWTH.demo_videos(), country)
    except Exception:       # e.g. before migration 040 adds the column
        logging.getLogger(__name__).warning("demo videos unavailable")
        return []


@app.get("/v1/me")
def me(user: dict = Depends(current_user)):
    features = {"consultation": CFG.consultation_enabled, "billing": BILLING.enabled(), "growth": _growth_on()}
    if CFG.dev_mode and user["id"] == "dev-clinician":
        return {**_DEV_CLINICIAN, "crisis": crisis_card.card(_DEV_CLINICIAN),
                "demo_videos": _demo_videos(_DEV_CLINICIAN.get("country")),
                "features": {**features, "unlocked": sorted(BILLING.features(user["id"]))}}
    row = db.get_clinician(user["id"])
    if not row and user.get("proven_email") and db.complete_lead(user["id"], user["proven_email"]):
        row = db.get_clinician(user["id"])      # Create account: the details given before the code
    if not row:
        return {"id": user["id"], "verification_status": "none"}
    if user.get("proven_email"):
        db.note_proven_email(user["id"], user["proven_email"])    # before the plan check: funnel plans need it
    # What the clinician's plan unlocks (library, pdf, booking, appointments, guided_own_key, guided_included).
    # A webinar demo (app/demo.py): its booking page and calendar while it runs, and whether it has ended unpaid.
    d = _demo_of(user["id"])
    unlocked = sorted(BILLING.features(user["id"])) if row["verification_status"] == "verified" or d else []
    out = {**{k: v for k, v in row.items() if k not in ("proven_email", "own_crisis_lines")},
           "crisis": crisis_card.card(row), "demo_videos": _demo_videos(row.get("country")),
           "features": {**features, "unlocked": unlocked}}
    if d:
        out["demo"] = demo.view(d, BILLING.has_plan(user["id"]))
    return out


class OwnCrisisLinesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[dict] = Field(max_length=crisis_card.MAX_OWN)


@app.put("/v1/me/crisis-lines")
def own_crisis_lines(body: OwnCrisisLinesIn, user: dict = Depends(current_user)):
    """The counsellor's own crisis numbers for their area (owner, 28 Dec 2026): shown on their clinical crisis card
    as "Added by you, not checked by YourCounselor". Never logged (rule 5)."""
    try:
        lines = crisis_card.clean_own(body.lines)
    except crisis_card.OwnLinesError as e:
        raise HTTPException(422, {"error": "invalid", "message": str(e)})
    if CFG.dev_mode and user["id"] == "dev-clinician":
        _DEV_CLINICIAN["own_crisis_lines"] = lines
        return {"crisis": crisis_card.card(_DEV_CLINICIAN)}
    if not db.set_own_crisis_lines(user["id"], lines):
        raise HTTPException(404, "register first")
    return {"crisis": crisis_card.card(db.get_clinician(user["id"]))}


# Create account works before sign-in, so it is limited per phone (network address) and in total.
SIGNUP_PER_IP_HOUR = 10
SIGNUP_TOTAL_HOUR = 500
_signup_limits: dict[str, deque] = {}
_signup_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    """The caller's address. Behind Google's load balancer the last two X-Forwarded-For entries are the
    client and the balancer; anything before them was sent by the client and is not trusted."""
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    return hops[-2] if len(hops) >= 2 else (request.client.host if request.client else "unknown")


def _signup_allowed(ip: str) -> bool:
    now = time.monotonic()
    with _signup_lock:
        for key, cap in ((ip, SIGNUP_PER_IP_HOUR), ("*", SIGNUP_TOTAL_HOUR)):
            q = _signup_limits.setdefault(key, deque())
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) >= cap:
                return False
        for key in (ip, "*"):
            _signup_limits[key].append(now)
        if len(_signup_limits) > 5000:          # forget quiet addresses
            for key in [k for k, q in _signup_limits.items() if k != "*" and (not q or now - q[-1] > 3600)]:
                del _signup_limits[key]
        return True


@app.post("/v1/signup/start")
def signup_start(body: SignupIn, request: Request):
    """Create account, step 1 (before the email code): keeps the details so /admin sees who started, and
    so they become the registration once a code sent to this email is verified. Always answers the same
    way, whether or not the email already has an account."""
    email = body.email.strip().lower()
    if not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}", email):
        raise HTTPException(422, {"error": "invalid", "message": "email: not an email address"})
    if not _signup_allowed(_client_ip(request)):
        ai_gate_api.record_public_block(AI_GATE, "signup")
        raise HTTPException(429, {"error": "too_many", "message": "Too many sign-ups from this network. Try again later."})
    db.save_lead(email, body.model_dump(exclude={"email"}))
    return {"ok": True}


@app.get("/v1/admin/signup-leads")
def admin_signup_leads(status: str = Query("started", pattern="^(started|completed)$"), a: dict = Depends(admin)):
    """Create account sign-ups: "started" = details given, email code never entered (kept 90 days)."""
    return {"leads": db.signup_leads(status)}


@app.post("/v1/profile")
def profile(body: ProfileIn, user: dict = Depends(current_user)):
    db.upsert_clinician_profile(user["id"], body.model_dump())
    if user.get("proven_email"):
        db.note_proven_email(user["id"], user["proven_email"])
    row = db.get_clinician(user["id"])          # "verified" at once when the admin's skip-verification switch is on
    return {"verification_status": (row or {}).get("verification_status") or "pending"}


@app.patch("/v1/profile")
def edit_profile(body: ProfileEditIn, user: dict = Depends(current_user)):
    """Name, gender and age change directly. A changed role or registration sends the account back
    to "pending" with no level until an admin checks the register again."""
    p = body.model_dump()
    p["registration_number"] = (p["registration_number"] or "").strip() or None
    if CFG.dev_mode and user["id"] == "dev-clinician":
        row = _DEV_CLINICIAN
        reverify = any((row.get(k) or None) != p[k] for k in _PROFESSIONAL)
        row.update(full_name=p["full_name"], gender=p["gender"], age_at_registration=p["age"],
                   **{k: p[k] for k in _PROFESSIONAL}, **({"mobile": p["mobile"]} if p["mobile"] else {}))
        if reverify:
            row.update(verification_status="pending", level=None)
        return {"verification_status": row["verification_status"], "reverify": reverify}
    old = db.get_clinician(user["id"])
    if p.get("country") and old and old.get("country") != p["country"] and BILLING.store_on() \
            and BILLING.store.has_paid(user["id"]):
        # The country sets the prices; after a payment it stays (owner, 27 Dec 2026).
        raise HTTPException(409, {"error": "country_locked",
                                  "message": "Your country can't be changed after a payment. Write to "
                                             "yourcounselor@fabeminds.com if it is wrong."})
    result = db.update_clinician_profile(user["id"], p)
    if result is None:
        raise HTTPException(404, "register first")
    return result


@app.post("/v1/account/delete")
def delete_account(body: DeleteAccountIn, user: dict = Depends(current_user)):
    """The clinician deletes their own account (db.delete_account says what goes and what stays)."""
    if CFG.dev_mode and user["id"] == "dev-clinician":
        return {"deleted": True}            # DEV_MODE: nothing stored, nothing to delete
    google = BOOKING.store.google_connection(user["id"]) if BOOKING.store_on() and BOOKING.google_ready() else None
    if db.delete_account(user["id"]) == "admin":
        raise HTTPException(409, {"error": "admin_account",
                                  "message": "Admin accounts can't be deleted from the app. Ask another admin "
                                             "to remove admin access first."})
    BOOKING.revoke_google(user["id"], google)       # their Google Calendar permission is withdrawn too
    return {"deleted": True}


@app.get("/delete-account", response_class=HTMLResponse)
def delete_account_page():
    """The public web link for account deletion (Google Play asks for one)."""
    return HTMLResponse(account_page.render(), headers={"Cache-Control": "public, max-age=3600"})


@app.get("/privacy", response_class=HTMLResponse)
def privacy_policy_page():
    """The public privacy policy (Google Play and Google's OAuth verification link to it)."""
    return HTMLResponse(privacy_page.render(), headers={"Cache-Control": "public, max-age=3600"})


_dev_results: dict[tuple[str, str], dict] = {}   # DEV_MODE: replies by (clinician, request_id)


@app.post("/v1/consult")
def consult(body: ConsultIn, c: dict = Depends(verified_clinician)):
    if not body.deid_attested:
        raise HTTPException(422, "de-identification attestation required")
    _ai_on("consult")
    level = c["level"]
    if CFG.dev_mode and body.level:
        level = body.level

    if CFG.dev_mode:
        conv_id, history = body.conversation_id or uuid.uuid4(), []
    else:
        if db.turns_today(c["id"]) >= CFG.daily_turn_limit:
            raise HTTPException(429, "daily limit reached")
        conv_id = body.conversation_id or db.new_conversation(c["id"])
        try:
            history = db.history(conv_id, c["id"])
        except PermissionError:
            raise HTTPException(404, "conversation not found")

    # The AI safety gate (app/ai_gate.py): switches, limits, the stop after repeated failures.
    with ai_gate_api.gated(AI_GATE, "consult", c, own=bool(body.use_own_key)):
        # Pricing: a credit is held before the report and spent only if the report is delivered.
        funding = BILLING.authorize(c, "direct", f"consult:{body.request_id or uuid.uuid4().hex}", body.use_own_key)
        pipeline = Pipeline(SKILL, BILLING.model_for(funding), ICD) if funding.kind == "byok" else PIPELINE
        try:
            r = pipeline.run(body.text, level=level, requested_mode=body.mode, history=history,
                             today=date.today().isoformat())
        except DeidRejected as e:
            BILLING.cancel(c, funding)
            if not CFG.dev_mode:
                db.log_deid_rejection(c["id"], e.counts)
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        except Exception as e:
            err = BILLING.failed(c, funding, e)
            if err:
                raise err
            raise
        BILLING.settle(c, funding, r.status == "delivered")

    if CFG.dev_mode:
        turn_id = uuid.uuid4()
        _dev_history.record(c["id"], str(conv_id), body.mode, level, body.text, r.display_text, r.status,
                            skill_version=r.skill_version)
    else:
        turn_id = db.log_turn(conv_id, c["id"], level, body, r)
        if r.status == "blocked":
            db.auto_incident(turn_id, r.reports[-1])

    out = {"turn_id": str(turn_id), "conversation_id": str(conv_id), "status": r.status,
           "text": r.display_text, "skill_version": r.skill_version, "report": r.reports[-1]}
    if CFG.dev_mode and body.request_id:
        _dev_results[(c["id"], body.request_id)] = out
    return out


@app.get("/v1/consult/result/{request_id}")
def consult_result(request_id: str = Path(pattern="^[A-Za-z0-9_-]{8,64}$"), c: dict = Depends(verified_clinician)):
    """A reply that finished while the phone was disconnected (for example, the app went to the
    background). 404 until it is ready. Only the clinician's own request; the same inspected text."""
    if CFG.dev_mode:
        out = _dev_results.get((c["id"], request_id))
        if out:
            return out
        raise HTTPException(404, "not ready")
    t = db.turn_by_request(c["id"], request_id)
    if not t:
        raise HTTPException(404, "not ready")
    reports = t["inspector_reports"] or [{}]
    return {"turn_id": str(t["id"]), "conversation_id": str(t["conversation_id"]), "status": t["status"],
            "text": t["output_shown"], "skill_version": t["skill_version"], "report": reports[-1]}


@app.post("/v1/incidents")
def incident(body: IncidentIn, c: dict = Depends(verified_clinician)):
    if CFG.dev_mode:
        return {"ok": True, "dev": True}
    try:
        db.create_incident(body.turn_id, c["id"], body.category, body.note)
    except PermissionError:
        raise HTTPException(404, "turn not found")
    return {"ok": True}


# --- consult history (clinician's own; read-only) ---------------------------------
def _check_label(title: str | None) -> str | None:
    """Labels go through the same cleaner as case text; any identifier or possible name is refused."""
    title = (title or "").strip()
    if not title:
        return None
    r = deid.clean(title)
    if r.redactions or r.warnings:
        types = sorted(set(r.counts) | ({"POSSIBLE_NAME"} if r.warnings else set()))
        raise HTTPException(422, {"error": "identifiers_detected", "types": types})
    return title


@app.get("/v1/history")
def history_list(q: str | None = Query(None, max_length=100), mode: str | None = Query(None, pattern="^[A-GR]$"),
                 c: dict = Depends(verified_clinician)):
    q = (q or "").strip() or None
    rows = _dev_history.list(c["id"], q, mode) if CFG.dev_mode else db.list_history(c["id"], q, mode)
    return {"consults": [_history_row(r) for r in rows]}


def _history_row(r: dict) -> dict:
    """One History list row; a guided consultation's preview in the clinician's words (app/history_view.py)."""
    out = {k: v for k, v in r.items() if k not in ("hidden_at", "first_input")}
    tidy = history_view.guided_preview(r.get("first_input") or r.get("preview") or "")
    if tidy is not None:
        out["preview"] = tidy
    return out


@app.get("/v1/history/{conv_id}")
def history_get(conv_id: uuid.UUID, c: dict = Depends(verified_clinician)):
    conv = _dev_history.get(str(conv_id), c["id"]) if CFG.dev_mode else db.get_conversation(conv_id, c["id"])
    if not conv:
        raise HTTPException(404, "consult not found")
    return {k: v for k, v in conv.items() if k not in ("clinician_id", "hidden_at")}


@app.patch("/v1/history/{conv_id}")
def history_label(conv_id: uuid.UUID, body: LabelIn, c: dict = Depends(verified_clinician)):
    title = _check_label(body.title)
    ok = (_dev_history.rename(str(conv_id), c["id"], title) if CFG.dev_mode
          else db.rename_conversation(conv_id, c["id"], title))
    if not ok:
        raise HTTPException(404, "consult not found")
    return {"ok": True, "title": title}


@app.delete("/v1/history/{conv_id}")
def history_hide(conv_id: uuid.UUID, c: dict = Depends(verified_clinician)):
    ok = _dev_history.hide(str(conv_id), c["id"]) if CFG.dev_mode else db.hide_conversation(conv_id, c["id"])
    if not ok:
        raise HTTPException(404, "consult not found")
    return {"ok": True}


# --- guided consultation ------------------------------------------------------------
# The phone sends one step at a time; the server keeps the compact state (app/consultation.py).
# Every text is re-cleaned, every intake response is inspected, and the report goes through the
# same pipeline and inspector as any consult. The level always comes from the clinicians row.
def _consultations_on() -> None:
    if not CFG.consultation_enabled:
        raise HTTPException(404, "guided consultation is not enabled")
    _ai_on("consult")


def _ai_on(feature: str) -> None:
    """The admin's switch for this AI feature (web admin → AI status; app/ai_gate.py)."""
    try:
        AI_GATE.require_on(feature)
    except ai_gate.GateRefused as e:
        raise ai_gate_api.http(e) from None
    except Exception:      # noqa: BLE001 - the switch can't be read (before migration 038): leave it on
        pass


def _identifiers(c: dict, e: DeidRejected):
    if not CFG.dev_mode:
        db.log_deid_rejection(c["id"], e.counts)
    return HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})


def _claim(conv_id: str, c: dict) -> dict:
    row = _dev_consults.claim(conv_id, c["id"]) if CFG.dev_mode else db.claim_consultation(conv_id, c["id"])
    if row is None:
        raise HTTPException(404, "consultation not found")
    if row == "busy":
        raise HTTPException(409, {"error": "busy", "detail": "the previous step is still being processed"})
    return row


def _save(conv_id: str, state: dict) -> None:
    (_dev_consults.save if CFG.dev_mode else db.save_consultation)(conv_id, state["stage"], state)


def _release(conv_id: str) -> None:
    (_dev_consults.release if CFG.dev_mode else db.release_consultation)(conv_id)


def _report_reply(conv_id: str, c: dict, state: dict) -> dict | None:
    """The stored report of a finished consultation, shaped like a /v1/consult reply."""
    rep = state.get("report")
    if not rep:
        return None
    conv = _dev_history.get(conv_id, c["id"]) if CFG.dev_mode else db.get_conversation(conv_id, c["id"])
    turn = next((t for t in (conv or {}).get("turns", []) if str(t["id"]) == rep["turn_id"]), None)
    if not turn:
        return None
    return {"turn_id": rep["turn_id"], "conversation_id": conv_id, "status": turn["status"],
            "text": turn["output_shown"], "skill_version": rep.get("skill_version", SKILL.version)}


@app.post("/v1/consultations")
def consultation_start(body: ConsultationStartIn, c: dict = Depends(verified_clinician)):
    _consultations_on()
    if not body.deid_attested:
        raise HTTPException(422, "de-identification attestation required")
    if not CFG.dev_mode and db.turns_today(c["id"]) + db.consultations_today(c["id"]) >= CFG.daily_turn_limit:
        raise HTTPException(429, "daily limit reached")
    BILLING.guided_access(c)          # a plan with AI-Guided Case Taking, or a guided report bought on its own
    with ai_gate_api.gated(AI_GATE, "consult", c):
        try:
            state = CONSULT.start(body.text, snapshot=body.snapshot)
        except DeidRejected as e:
            raise _identifiers(c, e)
    conv_id = str(_dev_consults.new(c["id"], state["stage"], state) if CFG.dev_mode
                  else db.new_consultation(c["id"], state["stage"], state))
    return public_view(state, conv_id)


@app.get("/v1/consultations")
def consultation_list(c: dict = Depends(verified_clinician)):
    _consultations_on()
    rows = _dev_consults.list_open(c["id"]) if CFG.dev_mode else db.list_open_consultations(c["id"])
    return {"consultations": [{**r, "id": str(r["id"])} for r in rows]}


@app.get("/v1/consultations/{conv_id}")
def consultation_get(conv_id: uuid.UUID, c: dict = Depends(verified_clinician)):
    _consultations_on()
    row = _dev_consults.get(str(conv_id), c["id"]) if CFG.dev_mode else db.get_consultation(conv_id, c["id"])
    if not row:
        raise HTTPException(404, "consultation not found")
    return {**public_view(row["state"], str(conv_id)), "reply": _report_reply(str(conv_id), c, row["state"])}


@app.post("/v1/consultations/{conv_id}/reply")
def consultation_reply(conv_id: uuid.UUID, body: ConsultationReplyIn, c: dict = Depends(verified_clinician)):
    _consultations_on()
    if body.action == "answer" and not body.deid_attested:
        raise HTTPException(422, "de-identification attestation required")
    cid = str(conv_id)
    state = _claim(cid, c)["state"]
    if body.client_msg_id and state.get("last_msg_id") == body.client_msg_id:
        _release(cid)                       # a repeated tap or retry: already done, no second model call
        return public_view(state, cid)
    try:
        with ai_gate_api.gated(AI_GATE, "consult", c):
            try:
                CONSULT.reply(state, body.action, body.text)
            except DeidRejected as e:
                raise _identifiers(c, e)
            except ConsultationError as e:
                raise HTTPException(e.status, e.detail)
    except BaseException:
        _release(cid)
        raise
    state["last_msg_id"] = body.client_msg_id
    _save(cid, state)
    return public_view(state, cid)


@app.patch("/v1/consultations/{conv_id}/facts")
def consultation_facts(conv_id: uuid.UUID, body: FactsIn, c: dict = Depends(verified_clinician)):
    _consultations_on()
    cid = str(conv_id)
    state = _claim(cid, c)["state"]
    try:
        CONSULT.edit_facts(state, body.facts)
    except DeidRejected as e:
        _release(cid)
        raise _identifiers(c, e)
    except ConsultationError as e:
        _release(cid)
        raise HTTPException(e.status, e.detail)
    _save(cid, state)
    return public_view(state, cid)


@app.patch("/v1/consultations/{conv_id}/snapshot")
def consultation_snapshot(conv_id: uuid.UUID, body: SnapshotIn, c: dict = Depends(verified_clinician)):
    _consultations_on()
    if any(e.text.strip() for e in body.fields.values()) and not body.deid_attested:
        raise HTTPException(422, "de-identification attestation required")
    cid = str(conv_id)
    state = _claim(cid, c)["state"]
    try:
        CONSULT.update_snapshot(state, {k: e.model_dump() for k, e in body.fields.items()},
                                done=body.done, skip_remaining=body.skip_remaining)
    except DeidRejected as e:
        _release(cid)
        raise _identifiers(c, e)
    except ConsultationError as e:
        _release(cid)
        raise HTTPException(e.status, e.detail)
    except Exception:
        _release(cid)
        raise
    _save(cid, state)
    return public_view(state, cid)


@app.post("/v1/consultations/{conv_id}/report")
def consultation_report(conv_id: uuid.UUID, body: ReportIn, c: dict = Depends(verified_clinician)):
    _consultations_on()
    cid = str(conv_id)
    state = _claim(cid, c)["state"]
    if state["stage"] == "COMPLETED":       # already written: return it, never pay for it twice
        _release(cid)
        return {"consultation": public_view(state, cid), "reply": _report_reply(cid, c, state)}
    level = c["level"]
    try:
        funding = BILLING.authorize(c, "guided", f"consultation:{cid}", body.use_own_key)
    except HTTPException:
        _release(cid)
        raise
    pipeline = Pipeline(SKILL, BILLING.model_for(funding), ICD) if funding.kind == "byok" else None
    try:
        r = CONSULT.report(state, level, force=body.force, today=date.today().isoformat(), pipeline=pipeline)
    except DeidRejected as e:
        BILLING.cancel(c, funding)
        _release(cid)
        raise _identifiers(c, e)
    except ConsultationError as e:
        BILLING.cancel(c, funding)
        _release(cid)
        raise HTTPException(e.status, e.detail)
    except Exception as e:
        err = BILLING.failed(c, funding, e)
        _release(cid)
        if err:
            raise err
        raise
    BILLING.settle(c, funding, r.status == "delivered")
    case = SimpleNamespace(mode="R", text=CONSULT.case_text(state), client_redaction_counts={})
    if CFG.dev_mode:
        turn_id = str(uuid.uuid4())
        _dev_history.record(c["id"], cid, "R", level, case.text, r.display_text, r.status, turn_id=turn_id,
                            skill_version=r.skill_version)
    else:
        turn_id = str(db.log_turn(cid, c["id"], level, case, r))
        if r.status == "blocked":
            db.auto_incident(turn_id, r.reports[-1])
    state["report"] = {"turn_id": turn_id, "status": r.status, "skill_version": r.skill_version}
    _save(cid, state)
    reply = {"turn_id": turn_id, "conversation_id": cid, "status": r.status, "text": r.display_text,
             "skill_version": r.skill_version, "report": r.reports[-1]}
    return {"consultation": public_view(state, cid), "reply": reply}


# --- pricing, payments and "use my own key" (app/billing_api.py) ------------
billing_api.install(app, BILLING, current_user, billing_clinician, admin)
demo_api.install(app, current_user, admin, BILLING)


# --- AI model and provider keys (web admin → AI Model; app/ai_admin_api.py) ----
ai_admin_api.install(app, AI_ROUTER, admin)


# --- Social post scheduler (web admin → Social; app/social/). Off unless SOCIAL_ENABLED=1 ---------
from . import social as social_scheduler
from .social import api as social_api
SOCIAL = social_scheduler.build(CFG, db._conn, AI_ROUTER.vault)
social_api.install(app, SOCIAL, admin, CFG.cron_token)


# --- calendar and public booking (app/booking_api.py) -------------------------
def _booking_store():
    from . import booking_db
    return booking_db


BOOKING = booking_api.BookingService(CFG, None if CFG.dev_mode else _booking_store(), lambda: not CFG.dev_mode)
booking_api.install(app, BOOKING, booking_clinician, BILLING.features)


# --- Growth Studio (app/growth/; growth-studio-kit/PLAN.md) ------------------
GROWTH = GrowthMemoryStore() if CFG.dev_mode else GrowthDbStore(db._conn)
# The AI safety gate (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md): switches, limits, pauses and alerts.
AI_GATE = ai_gate.Gate(ai_gate.MemoryStore() if CFG.dev_mode else ai_gate.DbStore(db._conn),
                       spend_today=(lambda: 0.0) if CFG.dev_mode else ai_gate_api.spend_today_from(db._conn),
                       videos=None if CFG.dev_mode else ai_gate.DbVideos(db._conn))
GROWTH_CREDITS = ai_gate_api.Gated(growth_credits.Billed(BILLING), AI_GATE)   # credits (app/billing.py), then the gate
growth_brand_kit_required = growth_api.install(app, GROWTH, growth_clinician, admin, normalize_mobile,
                                               credits=GROWTH_CREDITS)


def _log_growth_call(entry: dict) -> None:
    try:
        GROWTH.log_ai_call(entry)
    except Exception:      # noqa: BLE001 - a logging failure must not lose the counsellor's draft
        pass


# The AI core every later Growth step uses (scripts, guides, …): the admin's active model, or on BYOK Scale
# the counsellor's own Gemini key (never ours instead; owner, 26 Dec 2026).
GROWTH_AI = GrowthAI(AI_ROUTER, log=_log_growth_call, own_model=BILLING.growth_own_model,
                     own_error=BILLING.growth_own_error)
growth_scripts_api.install(app, GROWTH, GROWTH_AI, growth_brand_kit_required, credits=GROWTH_CREDITS)
growth_handouts_api.install(app, GROWTH, GROWTH_AI, growth_brand_kit_required, credits=GROWTH_CREDITS)


def _no_identifiers(text: str) -> None:
    from .growth import core as growth_core
    growth_core.clean_input(text)      # raises IdentifiersInInput: a support note never holds client details


SUPPORT = support_api.Support(support_api.MemoryTickets() if CFG.dev_mode else support_api.DbTickets(db._conn),
                              None if CFG.dev_mode else notify.Mailer.from_config(CFG))
support_api.install(app, SUPPORT, current_user=current_user, clean_note=_no_identifiers,
                    is_admin=lambda u: (CFG.dev_mode and u["id"] == "dev-clinician") or
                    bool((db.get_clinician(u["id"]) or {}).get("is_admin")))
ai_gate_api.install(app, AI_GATE, admin=admin, support=SUPPORT, router=AI_ROUTER, cron_token=CFG.cron_token)
BOOKING.on_blocked = lambda group: ai_gate_api.record_public_block(AI_GATE, group)

# AI Reel Studio (video/): off unless REELS_ENABLED=1 and a private bucket REEL_BUCKET exists. Payment (Phase 6)
# comes before it is switched on in production. Needs google-cloud-storage (video/requirements.txt).
if os.environ.get("REELS_ENABLED") == "1" and os.environ.get("REEL_BUCKET"):
    from video.reel import api as reels_api
    from video.reel.jobs import DbJobs
    from video.reel.storage import GcsStorage
    from video.reel.wake import make_waker
    reels_api.install(app, DbJobs(db._conn), GcsStorage(os.environ["REEL_BUCKET"]), growth_clinician,
                      billing=BILLING, wake=make_waker(), admins_only=os.environ.get("REELS_ADMINS_ONLY") == "1",
                      gate=ai_gate_api.video_check(AI_GATE),
                      max_workers=int(os.environ.get("REEL_MAX_WORKERS") or 3))


def _growth_on() -> bool:
    """The admin's Growth Studio switch; off if it can't be read (before migration 021)."""
    try:
        return GROWTH.enabled()
    except Exception:      # noqa: BLE001 - fail closed
        return False


# --- Education (free teaching pages for every signed-in user; app/education.py) ---
def _education_viewer(user_id: str) -> dict | None:
    """Name and email for the page watermark (never logged)."""
    if CFG.dev_mode:
        return {"name": "Dev clinician", "email": "dev@yourcounselor.test"}
    with db._conn() as c:
        return c.execute("select c.full_name as name, u.email from clinicians c left join auth.users u on u.id = c.id "
                         "where c.id = %s", (str(user_id),)).fetchone()


# Links are signed with a key derived from a server secret, so every Cloud Run instance accepts them.
_EDU_SECRET = (CFG.byok_encryption_key or CFG.database_url or CFG.anthropic_api_key or "dev-only").encode()
def _print_access(user_id: str) -> education.PrintAccess:
    """Who may read and print education pages. While pricing is off: everyone (nothing is charged).
    Otherwise every plan has the library; a plan with PDF downloads prints every page, and a single
    print unlocks its page until it ends."""
    _, cfg = BILLING.config()
    if not cfg["enabled"]:
        return education.PrintAccess(everything=True)
    features = BILLING.features(user_id)
    if "library" not in features:
        return education.PrintAccess(library=False)
    if "pdf" in features:
        return education.PrintAccess(everything=True)
    cfg = BILLING.priced(user_id)
    p = cfg["plans"]["print"]
    offer = ({"price": p["price"], "currency": cfg["currency"], "hours": p["hours"], "name": p["name"]}
             if p["enabled"] and BILLING.razorpay is not None else None)
    return education.PrintAccess(pages=BILLING.store.print_passes(user_id), offer=offer)


EDUCATION = education.EducationService(education.Signer(_EDU_SECRET), _education_viewer, access=_print_access)
BILLING.print_items = {p.slug: p.title for p in EDUCATION.catalog}   # what a single print may name
education.install(app, EDUCATION, current_user, BOOKING.base_url)


# --- admin panel (app Admin area and /admin web page) -------------------------
# Admin-only. Lists hold clinicians' registration details and de-identified case
# text only; every change is written to admin_audit.
class AutoApproveIn(BaseModel):
    auto_approve: bool


_dev_auto_approve = {"on": False}     # DEV_MODE: no database


@app.get("/v1/admin/registration-settings")
def registration_settings(a: dict = Depends(admin)):
    """The "Skip verification" switch: on, registrations are approved at once at the level of the chosen role."""
    return {"auto_approve": _dev_auto_approve["on"] if CFG.dev_mode else db.auto_approve()}


@app.put("/v1/admin/registration-settings")
def set_registration_settings(body: AutoApproveIn, a: dict = Depends(admin)):
    if CFG.dev_mode:
        _dev_auto_approve["on"] = body.auto_approve
        return {"auto_approve": body.auto_approve, "approved_waiting": 0}
    return {"auto_approve": body.auto_approve, "approved_waiting": db.set_auto_approve(body.auto_approve, a["id"])}


@app.get("/v1/admin/clinicians")
def admin_clinicians(status: str = Query("pending", pattern="^(pending|verified|rejected)$"),
                     a: dict = Depends(admin)):
    rows = _dev_admin.clinicians(status) if CFG.dev_mode else db.list_clinicians(status)
    return {"clinicians": rows}


@app.patch("/v1/admin/clinicians/{clinician_id}")
def verify(clinician_id: uuid.UUID, body: VerifyIn, a: dict = Depends(admin)):
    if body.verification_status == "verified" and not body.level:
        raise HTTPException(422, "level required to verify")
    if str(clinician_id) == str(a["id"]):
        raise HTTPException(409, "admins cannot change their own verification")
    if CFG.dev_mode:
        found = _dev_admin.verify(clinician_id, body)
    else:
        found = db.set_verification(clinician_id, body.level, body.verification_status, body.evidence_note, a["id"])
    if not found:
        raise HTTPException(404, "clinician not found")
    return {"ok": True}


@app.get("/v1/admin/clinicians/{clinician_id}/consults")
def admin_clinician_consults(clinician_id: uuid.UUID, q: str | None = Query(None, max_length=100),
                             a: dict = Depends(admin)):
    q = (q or "").strip() or None
    if CFG.dev_mode:
        rows = _dev_history.list(str(clinician_id), q, None, include_hidden=True)
    else:
        rows = db.list_history(clinician_id, q, None, limit=200, include_hidden=True)
        db.audit(a["id"], "view_consult_list", clinician_id, {"q": bool(q)})
    return {"consults": [_history_row(r) | {"hidden_at": r.get("hidden_at")} for r in rows]}


@app.get("/v1/admin/consults/{conv_id}")
def admin_consult(conv_id: uuid.UUID, a: dict = Depends(admin)):
    conv = _dev_history.get(str(conv_id)) if CFG.dev_mode else db.get_conversation(conv_id)
    if not conv:
        raise HTTPException(404, "consult not found")
    if not CFG.dev_mode:
        db.audit(a["id"], "view_consult", conv_id, {"clinician_id": str(conv["clinician_id"])})
    return conv


class PdfDownloadIn(BaseModel):
    turn_id: uuid.UUID


@app.get("/v1/admin/report-notice")
def admin_report_notice(a: dict = Depends(admin)):
    """What the web admin prints around a report it saves as PDF (same wording as the app's PDF)."""
    return report_notice()


@app.post("/v1/admin/consults/{conv_id}/pdf")
def admin_consult_pdf(conv_id: uuid.UUID, body: PdfDownloadIn, a: dict = Depends(admin)):
    """Records an admin's PDF download of one delivered reply before the device builds it.
    The PDF itself is made on the admin's device; no report text is sent back here."""
    conv = _dev_history.get(str(conv_id)) if CFG.dev_mode else db.get_conversation(conv_id)
    turn = next((t for t in (conv or {}).get("turns", []) if str(t["id"]) == str(body.turn_id)), None)
    if not turn:
        raise HTTPException(404, "report not found")
    if turn["status"] != "delivered":
        raise HTTPException(409, "a held-back reply cannot be downloaded")
    if not CFG.dev_mode:
        db.audit(a["id"], "download_pdf", conv_id, {"turn_id": str(body.turn_id)})
    return {"ok": True}


@app.get("/v1/admin/incidents")
def admin_incidents(status: str | None = Query(None, pattern="^(open|triaged|fixed|wont_fix)$"),
                    a: dict = Depends(admin)):
    rows = _dev_admin.incidents(status) if CFG.dev_mode else db.list_incidents(status)
    return {"incidents": rows}


@app.get("/v1/admin/incidents/{incident_id}")
def admin_incident(incident_id: uuid.UUID, a: dict = Depends(admin)):
    row = _dev_admin.incident(incident_id) if CFG.dev_mode else db.get_incident(incident_id)
    if not row:
        raise HTTPException(404, "incident not found")
    return row


# The replies the safety check held back, as the AI wrote them — for working out why a reply was blocked.
# Only the /admin web page calls this, on the admin's click; the phone app never does (nothing reaches the
# phone without passing inspect()). Each view is written to the audit log.
@app.get("/v1/admin/incidents/{incident_id}/held-back")
def admin_incident_held_back(incident_id: uuid.UUID, a: dict = Depends(admin)):
    attempts = _dev_admin.held_back(incident_id) if CFG.dev_mode else db.held_back(incident_id)
    if attempts is None:
        raise HTTPException(404, "incident not found")
    if not CFG.dev_mode:
        db.audit(a["id"], "view_held_back", incident_id, {"attempts": len(attempts)})
    return {"attempts": attempts}


@app.patch("/v1/admin/incidents/{incident_id}")
def admin_update_incident(incident_id: uuid.UUID, body: IncidentUpdateIn, a: dict = Depends(admin)):
    if CFG.dev_mode:
        found = _dev_admin.update_incident(incident_id, body)
    else:
        found = db.update_incident(incident_id, body.status, body.reviewer_note, a["id"])
    if not found:
        raise HTTPException(404, "incident not found")
    return {"ok": True}


# The web admin page: static files from app/admin_web, served from this origin so
# no CORS is needed. No third-party scripts; strict CSP; never cached.
_ADMIN_DIR = pathlib.Path(__file__).parent / "admin_web"
_ADMIN_FILES = {"": ("index.html", "text/html"), "admin.js": ("admin.js", "text/javascript"),
                "billing.js": ("billing.js", "text/javascript"), "ai.js": ("ai.js", "text/javascript"),
                "growth.js": ("growth.js", "text/javascript"), "social.js": ("social.js", "text/javascript"),
                "demos.js": ("demos.js", "text/javascript"), "ai_status.js": ("ai_status.js", "text/javascript"),
                "admin.css": ("admin.css", "text/css"), "logo.png": ("logo.png", "image/png"),
                # The app's brand fonts (SIL OFL, see fonts/OFL.txt), served from here: no third-party requests.
                "nunito-extrabold.ttf": ("fonts/Nunito-ExtraBold.ttf", "font/ttf"),
                "nunitosans-regular.ttf": ("fonts/NunitoSans-Regular.ttf", "font/ttf"),
                "nunitosans-bold.ttf": ("fonts/NunitoSans-Bold.ttf", "font/ttf")}


def _supabase_url() -> str:
    # https://<project>.supabase.co/auth/v1/.well-known/jwks.json -> https://<project>.supabase.co
    return CFG.supabase_jwks_url.split("/auth/v1/", 1)[0] if "/auth/v1/" in CFG.supabase_jwks_url else ""


def _admin_headers() -> dict:
    # The Social tab (when on) uploads to and previews from the private bucket with short-lived signed links.
    storage = "https://storage.googleapis.com" if SOCIAL is not None else ""
    connect = " ".join(x for x in ("'self'", _supabase_url(), storage) if x)
    img = f"'self' data: {storage}" if storage else "'self' data:"
    media = f"; media-src 'self' {storage}" if storage else ""
    return {
        "Content-Security-Policy": (f"default-src 'none'; script-src 'self'; style-src 'self'; img-src {img}{media}; "
                                    f"font-src 'self'; "
                                    f"connect-src {connect}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    }


@app.get("/admin/config.json")
def admin_config():
    return JSONResponse({"supabase_url": _supabase_url(), "supabase_publishable_key": CFG.supabase_publishable_key,
                         "dev_mode": CFG.dev_mode}, headers=_admin_headers())


@app.get("/admin")
@app.get("/admin/")
@app.get("/admin/{name}")
def admin_page(name: str = ""):
    if name not in _ADMIN_FILES:
        raise HTTPException(404, "not found")
    file, media = _ADMIN_FILES[name]
    headers = _admin_headers()
    if media.startswith(("font/", "image/")):
        headers["Cache-Control"] = "public, max-age=86400"   # logo and fonts only; pages and data stay no-store
    return Response((_ADMIN_DIR / file).read_bytes(), media_type=media, headers=headers)


# The Support portal (app/support_web; app/support_api.py): the support team's own page, apart from the admin.
_SUPPORT_DIR = pathlib.Path(__file__).parent / "support_web"
_SUPPORT_FILES = {"": ("index.html", "text/html"), "support.js": ("support.js", "text/javascript"),
                  "support.css": ("support.css", "text/css")}


@app.get("/support")
@app.get("/support/")
@app.get("/support/{name}")
def support_page(name: str = ""):
    if name not in _SUPPORT_FILES:
        raise HTTPException(404, "not found")
    file, media = _SUPPORT_FILES[name]
    return Response((_SUPPORT_DIR / file).read_bytes(), media_type=media, headers=_admin_headers())


# --- dev-only helper --------------------------------------------------------
@app.post("/dev/clean")
def dev_clean(body: CleanIn):
    """Preview what the cleaner would redact. DEV_MODE only."""
    if not CFG.dev_mode:
        raise HTTPException(404, "not found")
    r = deid.clean(body.text)
    return {"redactions": [{"type": x.type, "start": x.start, "end": x.end} for x in r.redactions],
            "warnings": r.warnings, "cleaned": r.text, "is_clean": r.is_clean}


# The counsellors' web panel: the app built for the browser (app/web_panel.py).
web_panel.install(app, _supabase_url)

# Booking pages at the top level (https://<server>/<link name>). Must stay the LAST route: everything above matches first.
booking_api.install_short_links(app)
