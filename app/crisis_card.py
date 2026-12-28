"""The crisis card on the clinical screens, for the counsellor's country (owner, 28 Dec 2026). Standard library only.

India (and an account with no country): the app shows the clinical register's numbers (CLAUDE.md rule 8;
skill/clinical-assist/references/crisis-resources.md, mirrored in the app and checked by its tests).
Another country: that country's lines from app/growth/rules/crisis-other-countries.md, the list the owner approved on
25 December 2026 and for the clinical card on 28 December 2026. A country not on that list: no numbers, only "call
your local emergency number" (never India's numbers). Nothing here holds a number.

own_lines: up to 3 numbers the counsellor adds for their own area. They appear only on that counsellor's card, marked
"Added by you, not checked by YourCounselor". The counsellor's own entries, never a client's; never logged (rule 5).
"""
from __future__ import annotations

import re

from .growth import crisis

MAX_OWN = 3
SERVICE_MAX = 40
_NUMBER = re.compile(r"^\+?[0-9][0-9 -]{1,22}[0-9]$")


class OwnLinesError(ValueError):
    pass


def _service_name(text: str) -> str:
    """"the Suicide & Crisis Lifeline" → "Suicide & Crisis Lifeline" (the register's rows read as part of a sentence)."""
    t = text.strip()
    t = t[4:] if t.lower().startswith("the ") else t
    return t[:1].upper() + t[1:]


def country_lines(country: str | None) -> dict:
    """{"source": "india" | "listed" | "unlisted", "country": "AE", "country_name": "...", "lines": [...]}.
    lines: [{"service", "number"}], emergency first; empty for India (the app has the register) and unlisted."""
    code = (country or "IN").upper()
    if code == "IN":
        return {"source": "india", "country": "IN", "country_name": "India", "lines": []}
    row = crisis.other_countries().get(code)
    name = crisis.COUNTRIES.get(code)
    if not row:
        return {"source": "unlisted", "country": code, "country_name": name, "lines": []}
    lines = [{"service": "Emergency", "number": n} for n in row["emergency"]]
    lines += [{"service": _service_name(row["service"]), "number": n} for n in row["line"]]
    return {"source": "listed", "country": code, "country_name": name, "lines": lines}


def clean_own(items) -> list[dict]:
    """The counsellor's own numbers, checked: at most 3, each a service name and a phone number. Raises OwnLinesError
    with a message that never repeats what was typed."""
    if not isinstance(items, list):
        raise OwnLinesError("lines: a list")
    if len(items) > MAX_OWN:
        raise OwnLinesError(f"Add at most {MAX_OWN} numbers.")
    out = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            raise OwnLinesError(f"Number {i}: a name and a number.")
        service = " ".join(str(it.get("service") or "").split())
        number = " ".join(str(it.get("number") or "").split())
        if not 2 <= len(service) <= SERVICE_MAX:
            raise OwnLinesError(f"Number {i}: give the service's name (2 to {SERVICE_MAX} characters).")
        digits = sum(ch.isdigit() for ch in number)
        if not _NUMBER.match(number) or not 3 <= digits <= 15:
            raise OwnLinesError(f"Number {i}: a phone number of 3 to 15 digits (spaces, - and a leading + are fine).")
        out.append({"service": service, "number": number})
    return out


def card(row: dict | None) -> dict:
    """What /v1/me returns for the card: the country's lines and the counsellor's own numbers."""
    row = row or {}
    own = row.get("own_crisis_lines") or []
    return {**country_lines(row.get("country")), "own": [o for o in own if isinstance(o, dict)]}
