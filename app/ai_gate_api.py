"""The AI safety gate in the API, the admin's System health and AI status page (owner, 27 December 2026).

  Gated(credits, gate)        wraps Growth credits: every AI request in Growth Studio passes the gate (app/ai_gate.py)
  gated(gate, feature, c)     the same around Consult (app/main.py)
  video_check(gate)           the gate before a video edit starts (video/reel/api.py)
  GET  /v1/admin/health       red and amber cards: what is stopped, why, since when, and the button that fixes it
  GET  /v1/admin/ai-status    every feature, today's numbers, spend and video minutes, stopped accounts, limits
  PUT  /v1/admin/ai-status/features        switch an AI feature on or off for everyone
  PUT  /v1/admin/ai-status/limits          change the limits
  POST /v1/admin/ai-status/allow-today     lift the spending ceiling or the video minutes for the rest of today
  POST /v1/admin/ai-status/resume          lift a pause for everyone
  POST /v1/admin/ai-status/unblock         switch a stopped account back on (resolves its automatic ticket)
  POST /v1/admin/ai-status/test            one tiny real AI request: works, or the exact error
  GET  /v1/admin/alerts · POST /v1/admin/alerts/{id}/dismiss
  POST /v1/internal/ai-gate/sweep          the scheduler (X-Cron-Token): video stops, reminders, held-back emails

Support tickets (and the automatic ticket when a counsellor is stopped) are app/support_api.py. Resolving that ticket
lifts the stop and emails the counsellor that it's fixed.
"""

import contextvars
import hmac
import logging
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .ai_gate import FEATURES, SCOPE_NAMES, Gate, GateRefused, ist_day

LOG = logging.getLogger("yc.ai_gate")
CLIENT_IP: contextvars.ContextVar[str | None] = contextvars.ContextVar("yc_client_ip", default=None)
KIND_FEATURE = {"script": "scripts", "remake": "scripts", "post_texts": "scripts", "guide": "guides"}
SUPPORT_EMAIL = "yourcounselor@fabeminds.com"


def http(e: GateRefused):
    from fastapi import HTTPException
    return HTTPException(e.status, {"error": e.code, "message": e.message})


def failed(exc: BaseException | None) -> tuple[bool, bool, str | None]:
    """(failed, refused, short error code) for how a request ended. A refusal (no credits, client details, a 4xx) is
    not a failure: nothing broke on our side."""
    if exc is None:
        return False, False, None
    status = getattr(exc, "status_code", None)
    if status is not None:
        detail = getattr(exc, "detail", None)
        code = detail.get("error") if isinstance(detail, dict) else None
        return status >= 500, status < 500, (code or f"http_{status}")[:60]
    name = type(exc).__name__
    if name in ("IdentifiersInInput", "GrowthOwnKeyError", "DeidRejected", "ConsultationError", "PermissionError"):
        return False, True, name
    return True, False, name[:60]


def _begin(gate: Gate, feature: str, cid, own: bool = False, minutes: float = 0.0):
    """The gate's checks, or None when the gate itself can't be read (before migration 039): no limits rather than
    no AI. Raises the HTTP error when the gate refuses."""
    try:
        return gate.begin(feature, cid, CLIENT_IP.get(), own=own, minutes=minutes)
    except GateRefused as e:
        raise http(e) from None
    except Exception:      # noqa: BLE001
        LOG.exception("AI gate unavailable; request allowed")
        return None


def _finish(gate: Gate, ticket, exc: BaseException | None):
    if ticket is None:
        return None
    is_failed, refused, code = failed(exc)
    try:
        stop = gate.finish(ticket, is_failed, code, refused=refused)
    except Exception:      # noqa: BLE001 - the gate's own trouble never hides the real answer
        LOG.exception("AI gate: couldn't record the end of a request")
        return None
    return http(stop) if stop else None


