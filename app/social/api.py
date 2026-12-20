"""
Web admin → Social: schedule posts to the owner's LinkedIn, Facebook Page and Instagram. Admins only; off unless
SOCIAL_ENABLED=1 (then GET /v1/admin/social says so and the admin page shows the tab).

  GET    /v1/admin/social                       → on/off, which apps are set up, redirect URLs, accounts, counts
  GET    /v1/admin/social/connect/{flow}        → sign-in link (flow: linkedin | meta)
  GET    /social/callback/{flow}                → where LinkedIn / Facebook send the admin back (signed state)
  DELETE /v1/admin/social/accounts/{id}
  POST   /v1/admin/social/media                 → a signed upload link for one image or video
  POST   /v1/admin/social/media/{id}/done       → check the upload arrived; returns a preview link
  GET    /v1/admin/social/posts?start=&days=&status=
  POST   /v1/admin/social/posts                 → schedule (or save as draft, or post on the next run)
  PUT    /v1/admin/social/posts/{id} · DELETE …/{id} · POST …/{id}/cancel · POST …/{id}/retry
  POST   /v1/admin/social/bulk                  → many posts at once, spread over days and times (dry_run first)
Cloud Scheduler:
  POST   /v1/internal/social/publish            → publish what is due (X-Cron-Token)

Accounts and posts belong to the admin panel: every admin sees and uses the same ones. Tokens are never returned.
"""
from __future__ import annotations

import hmac
import os
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from .service import FLOWS, SocialError, SocialService

UTC = timezone.utc
EDITABLE_STATUS = ("draft", "scheduled", "failed", "partial", "cancelled")


class PostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=5000)
    account_ids: list[str] = Field(max_length=20)
    media_ids: list[str] = Field(default_factory=list, max_length=20)
    date: str = Field(default="", max_length=10)      # local date, YYYY-MM-DD
    time: str = Field(default="", max_length=5)       # local time, HH:MM
    mode: str = Field(default="schedule", pattern="^(schedule|draft|now)$")


class UploadIn(BaseModel):
    content_type: str = Field(max_length=40)
    filename: str = Field(default="", max_length=200)


class BulkItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str = Field(max_length=5000)
    date: str = Field(default="", max_length=10)
    time: str = Field(default="", max_length=5)


class BulkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    posts: list[BulkItem] = Field(min_length=1, max_length=1000)
    account_ids: list[str] = Field(min_length=1, max_length=20)
    start_date: str = Field(default="", max_length=10)
    times: list[str] = Field(default_factory=lambda: ["10:00"], max_length=6)
    skip_days: list[int] = Field(default_factory=list, max_length=6)
    source: str = Field(default="", max_length=80)
    dry_run: bool = True


