"""
Growth Studio endpoints (step P1-01: Brand Kit). Installed from app/main.py.

  GET    /v1/growth/brand-kit                 the kit, what is still missing, warnings, and the choices to show
  PUT    /v1/growth/brand-kit                 save any of the fields (partial saves are fine; checked here)
  GET/PUT/DELETE /v1/growth/brand-kit/photo   the photo (required) as base64 JSON, like the booking photo
  GET/PUT/DELETE /v1/growth/brand-kit/logo    an optional logo
  GET/PUT /v1/admin/growth-settings           the admin's switch for the whole Growth Studio (off by default)
  POST   /v1/growth/check                     the Ethics Guard on a piece of content (app/growth/guard.py)
  POST   /v1/growth/check/dismiss             the counsellor dismisses warnings (blocks can't be dismissed)
  GET    /v1/growth/topics                    search the topic banks (default: the counsellor's specialties)
  GET    /v1/growth/topics/today              "Today's 5" (app/growth/topics.py)
  GET    /v1/growth/topics/{id}               one topic with its 4 points
  POST   /v1/growth/topics/{id}/confirm       the counsellor confirms the 4 points (owner's decision; a sensitive
                                              topic needs sensitive_ack)
  GET    /v1/admin/growth/activity            every script, guide and video edit (who and when; no text)
  GET    /v1/admin/growth/topics              counts per specialty and the hidden topics
  PUT    /v1/admin/growth/topics/{id}/hidden  hide or show a topic for everyone

Every counsellor route needs a verified clinician and the switch on (404 otherwise, so a half-built feature never
shows). Later steps protect their routes with `brand_kit_required`, which answers 409 BRAND_KIT_INCOMPLETE with the
missing fields until the kit is complete.

No `from __future__ import annotations` here: the request models are defined inside install(), and FastAPI
needs their real classes in the route signatures.
"""

import base64
import binascii
from collections.abc import Callable

from . import brand, guard, topics as topic_bank

PHOTO_MAX_BYTES = 400 * 1024