class Gated:
    """Growth credits with the AI safety gate in front (app/growth/credits.charged calls authorize, settle, after)."""

    class _Funding:
        def __init__(self, inner, ticket):
            self.inner, self.ticket = inner, ticket

    def __init__(self, credits, gate: Gate):
        self.credits, self.gate = credits, gate

    def status(self, c: dict) -> dict:
        return self.credits.status(c)

    def authorize(self, c: dict, request_key: str, kind: str = "script"):
        funding = self.credits.authorize(c, request_key, kind)
        own = getattr(funding, "kind", None) == "own_key"
        try:
            ticket = _begin(self.gate, KIND_FEATURE.get(kind, "scripts"), c["id"], own=own)
        except BaseException:
            self.credits.settle(c, funding, False)       # refused: the credits come straight back
            raise
        return Gated._Funding(funding, ticket) if ticket is not None else funding

    def free(self, c: dict, kind: str = "script"):
        """The gate for a free AI step (app/growth/credits.gated_free): counted and limited, nothing charged."""
        return _begin(self.gate, KIND_FEATURE.get(kind, "scripts"), c["id"])

    def free_after(self, ticket, exc: BaseException | None):
        return _finish(self.gate, ticket, exc)

    def settle(self, c: dict, funding, delivered: bool) -> None:
        self.credits.settle(c, funding.inner if isinstance(funding, Gated._Funding) else funding, delivered)

    def after(self, c: dict, funding, exc: BaseException | None):
        if not isinstance(funding, Gated._Funding):
            return None
        return _finish(self.gate, funding.ticket, exc)


@contextmanager
def gated(gate: Gate, feature: str, c: dict, own: bool = False):
    """The gate around one AI request outside Growth Studio (Consult). On the failure that stops the counsellor,
    the gate's message replaces the error."""
    ticket = _begin(gate, feature, c["id"], own=own)
    try:
        yield
    except BaseException as e:
        instead = _finish(gate, ticket, e)
        if instead is not None:
            raise instead from None
        raise
    _finish(gate, ticket, None)


def video_check(gate: Gate):
    """For video/reel/api.py: before a video edit starts (and its credits are held). Raises the HTTP error."""
    def check(c: dict, seconds: float) -> None:
        ticket = _begin(gate, "videos", c["id"], minutes=max(0.0, float(seconds or 60)) / 60.0)
        if ticket is not None:
            try:
                gate.store.end_attempt(ticket.id, "ok", None)   # started; how it ends is read from reel_jobs
            except Exception:  # noqa: BLE001
                pass
    return check


def record_public_block(gate: Gate, group: str) -> None:
    """A sign-up or booking request refused by the per-network limits: counted for the admin (no address)."""
    try:
        gate.store.public_block(group, ist_day(gate.clock()))
    except Exception:      # noqa: BLE001
        pass


def server_limits() -> dict:
    """What the deploy set (.github/workflows): shown read-only in AI status."""
    return {"server_max_instances": os.environ.get("SERVER_MAX_INSTANCES") or None,
            "video_max_workers": os.environ.get("REEL_MAX_WORKERS") or "3"}


