"""The AI safety gate in the API, the admin's AI status page and support tickets (owner, 27 December 2026).

  Gated(credits, gate)        wraps Growth credits: every AI request in Growth Studio passes the gate (app/ai_gate.py)
  GET  /v1/admin/ai-status    what works, what is paused and why, today's counts and spend, stopped accounts, limits
  PUT  /v1/admin/ai-status/features        switch an AI feature on or off for everyone
  PUT  /v1/admin/ai-status/limits          change the limits
  POST /v1/admin/ai-status/resume          lift an automatic pause now
  POST /v1/admin/ai-status/unblock         switch a stopped account's AI back on
  POST /v1/admin/ai-status/test            one tiny real AI request: works, or the exact error
  GET  /v1/admin/alerts · POST /v1/admin/alerts/{id}/dismiss

Support tickets (and the automatic ticket when a counsellor is stopped) are app/support_api.py.
"""

import contextvars
import logging
import time
import uuid
from datetime import datetime, timezone

from .ai_gate import FEATURES, Gate, GateRefused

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
    if name in ("IdentifiersInInput", "GrowthOwnKeyError"):
        return False, True, name
    return True, False, name[:60]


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
            ticket = self.gate.begin(KIND_FEATURE.get(kind, "scripts"), c["id"], CLIENT_IP.get(), own=own)
        except GateRefused as e:
            self.credits.settle(c, funding, False)
            raise http(e) from None
        except Exception:      # noqa: BLE001 - the gate's own tables can't be read (before migration 038): let it
            LOG.exception("AI gate unavailable; request allowed")     # through rather than hold the credits
            return funding
        return Gated._Funding(funding, ticket)

    def settle(self, c: dict, funding, delivered: bool) -> None:
        self.credits.settle(c, funding.inner if isinstance(funding, Gated._Funding) else funding, delivered)

    def after(self, c: dict, funding, exc: BaseException | None):
        if not isinstance(funding, Gated._Funding):
            return None
        is_failed, refused, code = failed(exc)
        try:
            stop = self.gate.finish(funding.ticket, is_failed, code, refused=refused)
        except Exception:      # noqa: BLE001 - the gate's own trouble never hides the real answer
            LOG.exception("AI gate: couldn't record the end of a request")
            return None
        return http(stop) if stop else None


def install(app, gate: Gate, *, admin, support, router=None):
    """`support` (app/support_api.Support) opens the automatic tickets and sends the alert emails; `router` answers
    Test now."""
    from fastapi import Depends, HTTPException, Request
    from pydantic import BaseModel, ConfigDict, Field

    @app.middleware("http")
    async def _client_ip(request: Request, call_next):
        # AI video edits start here (video/reel/api.py): the admin's switch stops new ones.
        if request.method == "POST" and request.url.path.startswith("/v1/reels/") and \
                request.url.path.endswith("/start"):
            try:
                gate.require_on("videos")
            except GateRefused as e:
                from fastapi.responses import JSONResponse
                return JSONResponse({"detail": {"error": e.code, "message": e.message}}, status_code=e.status)
            except Exception:      # noqa: BLE001 - the switch can't be read (before migration 038): leave it on
                pass
        hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
        token = CLIENT_IP.set(hops[-2] if len(hops) >= 2 else (hops[0] if hops else
                                                                (request.client.host if request.client else None)))
        try:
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

    class TestIn(BaseModel):
        model_config = ConfigDict(extra="forbid")
        feature: str = Field(pattern="^(scripts|guides|videos|consult)$")

    @app.get("/v1/admin/ai-status")
    def ai_status(_: dict = Depends(admin)):
        return {**gate.status(), "alerts": gate.store.open_alerts()}

    @app.put("/v1/admin/ai-status/features")
    def ai_feature(body: FeatureIn, a: dict = Depends(admin)):
        gate.set_feature(body.feature, body.on, a["id"])
        return gate.status()

    @app.put("/v1/admin/ai-status/limits")
    def ai_limits(body: LimitsIn, a: dict = Depends(admin)):
        try:
            gate.set_limits(body.limits, a["id"])
        except ValueError as e:
            raise HTTPException(422, {"error": "invalid", "message": str(e)})
        return gate.status()

    @app.post("/v1/admin/ai-status/resume")
    def ai_resume(a: dict = Depends(admin)):
        gate.resume(a["id"])
        return gate.status()

    @app.post("/v1/admin/ai-status/unblock")
    def ai_unblock(body: UnblockIn, a: dict = Depends(admin)):
        gate.unblock(body.clinician_id, a["id"])
        return gate.status()

    @app.post("/v1/admin/ai-status/test")
    def ai_test(body: TestIn, _: dict = Depends(admin)):
        """One tiny real request to the AI service the feature uses (a fraction of a rupee). Videos are edited by
        our own video worker, not this AI service: their test is the worker's state."""
        if body.feature == "videos":
            return {"ok": None, "message": "AI video edits run on the video worker. Check the latest edits in "
                                           "Growth → Activity."}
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

    def on_alert(a: dict) -> None:
        support.mail(f"YourCounselor alert: {a['title']}", f"{a['message']}\n\nSee AI status in the web admin.")

    gate.open_ticket = lambda cid, feature, error: support.auto(cid, FEATURES.get(feature, feature), error)
    gate.on_alert = on_alert


def spend_today_from(conn):
    """Today's estimated spend on our AI key (India time), from growth_ai_calls. Own keys cost us nothing."""
    from .ai_gate import day_start
    from .growth.usage import cost_inr

    def spend() -> float:
        with conn() as c:
            rows = c.execute("""select model, sum(input_tokens) i, sum(output_tokens) o from growth_ai_calls
                                where created_at >= %s and model not like 'own:%%' group by model""",
                             (day_start(datetime.now(timezone.utc)),)).fetchall()
        return sum(cost_inr(r["model"], int(r["i"] or 0), int(r["o"] or 0)) for r in rows)
    return spend


__all__ = ["Gated", "install", "spend_today_from", "http", "failed"]
