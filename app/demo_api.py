"""Webinar demo codes: the routes (owner, 27 December 2026). Rules in app/demo.py, database in app/demo_db.py.

POST /v1/demo/redeem                 a counsellor who has just signed up types the webinar code
GET  /v1/admin/demos                 the admin's codes with sign-ups (in all, today), paid and running now
POST /v1/admin/demos                 a new code
PUT  /v1/admin/demos/{id}            change a code (limits, window, credits, hours, on/off)
GET  /v1/admin/demos/{id}/signups    who signed up, for the owner's follow-up"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import db, demo, demo_db, disposable_email

LOG = logging.getLogger(__name__)
TRIES_PER_HOUR = 10          # codes typed per account an hour: enough for typos, too few to guess codes
_STATUS = {"not_found": 404, "full": 410, "already_used": 409, "code_taken": 409, "invalid": 422,
           "device_needed": 409, "disposable_email": 422}


class RedeemIn(BaseModel):
    code: str = Field(max_length=40)
    device: str | None = Field(default=None, max_length=128)   # the phone's ID (app); hashed, never stored as sent


class DemoCodeIn(BaseModel):
    code: str = Field(max_length=40)
    label: str = Field("", max_length=80)
    max_signups: int
    daily_limit: Optional[int] = None
    starts_at: datetime
    ends_at: datetime
    credits: int = 4
    hours: int = 24
    enabled: bool = True


def _refuse(e: demo.DemoError) -> HTTPException:
    return HTTPException(_STATUS.get(e.kind, 422), {"error": e.kind, "message": e.message})


def _unavailable(e: Exception) -> HTTPException:
    LOG.warning("demo codes unavailable: %s", type(e).__name__)
    return HTTPException(503, {"error": "demo_unavailable", "message": "Demo codes are not available right now."})


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def _code_view(r: dict) -> dict:
    return {k: _iso(r.get(k)) for k in ("id", "code", "label", "max_signups", "daily_limit", "starts_at", "ends_at",
                                        "credits", "hours", "enabled", "created_at", "signups", "signups_today",
                                        "paid", "running")} | {"id": str(r["id"])}


def install(app: FastAPI, current_user, admin, billing) -> None:
    tries: dict[str, deque] = {}
    lock = threading.Lock()

    def allow(uid: str) -> bool:
        now = time.monotonic()
        with lock:
            q = tries.setdefault(uid, deque())
            while q and now - q[0] > 3600:
                q.popleft()
            if len(q) >= TRIES_PER_HOUR:
                return False
            q.append(now)
            return True

    def tidy() -> None:
        try:
            demo_db.cleanup()
        except Exception as e:                   # noqa: BLE001 - cleaning up must never stop the request
            LOG.warning("demo cleanup failed: %s", type(e).__name__)

    @app.post("/v1/demo/redeem")
    def demo_redeem(body: RedeemIn, user: dict = Depends(current_user)):
        c = db.get_clinician(user["id"]) if not str(user["id"]).startswith("dev-") else None
        if not c or not c["consent_version"] or c["verification_status"] not in ("pending", "verified"):
            raise HTTPException(409, {"error": "profile_needed", "message": "Finish signing up first."})
        if c["verification_status"] == "verified" or (billing.enabled() and billing.has_plan(c["id"])):
            raise HTTPException(409, {"error": "not_new", "message": demo.NOT_NEW})
        if not c.get("mobile"):
            raise HTTPException(409, {"error": "mobile_needed", "message": demo.NO_MOBILE})
        if not allow(str(c["id"])):
            raise HTTPException(429, {"error": "too_many", "message": "Too many tries. Please try again in an hour."})
        code = demo.normal_code(body.code)
        if not code:
            raise _refuse(demo.DemoError("not_found", demo.NOT_FOUND))
        # Owner, 28 Dec 2026: one demo per phone (the web panel has no phone ID), and no throwaway email addresses.
        device = demo.device_key(body.device)
        if not device:
            raise _refuse(demo.DemoError("device_needed", demo.DEVICE_NEEDED))
        if disposable_email.is_disposable(user.get("proven_email") or c.get("proven_email") or user.get("email")):
            raise _refuse(demo.DemoError("disposable_email", demo.DISPOSABLE_EMAIL))
        tidy()
        try:
            r = demo_db.redeem(c["id"], code, c["mobile"], c.get("full_name") or "", device)
        except demo.DemoError as e:
            raise _refuse(e)
        except Exception as e:                   # noqa: BLE001 - no database or migration 035 not run
            raise _unavailable(e)
        return {"demo": {"active": True, "ends_at": _iso(r["ends_at"]), "ended": False, "paid": False,
                         "booking_slug": r["slug"]}, "credits": r["credits"]}

    @app.get("/v1/admin/demos")
    def admin_demos(a: dict = Depends(admin)):
        tidy()
        try:
            return {"codes": [_code_view(r) for r in demo_db.list_codes()]}
        except Exception as e:                   # noqa: BLE001
            raise _unavailable(e)

    @app.post("/v1/admin/demos")
    def admin_demo_create(body: DemoCodeIn, a: dict = Depends(admin)):
        try:
            d = demo.validate_code(body.model_dump())
            return {"code": _code_view(demo_db.create_code(a["id"], d))}
        except demo.DemoError as e:
            raise _refuse(e)
        except Exception as e:                   # noqa: BLE001
            raise _unavailable(e)

    @app.put("/v1/admin/demos/{code_id}")
    def admin_demo_update(code_id: uuid.UUID, body: DemoCodeIn, a: dict = Depends(admin)):
        try:
            d = demo.validate_code(body.model_dump())
            row = demo_db.update_code(a["id"], code_id, d)
        except demo.DemoError as e:
            raise _refuse(e)
        except Exception as e:                   # noqa: BLE001
            raise _unavailable(e)
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such demo code."})
        return {"code": _code_view(row)}

    @app.get("/v1/admin/demos/{code_id}/signups")
    def admin_demo_signups(code_id: uuid.UUID, a: dict = Depends(admin)):
        try:
            rows = demo_db.signups(code_id)
        except Exception as e:                   # noqa: BLE001
            raise _unavailable(e)
        return {"signups": [{"name": r["full_name"] or "", "email": r["email"] or "", "mobile": r["mobile"],
                             "signed_up": _iso(r["created_at"]), "ends_at": _iso(r["ends_at"]),
                             "paid": r["paid_at"] is not None, "verified": r["verification_status"] == "verified"}
                            for r in rows]}