def install(app, gate: Gate, *, admin, support, router=None, cron_token: str = ""):
    """`support` (app/support_api.Support) opens the automatic tickets and sends the emails; `router` answers
    Test now; `cron_token` lets the scheduler run the sweep."""
    from fastapi import Depends, Header, HTTPException, Request
    from pydantic import BaseModel, ConfigDict, Field

    @app.middleware("http")
    async def _client_ip(request: Request, call_next):
        hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        token = CLIENT_IP.set(hops[-2] if len(hops) >= 2 else (hops[0] if hops else
                                                                (request.client.host if request.client else None)))
        try:
            if request.method == "POST" and request.url.path.startswith("/v1/reels/") and \
                    request.url.path.endswith("/start"):
                try:
                    gate.require_on("videos")      # the switch even where the video routes don't call the gate
                except GateRefused as e:
                    from fastapi.responses import JSONResponse
                    return JSONResponse({"detail": {"error": e.code, "message": e.message}}, status_code=e.status)
                except Exception:  # noqa: BLE001 - the gate can't be read: let the request through
                    pass
            return await call_next(request)
        finally:
            CLIENT_IP.reset(token)

    class FeatureIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        feature: str = Field(pattern="^(scripts|guides|videos|consult)$")
        on: bool

    class LimitsIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        limits: dict[str, int]

    class UnblockIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        clinician_id: uuid.UUID
        scope: str | None = Field(default=None, pattern="^(ai|videos|all)$")

    class ResumeIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        scope: str | None = Field(default=None, pattern="^(ai|videos)$")

    class AllowIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        what: str = Field(pattern="^(spend|minutes)$")

    class TestIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        feature: str = Field(pattern="^(scripts|guides|videos|consult)$")

    def status():
        return {**gate.status(server_limits()), "alerts": gate.store.open_alerts()}

    def today_alerts() -> list[dict]:
        start = datetime.now(timezone.utc) - timedelta(hours=24)
        return [a for a in gate.store.open_alerts() if datetime.fromisoformat(a["created_at"]) >= start]

    @app.get("/v1/admin/health")
    def health(_: dict = Depends(admin)):
        s = gate.status(server_limits())
        return {"items": s["health"], "earlier": today_alerts()}

    @app.get("/v1/admin/ai-status")
    def ai_status(_: dict = Depends(admin)):
        return status()

    @app.put("/v1/admin/ai-status/features")
    def ai_feature(body: FeatureIn, a: dict = Depends(admin)):
        gate.set_feature(body.feature, body.on, a["id"])
        return status()

    @app.put("/v1/admin/ai-status/limits")
    def ai_limits(body: LimitsIn, a: dict = Depends(admin)):
        try:
            gate.set_limits(body.limits, a["id"])
        except ValueError as e:
            raise HTTPException(422, {"error": "invalid", "message": str(e)})
        return status()

    @app.post("/v1/admin/ai-status/allow-today")
    def ai_allow(body: AllowIn, a: dict = Depends(admin)):
        gate.allow_today(body.what, a["id"])
        return status()

    @app.post("/v1/admin/ai-status/resume")
    def ai_resume(body: ResumeIn | None = None, a: dict = Depends(admin)):
        gate.resume(a["id"], body.scope if body else None)
        return status()

    @app.post("/v1/admin/ai-status/unblock")
    def ai_unblock(body: UnblockIn, a: dict = Depends(admin)):
        for tid in gate.unblock(body.clinician_id, a["id"], body.scope):
            support.resolve(tid, a, "Switched back on in AI status")
        return status()

    @app.post("/v1/admin/ai-status/test")
    def ai_test(body: TestIn, _: dict = Depends(admin)):
        """One tiny real request to the AI service the feature uses (a fraction of a rupee). Videos are edited by
        our own video worker, not this AI service: their test is the worker's state."""
        if body.feature == "videos":
            return {"ok": None, "message": "AI video edits run on the video worker. Check today's numbers on this "
                                           "card and the latest edits in Growth Studio."}
        if router is None:
            return {"ok": False, "message": "No AI service is set up on this server."}
        started = time.monotonic()
        try:
            out, _ = router.run_structured("Answer with JSON only.", '{"say": "ok"}',
                                           {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                            "required": ["ok"]}, max_tokens=50)
            ms = int((time.monotonic() - started) * 1000)
            if out is None:
                return {"ok": False, "message": f"The AI service answered without a usable reply ({ms} ms)."}
            return {"ok": True, "message": f"Working: the AI service ({getattr(router, 'model', 'AI')}) answered "
                                           f"in {ms} ms."}
        except Exception as e:     # noqa: BLE001 - shown to the admin: the provider's error type and a short reason
            return {"ok": False, "message": f"Not working: {type(e).__name__}: {str(e)[:200]}"}

    @app.get("/v1/admin/alerts")
    def admin_alerts(_: dict = Depends(admin)):
        return {"alerts": gate.store.open_alerts()}

    @app.post("/v1/admin/alerts/{alert_id}/dismiss")
    def admin_alert_dismiss(alert_id: uuid.UUID, a: dict = Depends(admin)):
        gate.store.dismiss_alert(str(alert_id), a["id"])
        return {"alerts": gate.store.open_alerts()}

    @app.post("/v1/internal/ai-gate/sweep")
    def ai_sweep(x_cron_token: str = Header("")):
        if not cron_token or not hmac.compare_digest(x_cron_token, cron_token):
            raise HTTPException(403, "forbidden")
        gate.sweep(force=True)
        return {"ok": True}

    # --- emails: at most `alert_emails_per_hour`, the rest in the next one as a summary -------------------------
    def flush() -> None:
        lim = gate.settings()["limits"]
        now = datetime.now(timezone.utc)
        if gate.store.emailed_since(now - timedelta(hours=1)) >= lim["alert_emails_per_hour"]:
            return
        waiting = gate.store.unemailed_alerts()
        if not waiting:
            return
        first, rest = waiting[-1], waiting[:-1]
        body = first["message"]
        if rest:
            body += "\n\nAlso since the last email:\n" + "\n".join(f"- {a['title']}" for a in rest)
        support.mail(f"YourCounselor alert: {first['title']}" + (f" (+{len(rest)} more)" if rest else ""),
                     body + "\n\nSee System health at the top of the web admin.")
        gate.store.mark_emailed([a["id"] for a in waiting], now)

    def open_ticket(cid: str, feature: str, error: str):
        return support.auto(cid, FEATURES.get(feature, feature), error)

    def remind(block: dict) -> None:
        if block.get("ticket_id"):
            support.escalate(block["ticket_id"])
        who = block.get("name") or block.get("email") or "A counsellor"
        support.mail(f"YourCounselor reminder: {who} is still waiting",
                     f"{who}'s {SCOPE_NAMES.get(block.get('scope'), 'AI')} has been stopped for "
                     f"{gate.settings()['limits']['remind_hours']} hours. Their ticket is now Urgent. Resolve it in "
                     f"the Support portal (/support) to switch them back on.")

    def resolved(ticket: dict, actor: dict | None) -> None:
        """A ticket was resolved in the Support portal: lift the stop behind it and tell the counsellor."""
        cid = gate.unblock_ticket(ticket["id"], (actor or {}).get("id"))
        if cid:
            support.notify_fixed(ticket)

    gate.open_ticket, gate.on_alert, gate.on_remind, gate.on_flush = open_ticket, lambda a: flush(), remind, flush
    support.on_resolved = resolved


def spend_today_from(conn):
    """Today's estimated AI spend on our key (India time): Growth Studio (growth_ai_calls) and Consult (turns).
    Own keys cost us nothing."""
    from .ai_gate import day_start
    from .growth.usage import cost_inr

    def spend() -> float:
        since = day_start(datetime.now(timezone.utc))
        total = 0.0
        with conn() as c:
            rows = c.execute("""select model, sum(input_tokens) i, sum(output_tokens) o from growth_ai_calls
                                where created_at >= %s and model not like 'own:%%' group by model""",
                             (since,)).fetchall()
            total += sum(cost_inr(r["model"], int(r["i"] or 0), int(r["o"] or 0)) for r in rows)
            rows = c.execute("""select model, sum(coalesce((usage->>'input_tokens')::bigint, 0)) i,
                                       sum(coalesce((usage->>'output_tokens')::bigint, 0)) o
                                from turns where created_at >= %s group by model""", (since,)).fetchall()
            total += sum(cost_inr(r["model"], int(r["i"] or 0), int(r["o"] or 0)) for r in rows)
        return total
    return spend


__all__ = ["Gated", "gated", "video_check", "record_public_block", "install", "spend_today_from", "http", "failed"]