def install(app: FastAPI, svc: SocialService | None, admin, cron_token: str = "") -> None:

    @app.get("/v1/admin/social")
    def social_home(request: Request, _: dict = Depends(admin)):
        if svc is None:
            return {"enabled": False}
        return {"enabled": True, "timezone": svc.tz_name, "ready": svc.networks.ready(),
                "can_store_tokens": svc.vault is not None, "scheduler_ready": bool(cron_token),
                "redirect_uris": {f: callback(request, f) for f in FLOWS},
                "accounts": [svc.account_view(a) for a in svc.store.accounts()],
                "summary": svc.store.summary(svc.now())}

    if svc is None:
        return

    def fail(e: SocialError):
        return HTTPException(e.status, {"error": "social", "message": e.message})

    def base(request: Request) -> str:
        if os.environ.get("SOCIAL_BASE_URL"):
            return os.environ["SOCIAL_BASE_URL"].rstrip("/")
        b = str(request.base_url).rstrip("/")
        if b.startswith("http://") and (request.url.hostname or "") not in ("localhost", "127.0.0.1", "testserver"):
            b = "https://" + b[len("http://"):]          # Cloud Run terminates TLS in front of us
        return b

    def callback(request: Request, flow: str) -> str:
        return f"{base(request)}/social/callback/{flow}"

    def need_flow(flow: str):
        if flow not in FLOWS:
            raise HTTPException(404, "not found")

    @app.get("/v1/admin/social/connect/{flow}")
    def social_connect(flow: str, request: Request, a: dict = Depends(admin)):
        need_flow(flow)
        client = svc.networks.client(flow)
        if not client.ready:
            name = "LinkedIn" if flow == "linkedin" else "Meta (Facebook + Instagram)"
            raise HTTPException(409, {"error": "not_configured", "message": f"Add the {name} app keys on the server first "
                                      "(docs/SOCIAL-SCHEDULER.md)."})
        if svc.vault is None:
            raise HTTPException(503, {"error": "not_configured",
                                      "message": "Tokens can't be stored until BYOK_ENCRYPTION_KEY is set on the server."})
        return {"url": client.auth_url(svc.state_for(flow, a["id"]), callback(request, flow))}

    @app.get("/social/callback/{flow}")
    def social_callback(flow: str, request: Request, code: str = "", state: str = "", error: str = "",
                        error_description: str = ""):
        need_flow(flow)

        def back(kind: str, msg: str):
            return RedirectResponse(f"/admin/?social={kind}&msg={quote(msg[:200])}", status_code=303)
        if error:
            return back("error", "Sign-in was cancelled." if error in ("access_denied", "user_cancelled_login")
                        else (error_description or error))
        try:
            admin_id = svc.read_state(state, flow)
            found = svc.connect(flow, code, callback(request, flow), admin_id)
        except SocialError as e:
            return back("error", e.message)
        return back("ok", "Connected: " + ", ".join(f"{x['name']} ({x['provider']})" for x in found))

    @app.delete("/v1/admin/social/accounts/{aid}")
    def social_disconnect(aid: str, _: dict = Depends(admin)):
        if not svc.store.delete_account(aid):
            raise HTTPException(404, "not found")
        return {"ok": True}

    # media
    @app.post("/v1/admin/social/media")
    def social_upload(body: UploadIn, a: dict = Depends(admin)):
        try:
            return svc.new_upload(body.content_type, body.filename, a["id"])
        except SocialError as e:
            raise fail(e)

    @app.post("/v1/admin/social/media/{mid}/done")
    def social_upload_done(mid: str, _: dict = Depends(admin)):
        try:
            return svc.check_upload(mid)
        except SocialError as e:
            raise fail(e)

    # posts
    @app.get("/v1/admin/social/posts")
    def social_posts(start: date | None = None, days: int = Query(31, ge=1, le=120),
                     status: str | None = Query(None, pattern="^(draft|scheduled|publishing|done|partial|failed|cancelled)$"),
                     _: dict = Depends(admin)):
        local0 = start or svc.now().astimezone(svc.tz).date()
        lo = svc.local_time(local0.isoformat(), "00:00")
        rows = svc.store.posts(lo, lo + timedelta(days=days), status)
        media = {m["id"]: m for m in svc.store.media(sorted({m for p in rows for m in p["media_ids"]}))}
        return {"start": local0.isoformat(), "days": days, "posts": [svc.post_view(p, media) for p in rows]}

    def when(body: PostIn) -> tuple[datetime, str]:
        if body.mode == "now":
            return svc.now(), "scheduled"
        if not body.date or not body.time:
            raise SocialError("Pick a date and time.")
        at = svc.local_time(body.date, body.time)
        if body.mode == "schedule" and at <= svc.now():
            raise SocialError("That time has passed. Pick a later time, or use Post now.")
        return at, "scheduled" if body.mode == "schedule" else "draft"

    def checked(body: PostIn):
        problems = svc.validate(body.text, body.account_ids, body.media_ids)
        if problems:
            raise HTTPException(422, {"error": "invalid_post", "message": problems[0], "problems": problems})

    @app.post("/v1/admin/social/posts")
    def social_create(body: PostIn, a: dict = Depends(admin)):
        try:
            checked(body)
            at, status = when(body)
        except SocialError as e:
            raise fail(e)
        pid = svc.store.create_posts([{"text": body.text, "account_ids": list(dict.fromkeys(body.account_ids)),
                                       "media_ids": body.media_ids, "run_at": at, "status": status}], a["id"])[0]
        return svc.post_view(svc.store.post(pid))

    def editable(pid: str) -> dict:
        p = svc.store.post(pid)
        if p is None:
            raise HTTPException(404, "not found")
        if p["status"] not in EDITABLE_STATUS:
            raise HTTPException(409, {"error": "locked", "message": "This post is being published or is already out."})
        return p

    @app.put("/v1/admin/social/posts/{pid}")
    def social_update(pid: str, body: PostIn, _: dict = Depends(admin)):
        editable(pid)
        try:
            checked(body)
            at, status = when(body)
        except SocialError as e:
            raise fail(e)
        svc.store.update_post(pid, text=body.text, account_ids=list(dict.fromkeys(body.account_ids)),
                              media_ids=body.media_ids, run_at=at, status=status, results={})
        return svc.post_view(svc.store.post(pid))

    @app.post("/v1/admin/social/posts/{pid}/cancel")
    def social_cancel(pid: str, _: dict = Depends(admin)):
        p = editable(pid)
        if p["status"] not in ("draft", "scheduled"):
            raise HTTPException(409, {"error": "locked", "message": "Only scheduled posts can be cancelled."})
        svc.store.update_post(pid, status="cancelled")
        return {"ok": True}

    @app.delete("/v1/admin/social/posts/{pid}")
    def social_delete(pid: str, _: dict = Depends(admin)):
        p = svc.store.post(pid)
        if p is None:
            raise HTTPException(404, "not found")
        if p["status"] == "publishing":
            raise HTTPException(409, {"error": "locked", "message": "This post is being published right now."})
        svc.store.delete_post(pid)
        return {"ok": True}

    @app.post("/v1/admin/social/posts/{pid}/retry")
    def social_retry(pid: str, _: dict = Depends(admin)):
        try:
            svc.retry(pid)
        except SocialError as e:
            raise fail(e)
        return {"ok": True}

    @app.post("/v1/admin/social/bulk")
    def social_bulk(body: BulkIn, a: dict = Depends(admin)):
        accounts = list(dict.fromkeys(body.account_ids))
        problems: list[dict] = []
        try:
            if body.start_date:
                date.fromisoformat(body.start_date)
            open_items = [i for i, p in enumerate(body.posts) if not (p.date and p.time)]
            slots = iter(svc.plan(len(open_items), body.start_date, body.times, body.skip_days))
            rows = []
            for i, p in enumerate(body.posts):
                at = svc.local_time(p.date, p.time) if p.date and p.time else next(slots)
                for why in svc.validate(p.text, accounts, []):
                    problems.append({"row": i + 1, "problem": why})
                if at <= svc.now():
                    problems.append({"row": i + 1, "problem": "That time has passed."})
                rows.append({"text": p.text, "account_ids": accounts, "media_ids": [], "run_at": at,
                             "source": body.source or f"Bulk import {svc.now().astimezone(svc.tz):%d %b %Y}"})
        except (SocialError, ValueError) as e:
            raise fail(e if isinstance(e, SocialError) else SocialError("The start date must be YYYY-MM-DD."))
        preview = [{"row": i + 1, "local": r["run_at"].astimezone(svc.tz).strftime("%Y-%m-%d %H:%M"),
                    "text": r["text"][:120]} for i, r in enumerate(rows)]
        out = {"count": len(rows), "problems": problems[:50], "problem_count": len(problems),
               "first": preview[:5], "last": preview[-3:] if len(preview) > 5 else [],
               "starts": min(preview, key=lambda r: r["local"])["local"] if preview else None,
               "ends": max(preview, key=lambda r: r["local"])["local"] if preview else None}
        if body.dry_run or problems:
            return {**out, "created": 0}
        svc.store.create_posts(rows, a["id"])
        return {**out, "created": len(rows)}

    @app.post("/v1/internal/social/publish")
    def social_publish(x_cron_token: str = Header("")):
        if not cron_token or not hmac.compare_digest(x_cron_token, cron_token):
            raise HTTPException(404, "not found")
        return svc.publish_due()
