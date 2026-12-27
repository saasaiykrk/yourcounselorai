"""
Growth Studio free-guide endpoints (step 6, version 2: 2-page guides). Installed from app/main.py.

  GET  /v1/growth/handouts/options      the types, looks, angles and languages the app can offer
  POST /v1/growth/handouts              make (or remake) the guide for an approved script, in a type, look, angle, language
  GET  /v1/growth/handouts              my guides
  GET  /v1/growth/handouts/{id}         one guide
  PUT  /v1/growth/handouts/{id}/take    the counsellor's own "My take" (required before the PDF; checked like all content)
  PUT  /v1/growth/handouts/{id}/message this guide's own line in the booking box; an empty message = the default
  PUT  /v1/growth/handouts/{id}/look    another look for the same content (no AI call)
  GET  /v1/growth/handouts/{id}/pdf     the PDF, drawn now with the counsellor's current Brand Kit and booking page
"""
import dataclasses
import os
import uuid

from . import core, guard, guide_render, handouts, own_topics, topics as topic_bank


def _iso(t) -> str | None:
    return t.isoformat() if hasattr(t, "isoformat") else (str(t) if t else None)


def view(row: dict, brand: dict | None = None) -> dict:
    score = row.get("score") or {}
    h = row["handout"]
    fmt = h.get("format") or {}
    return {"id": str(row["id"]), "script_id": str(row["script_id"]), "keyword": row["keyword"],
            "language": row["language"], "title": h.get("title", ""), "promise": h.get("subtitle", ""),
            "pages": row.get("pages") or 0, "handout": h,
            "format": {"type": fmt.get("type"), "look": fmt.get("look"), "angle": fmt.get("angle")},
            "my_take": h.get("my_take", ""), "take_confirmed": bool(h.get("take_confirmed")),
            "responsibility_agreed": bool(h.get("responsibility_agreed")), "responsibility": handouts.RESPONSIBILITY,
            "message": h.get("cta_body") if h.get("cta_edited") else ((brand or {}).get("guide_message") or ""),
            "message_edited": bool(h.get("cta_edited")), "references": handouts.sources(h),
            "guard": row.get("guard") or {"block": False, "blocks": [], "warnings": []},
            # When it last changed: the app waits for a new version by this when its connection drops (27 Dec 2026).
            "updated_at": _iso(row.get("updated_at")),
            "score": {"average": core._average(score) if score else None,
                      "pass": core.score_passes(score) if score else False}}


