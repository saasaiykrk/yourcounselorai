"""Webinar demo codes: the rules (owner, 27 December 2026). Standard library only; the database side is demo_db.py.

The admin makes a code in the web admin (Demos): how many sign-ups in all and, if wanted, per day (India time), from
when to when, the Growth Studio credits it gives (4) and for how many hours (24). A counsellor who has just signed up
(real email and mobile) types the code in the app and gets, for those hours:
  * Growth Studio with the code's credits (once, not daily);
  * a demo booking page at a random demo-xxxx link: a "Demo page" banner, hidden from search, at most 5 test
    bookings, no payments, emails to the counsellor only.
Never the clinical assistant or AI-Guided reports: those need a verified registration (CLAUDE.md rule 7: the level
comes only from the verified clinicians row; a demo gives no level). One demo per account and per mobile number.
If they buy a plan the account and its work stay and the demo page goes. If not, the account is kept (never deleted)
and waits on "Choose a plan"; the demo page, its test bookings and the demo's scripts go after 7 days."""
from __future__ import annotations

import re
from datetime import datetime, timezone

SLUG_PREFIX = "demo-"
KEEP_DAYS = 7                 # demo content is removed this long after a demo ends without a plan
MAX_TEST_BOOKINGS = 5
CODE_RE = re.compile(r"^[A-Z0-9-]{3,32}$")

NOT_FOUND = "We couldn't find that code. Check it and try again."
FULL = "This demo code is full or has ended."
ALREADY_USED = "A demo has already been used with this account or mobile number."
NOT_NEW = "Demo codes are for new accounts. Choose a plan to keep going."
NO_MOBILE = "Add your mobile number to your profile first."
BOOKINGS_FULL = "This demo page has taken its 5 test bookings."
# Owner, 28 Dec 2026: one demo per phone, and no throwaway email addresses.
DEVICE_NEEDED = "Demo codes work in the YourCounselor app on your phone. Open the app and enter the code there."
DEVICE_USED = "A demo has already been used on this phone."
DISPOSABLE_EMAIL = "Demo codes need your own email address, not a temporary one. Sign up with your usual email."
DEVICE_RE = re.compile(r"^[A-Za-z0-9-]{8,128}$")


def device_key(device: str | None) -> str | None:
    """The phone's ID as the app sends it → the one-way hash kept for "one demo per phone" (never the ID itself),
    or None if there is none (the web panel) or it doesn't look like one."""
    import hashlib
    d = (device or "").strip()
    if not DEVICE_RE.match(d):
        return None
    return hashlib.sha256(f"yourcounselor-demo-device:{d.lower()}".encode()).hexdigest()


class DemoError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind, self.message = kind, message


def normal_code(text: str | None) -> str | None:
    """A code as typed (any case, spaces around it) → its stored form, or None if it cannot be one."""
    t = (text or "").strip().upper()
    return t if CODE_RE.match(t) else None


def is_demo_slug(slug: str | None) -> bool:
    return bool(slug) and slug.startswith(SLUG_PREFIX)


def open_now(code: dict, now: datetime, total: int, today: int) -> bool:
    """The code can take one more sign-up now: switched on, inside its window, under both limits."""
    return (bool(code["enabled"]) and code["starts_at"] <= now < code["ends_at"] and total < code["max_signups"]
            and (code["daily_limit"] is None or today < code["daily_limit"]))


def _when(v, field: str) -> datetime:
    if isinstance(v, datetime):
        t = v
    else:
        try:
            t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        except ValueError:
            raise DemoError("invalid", f"{field}: a date and time")
    if t.tzinfo is None:
        raise DemoError("invalid", f"{field}: a date and time with its time zone")
    return t.astimezone(timezone.utc)


def _int(d: dict, field: str, default, lo: int, hi: int, optional: bool = False):
    v = d.get(field, default)
    if v is None and optional:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise DemoError("invalid", f"{field}: a whole number from {lo} to {hi}")
    return v


def validate_code(d: dict) -> dict:
    """The admin's form → a stored code, or DemoError naming the field."""
    code = normal_code(d.get("code"))
    if not code:
        raise DemoError("invalid", "code: 3 to 32 letters, numbers or dashes, like WEBINAR27")
    label = str(d.get("label") or "").strip()
    if len(label) > 80:
        raise DemoError("invalid", "label: at most 80 characters")
    out = {"code": code, "label": label,
           "max_signups": _int(d, "max_signups", None, 1, 100000),
           "daily_limit": _int(d, "daily_limit", None, 1, 100000, optional=True),
           "credits": _int(d, "credits", 4, 0, 100),
           "hours": _int(d, "hours", 24, 1, 168),
           "starts_at": _when(d.get("starts_at"), "starts_at"),
           "ends_at": _when(d.get("ends_at"), "ends_at"),
           "enabled": bool(d.get("enabled", True))}
    if out["ends_at"] <= out["starts_at"]:
        raise DemoError("invalid", "ends_at: after the start")
    return out


def view(row: dict | None, has_plan: bool) -> dict | None:
    """What /v1/me tells the app about this account's demo. ended: it ran out and no plan was bought."""
    if not row:
        return None
    paid = row["paid_at"] is not None
    return {"active": bool(row["active"]), "ends_at": row["ends_at"].isoformat(),
            "ended": not row["active"] and not paid and not has_plan, "paid": paid,
            "booking_slug": row.get("slug")}
