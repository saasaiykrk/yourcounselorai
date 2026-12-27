"""
What an AI generation in Growth Studio costs (P1-14): the rules live in app/billing.py and BillingService; this is
the small seam the Growth routes call, so they stay testable without billing.

  * Counted (owner, 26 Dec 2026; app/billing.py CREDIT_COSTS): a new AI script ("script"), a script remake
    ("remake"), every AI free-guide PDF ("guide": a script's first, a new version, one for an own script) and
    "Write these with AI" for an own script ("post_texts"). 1 credit each, today's free credits first.
  * Free: editing by hand, approving, changing a guide's look, booking line or "My take", the PDF again.
  * A generation that fails (AI error, every draft blocked) gives its credits back.
"""
from __future__ import annotations

import uuid
from contextlib import contextmanager


class Free:
    """No billing (tests, DEV_MODE): everything is free."""

    def status(self, c: dict) -> dict:
        return {"pricing": False, "locked": False, "daily": False, "daily_used": False, "credits": 0,
                "offer": None, "message": None, "own": True}

    def authorize(self, c: dict, request_key: str, kind: str = "script"):
        return None

    def settle(self, c: dict, funding, delivered: bool) -> None:
        pass


class Billed:
    """Growth credits through BillingService (free script a day, Growth packs, the 402 offer)."""

    def __init__(self, billing_service):
        self.svc = billing_service

    def status(self, c: dict) -> dict:
        return self.svc.growth_status(c)

    def authorize(self, c: dict, request_key: str, kind: str = "script"):
        return self.svc.growth_authorize(c, request_key, kind)

    def settle(self, c: dict, funding, delivered: bool) -> None:
        if funding is not None:
            self.svc.growth_settle(c, funding, delivered)


@contextmanager
def charged(credits, c: dict, kind: str = "script"):
    """Holds the credits for this kind of work for the body; spent if it finishes, given back
    if it raises. Raises the 402 before any AI call when there is nothing to pay with."""
    funding = credits.authorize(c, "growth-" + uuid.uuid4().hex, kind)
    after = getattr(credits, "after", None)     # the AI safety gate (app/ai_gate_api.py): how the request ended
    try:
        yield funding
    except BaseException as e:
        credits.settle(c, funding, False)
        instead = after(c, funding, e) if after else None
        if instead is not None:
            raise instead from None
        raise
    credits.settle(c, funding, True)
    if after:
        after(c, funding, None)