def install(app, store, ai, brand_kit_required, credits=None):
    """`credits`: every AI free-guide PDF is one "guide" charge (1 credit; owner, 26 Dec 2026)."""
    from fastapi import Depends, HTTPException
    from fastapi.responses import Response
    from pydantic import BaseModel

    from .credits import Free, charged
    credits = credits or Free()
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/") or "https://app.yourcounselor.in"

    class HandoutIn(BaseModel):
        script_id: str
        remake: bool = False
        guide_type: str | None = None
        look: str | None = None
        angle: str | None = None
        language: str | None = None

    class TextIn(BaseModel):
        text: str = ""

    class MessageIn(BaseModel):
        message: str

    class LookIn(BaseModel):
        look: str

    def parse(i: str) -> str:
        try:
            return str(uuid.UUID(i))
        except ValueError:
            raise HTTPException(404, {"error": "not_found", "message": "Not found."})

    def mine(c, hid):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        return row

    def topic_of(c, row):
        script = store.get_script(c["id"], row["script_id"])
        if script and script["topic_id"] == "OWN-000":
            return handouts.OwnTopic(script["script"])      # checked as sensitive, like when it was made
        if script and own_topics.is_mine(script):
            return own_topics.topic(script["script"]["own_topic"])
        return topic_bank.bank().get(script["topic_id"]) if script else None

    def keep(row):
        return {k: row[k] for k in ("script_id", "keyword", "language", "score", "guard", "pages", "skill_version",
                                    "rules_version")}

    def checked(c, h, language, sensitive, message=None):
        result = guard.check("handout", handouts.guard_fields(h, brand=c["brand_kit"], sensitive=sensitive,
                                                              language=language, message=message),
                             sensitive=sensitive, language=language, brand=c["brand_kit"])
        store.log_guard(c["id"], "handout", [(f.rule, "blocked") for f in result.blocks] +
                        [(f.rule, "warned") for f in result.warnings], result.rules_version)
        return result

    def render(c, h, language, sensitive):
        fmt = h.get("format") or {}
        img = store.image(c["id"], "photo")
        kit = c["brand_kit"]
        slug = store.booking_slug(c["id"])
        return guide_render.render(
            h, kit, guide_type=fmt.get("type", "cheat_sheet"), look=fmt.get("look", "clean"),
            branding=kit.get("pdf_branding") or "own", language=language,
            booking_url=f"{base}/{slug}" if slug else None, photo=img[0] if img else None,
            photo_type=img[1] if img else None, sensitive=sensitive,
            message=h.get("cta_body") if h.get("cta_edited") else None)

    @app.get("/v1/growth/handouts/options")
    def growth_handout_options(c: dict = Depends(brand_kit_required)):
        return handouts.options()

    @app.post("/v1/growth/handouts")
    def growth_handout_create(body: HandoutIn, c: dict = Depends(brand_kit_required)):
        script = store.get_script(c["id"], parse(body.script_id))
        if not script:
            raise HTTPException(404, {"error": "not_found", "message": "No such script."})
        if script["status"] != "approved":
            raise HTTPException(409, {"error": "script_not_approved", "message": "Approve the script first."})
        own = script["topic_id"] == "OWN-000"
        # Own scripts get guides too (owner, 26 Dec 2026). The PDF says "you commented KEYWORD", so it needs one.
        if own and not script["script"].get("keyword_chosen"):
            raise HTTPException(409, {"error": "keyword_first", "message": "Add a comment keyword to your script first "
                                                                         "(Edit, then Keyword). The guide is sent to "
                                                                         "people who comment it."})
        existing = store.get_handout(c["id"], script_id=script["id"])
        if existing and not body.remake:
            return view(existing, c["brand_kit"])
        if own:
            topic = handouts.OwnTopic(script["script"])
        else:
            # "Your own topic" (owner, 27 Dec 2026): the topic travels with its script.
            topic = (own_topics.topic(script["script"]["own_topic"]) if own_topics.is_mine(script)
                     else topic_bank.bank().get(script["topic_id"]))
            if topic is None:
                raise HTTPException(409, {"error": "topic_gone", "message": "That topic is no longer available."})
            # The guide is built on the script's 4 points (the counsellor's own wording when they edited them).
            titles = tuple(str(p.get("title", "")) for p in script["script"].get("points") or [])
            if len(titles) == 4 and all(titles):
                topic = dataclasses.replace(topic, points=titles)
        old = ((existing or {}).get("handout") or {}).get("format") or {}
        gtype = body.guide_type or old.get("type") or handouts.default_type(topic)
        look = body.look or old.get("look") or "clean"
        angle = (body.angle or old.get("angle") or
                 (own_topics.guide_angle(script["script"]["own_topic"]) if own_topics.is_mine(script) else "howto"))
        # Owner, 27 Dec 2026: the guide comes in the script's language (a Marathi script, a Marathi guide), and English
        # can always be chosen instead. Any other language must be one in their Brand Kit: they approve every guide.
        language = body.language or script["language"]
        if gtype not in guide_render.TYPES or look not in guide_render.LOOKS or angle not in handouts.ANGLES:
            raise HTTPException(422, {"error": "invalid", "message": "Choose a guide type, look and angle from the list."})
        lang = guide_render.LANGUAGES.get(language)
        if not lang:
            raise HTTPException(422, {"error": "invalid", "message": "Choose a language from the list."})
        if not lang["on"]:
            raise HTTPException(422, {"error": "language_not_supported",
                                      "message": guide_render.NOT_YET.format(name=lang["name"])})
        if language not in (script["language"], "en") and language not in (c["brand_kit"].get("languages") or []):
            raise HTTPException(422, {"error": "language_not_in_kit",
                                      "message": f"Add {lang['name']} to your Brand Kit languages first: you approve "
                                                 "every guide, so it has to be a language you read."})
        brand = c["brand_kit"]
        inputs = handouts.generation_inputs(topic, script["script"], language, gtype, angle, brand.get("country"))

        def make(extra: dict | None = None):
            try:
                return ai.produce("guide-engine", "guide-grader", {**inputs, **(extra or {})}, f"guide-{gtype}",
                                  kind="handout", brand=brand, sensitive=topic.sensitive, language=language,
                                  cid=c["id"],
                                  guard_fields=lambda g: handouts.guard_fields(g, brand=brand, sensitive=topic.sensitive,
                                                                               language=language),
                                  extra_check=lambda g: handouts.extra_problems(
                                      g, script["script"], same_language=language == script["language"],
                                      language=language))
            except core.GrowthAIError as e:
                raise HTTPException(502, {"error": "generation_failed", "message": e.message})

        def with_format(g):
            return {**g, "format": {"type": gtype, "look": look, "angle": angle}, "take_confirmed": False}

        # Every free-guide PDF made by AI is a "guide": 1 credit (owner, 26 Dec 2026: an AI script and its guide are
        # 1 + 1), today's free credits first (BYOK Scale: their own key, no credit).
        with charged(credits, c, "guide"):
            gen = make()
            _, pages = render(c, with_format(gen.output), language, topic.sensitive)
            fix = handouts.page_fix(pages)
            if fix:                                   # one shorter retry, then keep the version with fewer pages
                second = make({"previous_output": gen.output, "fix_instructions": [fix]})
                _, pages2 = render(c, with_format(second.output), language, topic.sensitive)
                if pages2 <= pages:
                    gen, pages = second, pages2
            h = with_format(gen.output)
            old_h = (existing or {}).get("handout") or {}
            if old_h.get("cta_edited"):               # a remake keeps the counsellor's own booking line
                h.update(cta_body=old_h["cta_body"], cta_edited=True)
            warnings = (gen.guard or {}).get("warnings") or []
            store.log_guard(c["id"], "handout", [(w["rule"], "warned") for w in warnings], gen.rules_version)
            row = store.save_handout(c["id"], {"script_id": script["id"], "keyword": script["keyword"],
                                               "language": language, "handout": h, "score": gen.score,
                                               "guard": gen.guard, "pages": pages, "skill_version": gen.skill_version,
                                               "rules_version": gen.rules_version})
        return view(row, brand)

    @app.get("/v1/growth/handouts")
    def growth_handouts(c: dict = Depends(brand_kit_required)):
        return {"handouts": [view(r, c["brand_kit"]) for r in store.list_handouts(c["id"])]}

    @app.get("/v1/growth/handouts/{hid}")
    def growth_handout(hid: str, c: dict = Depends(brand_kit_required)):
        return view(mine(c, hid), c["brand_kit"])

    def own_text(text: str, limit: int) -> str:
        t = " ".join(text.split())
        if not 3 <= len(t) <= limit:
            raise HTTPException(422, {"error": "invalid", "message": f"Write 3 to {limit} characters."})
        try:
            core.clean_input(t)
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        return t

    @app.put("/v1/growth/handouts/{hid}/take")
    def growth_handout_take(hid: str, body: TextIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, hid)
        t = topic_of(c, row)
        h = {**row["handout"], "my_take": own_text(body.text, handouts.TAKE_MAX), "take_confirmed": True}
        result = checked(c, h, row["language"], bool(t and t.sensitive),
                         h.get("cta_body") if h.get("cta_edited") else None)
        if result.blocks:
            raise HTTPException(422, {"error": "guard_blocked", "message": result.blocks[0].message})
        return view(store.save_handout(c["id"], {**keep(row), "handout": h, "guard": result.to_json()}), c["brand_kit"])

    @app.put("/v1/growth/handouts/{hid}/agree")
    def growth_handout_agree(hid: str, c: dict = Depends(brand_kit_required)):
        """The counsellor read the guide and takes responsibility for sharing it (handouts.RESPONSIBILITY)."""
        from datetime import datetime, timezone
        row = mine(c, hid)
        h = {**row["handout"], "responsibility_agreed": True,
             "responsibility_agreed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        return view(store.save_handout(c["id"], {**keep(row), "handout": h}), c["brand_kit"])

    @app.put("/v1/growth/handouts/{hid}/message")
    def growth_handout_message(hid: str, body: MessageIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, hid)
        h0 = row["handout"]
        if not body.message.strip():              # back to the default (the Brand Kit line)
            h = {k: v for k, v in h0.items() if k not in ("cta_edited", "cta_body")}
            return view(store.save_handout(c["id"], {**keep(row), "handout": h}), c["brand_kit"])
        msg = own_text(body.message, handouts.MESSAGE_MAX)
        t = topic_of(c, row)
        h = {**h0, "cta_body": msg, "cta_edited": True}
        result = checked(c, h, row["language"], bool(t and t.sensitive), msg)
        if result.blocks:
            raise HTTPException(422, {"error": "guard_blocked", "message": result.blocks[0].message})
        return view(store.save_handout(c["id"], {**keep(row), "handout": h, "guard": result.to_json()}), c["brand_kit"])

    @app.put("/v1/growth/handouts/{hid}/look")
    def growth_handout_look(hid: str, body: LookIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, hid)
        if body.look not in guide_render.LOOKS:
            raise HTTPException(422, {"error": "invalid", "message": "Choose a look from the list."})
        h = {**row["handout"], "format": {**(row["handout"].get("format") or {}), "look": body.look}}
        return view(store.save_handout(c["id"], {**keep(row), "handout": h}), c["brand_kit"])

    @app.get("/v1/growth/handouts/{hid}/pdf")
    def growth_handout_pdf(hid: str, c: dict = Depends(brand_kit_required)):
        row = mine(c, hid)
        h = row["handout"]
        if not h.get("format"):
            raise HTTPException(409, {"error": "old_format", "message": "This guide was made in the old format. "
                                                                         "Tap Make again to get the new one."})
        if (row.get("guard") or {}).get("block"):
            raise HTTPException(409, {"error": "guard_blocked", "message": "Fix the flagged part first."})
        if not h.get("responsibility_agreed"):
            raise HTTPException(409, {"error": "agree_first", "message": handouts.RESPONSIBILITY})
        t = topic_of(c, row)
        try:
            pdf, _ = render(c, h, row["language"], bool(t and t.sensitive))
        except guide_render.LanguageNotAvailable as e:
            raise HTTPException(422, {"error": "language_not_supported", "message": str(e)})
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{row["keyword"]}-free-guide.pdf"',
                                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
