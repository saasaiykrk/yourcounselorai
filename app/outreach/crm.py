"""
The link to the sales CRM (its Google Apps Script web app). Two calls, both with a key that can do nothing else:
  outreachLead    a person who replied (or booked) becomes a lead of the CRM's owner, source LinkedIn
  outreachBooked  which outreach codes have a demo booked
Never logs a name, a link or the key.
"""
from __future__ import annotations

import logging
import os
import re

import httpx

log = logging.getLogger("outreach")
CODE = re.compile(r"[a-z0-9]{10}")


class CrmError(Exception):
    pass


class Crm:
    def __init__(self, url: str, key: str, transport: httpx.BaseTransport | None = None):
        self._url, self._key = url, key
        self.ready = url.startswith("https://script.google.com/") and bool(key)
        # Apps Script answers a POST with a redirect to the result, which must be followed.
        self._http = httpx.Client(timeout=25, follow_redirects=True, transport=transport)

    @classmethod
    def from_env(cls) -> "Crm":
        return cls(os.environ.get("OUTREACH_CRM_URL", ""), os.environ.get("OUTREACH_CRM_KEY", ""))

    def _call(self, op: str, **body) -> dict:
        try:
            d = self._http.post(self._url, json={"op": op, "key": self._key, **body}).json()
        except (httpx.HTTPError, ValueError) as e:
            log.warning("outreach crm call failed: op=%s %s", op, type(e).__name__)
            raise CrmError("The CRM didn't answer.") from None
        if not isinstance(d, dict) or not d.get("ok"):
            log.warning("outreach crm call refused: op=%s", op)
            raise CrmError("The CRM refused the request. Check that its script is updated and the key is right.")
        return d

    def add_lead(self, person: dict, phone: str = "") -> None:
        self._call("outreachLead", code=person["code"], name=person["name"], title=person["title"],
                   company=person["company"], profile=person["profile_url"], phone=phone)

    def booked(self) -> dict[str, str]:
        rows = self._call("outreachBooked").get("booked") or []
        return {r["code"]: str(r.get("date") or "") for r in rows
                if isinstance(r, dict) and CODE.fullmatch(str(r.get("code") or ""))}