def photo_type(data: bytes) -> "str | None":
    """The image type from the file's own first bytes (never from what the upload claims), or None."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def kit_view(row: dict) -> dict:
    kit = row["kit"]
    return {"kit": kit, "has_photo": row["has_photo"], "photo_version": row["photo_version"] or None,
            "has_logo": row["has_logo"], "logo_version": row["logo_version"] or None,
            "missing": brand.missing(kit, row["has_photo"]), "complete": not brand.missing(kit, row["has_photo"]),
            "warnings": brand.warnings(kit)}


def install(app, store, verified_clinician, admin, normalize_phone: Callable[[str], "str | None"], credits=None):
    """Adds the routes. Returns `brand_kit_required`, the dependency later Growth Studio routes use. `credits`
    (app/growth/credits.py) answers GET /v1/growth/credits."""
    from fastapi import Depends, HTTPException
    from fastapi.responses import Response
    from pydantic import BaseModel, ConfigDict

    class KitIn(BaseModel):
        model_config = ConfigDict(extra="allow")    # every field is checked in brand.clean()

    class ImageIn(BaseModel):
        image: str                                  # base64; the app resizes before upload

    class SwitchIn(BaseModel):
        enabled: bool

    class CheckIn(BaseModel):
        kind: str
        fields: dict[str, str]
        sensitive: bool = False
        hook_family: str | None = None
        language: str = "en"

    class DismissIn(BaseModel):
        kind: str
        rules: list[str]

    class ConfirmIn(BaseModel):
        sensitive_ack: bool = False
        points: list[str] | None = None      # the counsellor's own wording of the 4 points (null = the bank's)

    class HiddenIn(BaseModel):
        hidden: bool

    def counsellor(c: dict = Depends(verified_clinician)) -> dict:
        if not store.enabled():
            raise HTTPException(404, {"error": "growth_off", "message": "Growth Studio is not available yet."})
        return c

    def brand_kit_required(c: dict = Depends(counsellor)) -> dict:
        row = store.get_kit(c["id"])
        gaps = brand.missing(row["kit"], row["has_photo"])
        if gaps:
            raise HTTPException(409, {"error": "BRAND_KIT_INCOMPLETE", "missing": gaps,
                                      "message": "Finish your Brand Kit first: " +
                                                 ", ".join(brand.LABELS.get(g, g) for g in gaps) + "."})
        return {**c, "brand_kit": row["kit"]}

    @app.get("/v1/growth/credits")
    def growth_credits(c: dict = Depends(counsellor)):
        """Today's free script (Scale, BYOK Scale), Growth credits left and the pack on sale. Learn: locked."""
        from .credits import Free
        return (credits or Free()).status(c)

    @app.get("/v1/growth/brand-kit")
    def brand_kit(c: dict = Depends(counsellor)):
        view = kit_view(store.get_kit(c["id"]))
        # Owner, 27 Dec 2026: no country in the Brand Kit yet → the one chosen at sign-up, ready to save.
        if isinstance(view.get("kit"), dict) and not view["kit"].get("country"):
            from .crisis import COUNTRIES
            if c.get("country") in COUNTRIES:
                view["kit"] = {**view["kit"], "country": c["country"]}
        return {**view, "options": brand.options()}

    @app.put("/v1/growth/brand-kit")
    def brand_kit_save(body: KitIn, c: dict = Depends(counsellor)):
        try:
            changes = brand.clean(body.model_dump(), normalize_phone)
        except brand.BrandKitError as e:
            raise HTTPException(422, {"error": "invalid", "problems": e.problems, "message": e.problems[0]})
        if changes.get("guide_message"):          # printed on every guide: checked like the guides themselves
            from . import core, crisis
            try:
                core.clean_input(changes["guide_message"])
            except core.IdentifiersInInput as e:
                raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
            row = store.get_kit(c["id"])
            kit = brand.merge(row["kit"], changes)
            checked = guard.check("handout", {"next_step_panel": changes["guide_message"],
                                              "disclaimer": crisis.disclaimer(kit.get("display_name") or "", "en",
                                                                             kit.get("country"))},
                                  brand=kit)
            if checked.blocks:
                raise HTTPException(422, {"error": "invalid", "problems": [checked.blocks[0].message],
                                          "message": checked.blocks[0].message})
        row = store.get_kit(c["id"])
        store.save_kit(c["id"], brand.merge(row["kit"], changes))
        return kit_view(store.get_kit(c["id"]))

    def image_routes(which: str, label: str):
        @app.put(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_put")
        def put_image(body: ImageIn, c: dict = Depends(counsellor)):
            try:
                data = base64.b64decode(body.image, validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(422, {"error": "invalid", "message": f"That {label} could not be read."})
            mime = photo_type(data)
            if mime is None:
                raise HTTPException(422, {"error": "invalid", "message": "Choose a JPEG, PNG or WebP image."})
            if len(data) > PHOTO_MAX_BYTES:
                raise HTTPException(422, {"error": "invalid", "message": f"That {label} is too large (at most 400 KB)."})
            return {f"{which}_version": store.set_image(c["id"], which, data, mime)}

        @app.delete(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_delete")
        def delete_image(c: dict = Depends(counsellor)):
            store.set_image(c["id"], which, None, None)
            return {f"{which}_version": None}

        @app.get(f"/v1/growth/brand-kit/{which}", name=f"growth_{which}_get")
        def get_image(c: dict = Depends(counsellor)):
            img = store.image(c["id"], which)
            if not img:
                raise HTTPException(404, f"no {label}")
            return Response(img[0], media_type=img[1], headers={"Cache-Control": "private, no-store",
                                                                "X-Content-Type-Options": "nosniff"})

    image_routes("photo", "photo")
    image_routes("logo", "logo")

    @app.post("/v1/growth/check")
    def growth_check(body: CheckIn, c: dict = Depends(brand_kit_required)):
        """Runs the guard on content the counsellor edited. Logs which rules applied (never the content)."""
        if body.kind not in guard.KINDS or body.language not in brand.LANGUAGES:
            raise HTTPException(422, {"error": "invalid", "message": "Unknown content kind or language."})
        if len(body.fields) > 20 or sum(len(v) for v in body.fields.values()) > 30000:
            raise HTTPException(422, {"error": "invalid", "message": "That is too much text to check at once."})
        result = guard.check(body.kind, body.fields, sensitive=body.sensitive, hook_family=body.hook_family,
                             language=body.language, brand=c["brand_kit"])
        store.log_guard(c["id"], body.kind, [(f.rule, "blocked") for f in result.blocks] +
                        [(f.rule, "warned") for f in result.warnings], result.rules_version)
        return result.to_json()

    @app.post("/v1/growth/check/dismiss")
    def growth_dismiss(body: DismissIn, c: dict = Depends(brand_kit_required)):
        warn_rules = {r["rule"] for r in guard.rules()["warn"]}
        if body.kind not in guard.KINDS or not body.rules or any(r not in warn_rules for r in body.rules):
            raise HTTPException(422, {"error": "invalid", "message": "Only warnings can be dismissed."})
        store.log_guard(c["id"], body.kind, [(r, "dismissed") for r in body.rules], guard.rules()["version"])
        return {"ok": True}

    # --- topics ---------------------------------------------------------------------------------------------
    def visible() -> list:
        hidden = store.hidden_topics()
        return [t for t in topic_bank.bank().values() if t.id not in hidden]

    def topic_view(t, confirmed: dict, recent: set, mine: dict | None = None) -> dict:
        own = (mine or {}).get(t.id)
        return {**t.view(), "points": own or list(t.points), "original_points": list(t.points),
                "points_edited": bool(own), "confirmed": confirmed.get(t.id) == t.version,
                "used_recently": t.id in recent}

    def recent_ids(cid) -> set:
        from datetime import datetime, timedelta, timezone
        since = datetime.now(timezone.utc) - timedelta(days=topic_bank.REUSE_DAYS)
        return {u["topic_id"] for u in store.uses(cid) if u["used_at"] >= since}

    @app.get("/v1/growth/topics")
    def growth_topics(q: str = "", specialty: str | None = None, pillar: str | None = None,
                      tool_type: str | None = None, language: str | None = None, sensitive: bool | None = None,
                      limit: int = 50, offset: int = 0, c: dict = Depends(brand_kit_required)):
        kit = c["brand_kit"]
        pool = [t for t in visible() if t.specialty_id in (kit.get("specialties") or [])] if not specialty \
            else visible()
        found = topic_bank.search(pool, q=q[:100], specialty=specialty, pillar=pillar, tool_type=tool_type,
                                  language=language, sensitive=sensitive)
        limit, offset = max(1, min(limit, 100)), max(0, offset)
        confirmed, recent, mine = store.confirmations(c["id"]), recent_ids(c["id"]), store.my_points(c["id"])
        return {"total": len(found),
                "topics": [topic_view(t, confirmed, recent, mine) for t in found[offset:offset + limit]],
                "pillars": sorted({t.pillar for t in pool})}

    @app.get("/v1/growth/topics/today")
    def growth_topics_today(c: dict = Depends(brand_kit_required)):
        from .topics import Use
        kit = c["brand_kit"]
        uses = [Use(u["topic_id"], u.get("hook_family"), u["used_at"]) for u in store.uses(c["id"])]
        five = topic_bank.todays_five(visible(), cid=str(c["id"]), specialties=kit.get("specialties") or [],
                                      languages=kit.get("languages") or ["en"], uses=uses,
                                      city_recent=store.city_recent(kit.get("city"), c["id"]))
        confirmed, mine = store.confirmations(c["id"]), store.my_points(c["id"])
        return {"topics": [{**t, "points": mine.get(t["id"]) or t["points"], "original_points": t["points"],
                            "points_edited": t["id"] in mine, "confirmed": confirmed.get(t["id"]) == t["version"]}
                           for t in five]}

    def find(topic_id: str):
        t = topic_bank.bank().get(topic_id)
        if t is None or t.id in store.hidden_topics():
            raise HTTPException(404, {"error": "not_found", "message": "That topic is not available."})
        return t

    @app.get("/v1/growth/topics/{topic_id}")
    def growth_topic(topic_id: str, c: dict = Depends(brand_kit_required)):
        return topic_view(find(topic_id), store.confirmations(c["id"]), recent_ids(c["id"]), store.my_points(c["id"]))

    @app.post("/v1/growth/topics/{topic_id}/confirm")
    def growth_topic_confirm(topic_id: str, body: ConfirmIn, c: dict = Depends(brand_kit_required)):
        t = find(topic_id)
        if t.sensitive and not body.sensitive_ack:
            raise HTTPException(422, {"error": "sensitive_ack_needed",
                                      "message": "This is a sensitive topic: confirm that the crisis line and "
                                                 "safe-messaging rules apply."})
        points = own_points(t, body.points, c["brand_kit"])
        store.confirm_topic(c["id"], t.id, t.version, body.sensitive_ack, points)
        return {"confirmed": True, "topic_id": t.id, "version": t.version, "points": points or list(t.points),
                "points_edited": bool(points)}

    def own_points(t, given: list[str] | None, kit: dict) -> list[str] | None:
        """The counsellor's wording of the 4 points, or None for the bank's. They are responsible for it; it is
        still refused with client details or a claim the content rules don't allow (CLAUDE.md, Growth Studio)."""
        if given is None:
            return None
        pts = [" ".join(str(p).split()) for p in given]
        if len(pts) != 4 or any(not 3 <= len(p) <= topic_bank.POINT_MAX for p in pts):
            raise HTTPException(422, {"error": "invalid", "message": f"Write 4 points, each up to "
                                                                    f"{topic_bank.POINT_MAX} characters."})
        if [p.lower() for p in pts] == [p.lower() for p in t.points]:
            return None
        from . import core
        try:
            core.clean_input(" | ".join(pts))
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts),
                                      "message": "Remove client details (names, numbers and similar) from the points."})
        checked = guard.check("script", {"text": " | ".join(pts)}, sensitive=t.sensitive, brand=kit)
        if checked.block:
            f = checked.blocks[0]
            raise HTTPException(422, {"error": "points_refused", "message": f"{f.message} {f.fix}".strip()})
        return pts

    @app.get("/v1/admin/growth/topics")
    def admin_growth_topics(a: dict = Depends(admin)):
        hidden = store.hidden_topics()
        counts: dict[str, dict] = {}
        for t in topic_bank.bank().values():
            row = counts.setdefault(t.specialty_id, {"topics": 0, "sensitive": 0, "hidden": 0})
            row["topics"] += 1
            row["sensitive"] += t.sensitive
            row["hidden"] += t.id in hidden
        return {"specialties": counts, "hidden": sorted(hidden)}

    @app.put("/v1/admin/growth/topics/{topic_id}/hidden")
    def admin_growth_topic_hidden(topic_id: str, body: HiddenIn, a: dict = Depends(admin)):
        if topic_id not in topic_bank.bank():
            raise HTTPException(404, {"error": "not_found", "message": "No such topic."})
        store.set_topic_hidden(topic_id, body.hidden, a["id"])
        return {"topic_id": topic_id, "hidden": body.hidden}

    @app.get("/v1/admin/growth/usage")
    def admin_growth_usage(days: int = 30, a: dict = Depends(admin)):
        """Growth Studio usage: totals, daily chart, per counsellor, recent failures (counts and est. cost only)."""
        from . import usage
        days = max(1, min(days, 90))
        return usage.summary(*store.usage_rows(days), days=days)

    @app.get("/v1/admin/growth/activity")
    def admin_growth_activity(days: int = 7, a: dict = Depends(admin)):
        """Every script, free guide and video edit: counsellor, kind, AI or own, language, date and time. No text."""
        from . import usage
        days = max(1, min(days, 90))
        return usage.activity(*store.activity_rows(days), days=days)

    @app.get("/v1/admin/growth-settings")
    def growth_settings(a: dict = Depends(admin)):
        from . import core
        return {"enabled": store.enabled(), "versions": core.versions()}

    @app.put("/v1/admin/growth-settings")
    def set_growth_settings(body: SwitchIn, a: dict = Depends(admin)):
        store.set_enabled(body.enabled, a["id"])
        return {"enabled": body.enabled}

    # Demo videos (owner, 28 Dec 2026): the links shown in Account and once after the Brand Kit (app/demo_videos.py).
    @app.get("/v1/admin/demo-videos")
    def admin_demo_videos(a: dict = Depends(admin)):
        from .. import demo_videos
        return {"videos": store.demo_videos(), "keys": {k: {"who": w, "label": l}
                                                         for k, (w, l) in demo_videos.VIDEOS.items()}}

    @app.put("/v1/admin/demo-videos")
    def admin_set_demo_videos(body: dict, a: dict = Depends(admin)):
        from .. import demo_videos
        try:
            videos = demo_videos.clean(body.get("videos") if isinstance(body, dict) else None)
        except demo_videos.VideoError as e:
            raise HTTPException(422, str(e)) from None
        store.set_demo_videos(videos, a["id"])
        return {"videos": videos}

    return brand_kit_required
