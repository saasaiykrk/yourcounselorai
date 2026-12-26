"""
Growth Studio usage for the admin (GET /v1/admin/growth/usage): totals, a daily chart, per counsellor, recent failures.
Counts, tokens and an estimated cost only, never any script or guide text.

The cost is an ESTIMATE from token counts and the providers' published per-token prices below (US$ per 1M tokens,
input / output). Google's or Anthropic's bill is the real figure; update PRICES when their prices change.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

INR_PER_USD = 88.0
PRICES = {                                   # (input, output) US$ per 1M tokens
    "gemini-3.8-flash": (0.75, 3.75),        # introductory price until 31 Dec 2026
    "claude-opus-5-5": (4.0, 20.0),
}
DEFAULT_PRICE = (4.0, 20.0)                  # unknown model: priced high rather than low
IST = timezone(timedelta(hours=5, minutes=30))


def cost_inr(model: str | None, input_tokens: int, output_tokens: int) -> float:
    if str(model or "").startswith("own:"):     # the counsellor's own key (BYOK Scale): they pay, not us
        return 0.0
    pin, pout = PRICES.get(str(model or ""), DEFAULT_PRICE)
    return (input_tokens * pin + output_tokens * pout) / 1_000_000 * INR_PER_USD


def _day(t: datetime) -> str:
    return t.astimezone(IST).date().isoformat()


def summary(calls: list[dict], scripts: list[dict], guides: list[dict], people: dict[str, dict],
            days: int = 30, now: datetime | None = None) -> dict:
    """calls: {clinician_id, skill, model, ok, input_tokens, output_tokens, created_at}; scripts/guides:
    {clinician_id, created_at}; people: {clinician_id: {name, email}}."""
    now = now or datetime.now(timezone.utc)
    today = _day(now)
    since = {"today": None, "week": now - timedelta(days=7), "month": now - timedelta(days=30)}

    def in_range(t, key):
        return _day(t) == today if key == "today" else t >= since[key]

    def block(key):
        cs = [c for c in calls if in_range(c["created_at"], key)]
        return {"scripts": sum(1 for s in scripts if in_range(s["created_at"], key)),
                "guides": sum(1 for g in guides if in_range(g["created_at"], key)),
                "ai_calls": len(cs), "failed": sum(1 for c in cs if not c["ok"]),
                "input_tokens": sum(c["input_tokens"] for c in cs),
                "output_tokens": sum(c["output_tokens"] for c in cs),
                "cost_inr": round(sum(cost_inr(c["model"], c["input_tokens"], c["output_tokens"]) for c in cs), 2)}

    daily = {}
    start = now - timedelta(days=days - 1)
    for i in range(days):
        daily[_day(start + timedelta(days=i))] = {"scripts": 0, "guides": 0, "ai_calls": 0, "cost_inr": 0.0}
    for c in calls:
        d = daily.get(_day(c["created_at"]))
        if d is not None:
            d["ai_calls"] += 1
            d["cost_inr"] += cost_inr(c["model"], c["input_tokens"], c["output_tokens"])
    for rows, key in ((scripts, "scripts"), (guides, "guides")):
        for r in rows:
            d = daily.get(_day(r["created_at"]))
            if d is not None:
                d[key] += 1

    month = now - timedelta(days=30)
    per: dict[str, dict] = {}

    def row(cid):
        p = people.get(str(cid), {})
        return per.setdefault(str(cid), {"clinician_id": str(cid), "name": p.get("name") or "", "email": p.get("email")
                                         or "", "scripts": 0, "guides": 0, "ai_calls": 0, "failed": 0,
                                         "cost_inr": 0.0, "last_used": None, "credits_left": p.get("credits_left", 0),
                                         "credits_expire": p.get("credits_expire"),
                                         "free_today_used": bool(p.get("free_today_used"))})
    for cid, p in people.items():   # credit holders who haven't used Growth Studio this month still show
        if p.get("credits_left") or p.get("free_today_used"):
            row(cid)
    for c in calls:
        if c.get("clinician_id") and c["created_at"] >= month:
            r = row(c["clinician_id"])
            r["ai_calls"] += 1
            r["failed"] += 0 if c["ok"] else 1
            r["cost_inr"] += cost_inr(c["model"], c["input_tokens"], c["output_tokens"])
            r["last_used"] = max(filter(None, [r["last_used"], c["created_at"].isoformat()]))
    for rows, key in ((scripts, "scripts"), (guides, "guides")):
        for s in rows:
            if s["created_at"] >= month:
                row(s["clinician_id"])[key] += 1
    counsellors = sorted(per.values(), key=lambda r: -r["cost_inr"])
    for r in counsellors:
        r["cost_inr"] = round(r["cost_inr"], 2)
    failures = [{"at": c["created_at"].isoformat(), "skill": c["skill"], "model": c["model"],
                 "name": people.get(str(c.get("clinician_id")), {}).get("name") or ""}
                for c in sorted(calls, key=lambda c: c["created_at"], reverse=True) if not c["ok"]][:20]
    return {"totals": {k: block(k) for k in ("today", "week", "month")},
            "daily": [{"day": d, **v, "cost_inr": round(v["cost_inr"], 2)} for d, v in daily.items()],
            "counsellors": counsellors, "failures": failures,
            "recent": [{"at": c["created_at"].isoformat(), "skill": c["skill"], "model": c["model"], "ok": bool(c["ok"]),
                        "input_tokens": c["input_tokens"], "output_tokens": c["output_tokens"],
                        "cost_inr": round(cost_inr(c["model"], c["input_tokens"], c["output_tokens"]), 2),
                        "name": people.get(str(c.get("clinician_id")), {}).get("name") or ""}
                       for c in sorted(calls, key=lambda c: c["created_at"], reverse=True)][:50],
            "prices": {"inr_per_usd": INR_PER_USD, "per_million_usd": PRICES,
                       "note": "Estimated from tokens and published prices; your Google or Anthropic bill is exact."}}


def activity(rows: list[dict], people: dict[str, dict], days: int) -> dict:
    """The admin's list of every script, guide and video edit, newest first: who, what and when. No text: the rows
    carry no script, guide or caption content, only kind, AI or own, language, status and the time."""
    def when(t):
        return t.isoformat() if hasattr(t, "isoformat") else str(t)
    out = []
    for r in rows:
        cid = str(r["clinician_id"])
        who = people.get(cid) or {}
        item = {"kind": r["kind"], "id": str(r["id"]), "at": when(r["at"]), "clinician_id": cid,
                "name": who.get("name") or "", "email": who.get("email") or ""}
        for k in ("own", "language", "status", "guide", "pages", "mode"):
            if k in r:
                item[k] = r[k]
        out.append(item)
    counts = {k: sum(1 for i in out if i["kind"] == k) for k in ("script", "guide", "video")}
    counts["own_scripts"] = sum(1 for i in out if i["kind"] == "script" and i.get("own"))
    return {"days": days, "counts": counts, "rows": out}
