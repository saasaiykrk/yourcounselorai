"""
Web admin → Outreach: message new LinkedIn connections by hand and remember what was sent. Admins only; off unless
OUTREACH_ENABLED=1 (then GET /v1/admin/outreach says so and the admin page shows the tab).

  GET    /v1/admin/outreach                     → on/off
  GET    /v1/admin/outreach/list                → people, today's count, settings
  POST   /v1/admin/outreach/import              → rows of the connections file (dry_run first: counts only)
  PUT    /v1/admin/outreach/settings
  POST   /v1/admin/outreach/people/{id}/sent    → "I sent this message" · POST …/undo
  POST   /v1/admin/outreach/people/{id}/status  → replied | booked | not_interested | skipped | open
  DELETE /v1/admin/outreach/people/{id} · DELETE /v1/admin/outreach/people (everyone)
  POST   /v1/admin/outreach/sync                → exchange leads and bookings with the sales CRM

Nothing is ever sent to LinkedIn. Email addresses are dropped in the browser and refused here.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import core
from .service import OutreachError, OutreachService


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")        # an email column would be refused
    first_name: str = Field(default="", max_length=400)
    last_name: str = Field(default="", max_length=400)
    url: str = Field(default="", max_length=1000)
    title: str = Field(default="", max_length=1000)
    company: str = Field(default="", max_length=1000)
    connected_on: str = Field(default="", max_length=10)


class ImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[Row] = Field(min_length=1, max_length=40000)    # LinkedIn allows 30,000 connections
    has_titles: bool
    dry_run: bool = True


class SentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: int = Field(ge=1, le=core.STEPS)
    over_limit: bool = False


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(pattern="^(replied|booked|not_interested|skipped|open)$")
    phone: str = Field(default="", pattern=r"^([6-9]\d{9})?$")


def install(app: FastAPI, svc: OutreachService | None, admin) -> None:

    @app.get("/v1/admin/outreach")
    def outreach_status(_: dict = Depends(admin)):
        return {"enabled": svc is not None}

    if svc is None:
        return

    def run(fn, *a):
        try:
            return fn(*a)
        except OutreachError as e:
            raise HTTPException(e.status, {"error": e.code, "message": e.message})

    @app.get("/v1/admin/outreach/list")
    def outreach_list(_: dict = Depends(admin)):
        return svc.home()

    @app.post("/v1/admin/outreach/import")
    def outreach_import(body: ImportIn, a: dict = Depends(admin)):
        return svc.import_rows([r.model_dump() for r in body.rows], body.has_titles, body.dry_run, a["id"])

    @app.put("/v1/admin/outreach/settings")
    def outreach_settings(body: dict, a: dict = Depends(admin)):
        try:
            s = core.Settings(**body)
        except (ValidationError, TypeError) as e:
            first = e.errors()[0] if isinstance(e, ValidationError) else {"loc": (), "msg": "Check the settings."}
            what = " ".join(str(x) for x in first["loc"][:1]).replace("_", " ").capitalize()
            message = first["msg"].removeprefix("Value error, ")
            raise HTTPException(422, {"error": "settings", "message": f"{what}: {message}" if what else message})
        svc.store.save_settings(s.model_dump(), a["id"])
        return {"ok": True}

    @app.post("/v1/admin/outreach/people/{pid}/sent")
    def outreach_sent(pid: UUID, body: SentIn, a: dict = Depends(admin)):
        run(svc.sent, str(pid), body.step, body.over_limit, a["id"])
        return {"ok": True}

    @app.post("/v1/admin/outreach/people/{pid}/undo")
    def outreach_undo(pid: UUID, _: dict = Depends(admin)):
        run(svc.undo, str(pid))
        return {"ok": True}

    @app.post("/v1/admin/outreach/people/{pid}/status")
    def outreach_set_status(pid: UUID, body: StatusIn, _: dict = Depends(admin)):
        run(svc.set_status, str(pid), body.status, body.phone)
        return {"ok": True}

    @app.delete("/v1/admin/outreach/people/{pid}")
    def outreach_delete(pid: UUID, _: dict = Depends(admin)):
        if not svc.store.delete(str(pid)):
            raise HTTPException(404, "not found")
        return {"ok": True}

    @app.delete("/v1/admin/outreach/people")
    def outreach_delete_all(a: dict = Depends(admin)):
        return {"deleted": svc.store.delete_all(a["id"])}

    @app.post("/v1/admin/outreach/sync")
    def outreach_sync(_: dict = Depends(admin)):
        return svc.sync()
