"""
Growth Studio free-guide endpoints (step 6; growth-studio-kit/phase-1/P1-06). Installed from app/main.py.

  POST /v1/growth/handouts            make (or remake) the free guide for an approved script
  GET  /v1/growth/handouts            my guides
  GET  /v1/growth/handouts/{id}       one guide (its content, score, guard, pages)
  PUT  /v1/growth/handouts/{id}/message   the counsellor's own message for this guide (checked like all content);
                                          an empty message goes back to the default
  GET  /v1/growth/handouts/{id}/pdf   the PDF, rendered now with the counsellor's current details
"""
import uuid

from . import core, guard, handout_pdf, handouts, topics as topic_bank

MESSAGE_MAX = 220             # the next-step message (handout.schema.json cta_body)


def view(row: dict, brand: dict | None = None) -> dict:
    score = row.get("score") or {}
    h = row["handout"]
    return {"id": str(row["id"]), "script_id": str(row["script_id"]), "keyword": row["keyword"],
            "language": row["language"], "title": h.get("title", ""), "promise": h.get("promise", ""),
            "pages": row.get("pages") or 0, "handout": h,
            "message": handout_pdf.message(h, brand), "message_edited": bool(h.get("cta_edited")),
            "guard": row.get("guard") or {"block": False, "blocks": [], "warnings": []},
            "score": {"average": core._average(score) if score else None,
                      "pass": core.score_passes(score) if score else False}}


def install(app, store, ai, brand_kit_required):
    from fastapi import Depends, HTTPException
    from fastapi.responses import Response
    from pydantic import BaseModel

    class HandoutIn(BaseModel):
        script_id: str
        remake: bool = False

    class MessageIn(BaseModel):
        message: str

    def parse(i: str) -> str:
        try:
            return str(uuid.UUID(i))
        except ValueError:
            raise HTTPException(404, {"error": "not_found", "message": "Not found."})

    def photo_of(c):
        img = store.image(c["id"], "photo")
        return img[0] if img else None

    def series(cid, hid=None) -> tuple[int, list[dict]]:
        """The guide's issue number (Nº, in the order the counsellor made them) and up to 3 of their other guides
        for "Collect next". hid=None: a new guide."""
        rows = sorted(store.list_handouts(cid), key=lambda r: r["created_at"])
        ids = [str(r["id"]) for r in rows]
        number = ids.index(hid) + 1 if hid in ids else len(rows) + 1
        others = [{"number": i + 1, "title": r["handout"].get("title", ""), "promise": r["handout"].get("promise", "")}
                  for i, r in enumerate(rows) if str(r["id"]) != hid]
        return number, others[::-1][:3]

    def render(c, h, language, sensitive, hid=None):
        number, others = series(c["id"], hid)
        return handout_pdf.render(h, c["brand_kit"], photo=photo_of(c), language=language, sensitive=sensitive,
                                  number=number, others=others)

    @app.post("/v1/growth/handouts")
    def growth_handout_create(body: HandoutIn, c: dict = Depends(brand_kit_required)):
        script = store.get_script(c["id"], parse(body.script_id))
        if not script:
            raise HTTPException(404, {"error": "not_found", "message": "No such script."})
        if script["status"] != "approved":
            raise HTTPException(409, {"error": "script_not_approved", "message": "Approve the script first."})
        existing = store.get_handout(c["id"], script_id=script["id"])
        if existing and not body.remake:
            return view(existing, c["brand_kit"])
        language = script["language"]
        if language not in handout_pdf.LANGUAGES:
            raise HTTPException(422, {"error": "language_not_supported",
                                      "message": "Free guides in Hindi script come in a later update. Write the "
                                                 "script in English or Hinglish to get a guide."})
        topic = topic_bank.bank().get(script["topic_id"])
        if topic is None:
            raise HTTPException(409, {"error": "topic_gone", "message": "That topic is no longer available."})
        brand = c["brand_kit"]
        inputs = handouts.generation_inputs(topic, script["script"], language)

        def make(extra: dict | None = None):
            try:
                return ai.produce("handout-engine", "handout-grader", {**inputs, **(extra or {})}, "handout",
                                  kind="handout", brand=brand, sensitive=topic.sensitive, language=language,
                                  cid=c["id"],
                                  guard_fields=lambda h: handouts.guard_fields(h, brand=brand, sensitive=topic.sensitive,
                                                                               language=language),
                                  extra_check=lambda h: handouts.extra_problems(h, script["script"]))
            except core.GrowthAIError as e:
                raise HTTPException(502, {"error": "generation_failed", "message": e.message})

        hid = str(existing["id"]) if existing else None
        gen = make()
        _, pages = render(c, gen.output, language, topic.sensitive, hid)
        fix = handouts.page_fix(pages)
        if fix:                                   # one shorter retry, then keep the version with fewer pages
            second = make({"previous_output": gen.output, "fix_instructions": [fix]})
            _, pages2 = render(c, second.output, language, topic.sensitive, hid)
            if pages2 <= pages:
                gen, pages = second, pages2
        if existing and (existing["handout"] or {}).get("cta_edited"):
            # a remake keeps the counsellor's own message (it was checked when they saved it)
            gen.output = {**gen.output, "cta_draft": gen.output["cta_body"], "cta_body": existing["handout"]["cta_body"],
                          "cta_edited": True}
        warnings = (gen.guard or {}).get("warnings") or []
        store.log_guard(c["id"], "handout", [(w["rule"], "warned") for w in warnings], gen.rules_version)
        row = store.save_handout(c["id"], {"script_id": script["id"], "keyword": script["keyword"],
                                           "language": language, "handout": gen.output, "score": gen.score,
                                           "guard": gen.guard, "pages": pages, "skill_version": gen.skill_version,
                                           "rules_version": gen.rules_version})
        return view(row, c["brand_kit"])

    @app.get("/v1/growth/handouts")
    def growth_handouts(c: dict = Depends(brand_kit_required)):
        return {"handouts": [view(r, c["brand_kit"]) for r in store.list_handouts(c["id"])]}

    @app.get("/v1/growth/handouts/{hid}")
    def growth_handout(hid: str, c: dict = Depends(brand_kit_required)):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        return view(row, c["brand_kit"])

    @app.put("/v1/growth/handouts/{hid}/message")
    def growth_handout_message(hid: str, body: MessageIn, c: dict = Depends(brand_kit_required)):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        msg = " ".join(body.message.split())
        h0 = row["handout"]
        keep = {k: row[k] for k in ("script_id", "keyword", "language", "score", "guard", "pages", "skill_version",
                                    "rules_version")}
        if not msg:                               # back to the default (Brand Kit message, else the AI's draft)
            h = {k: v for k, v in h0.items() if k not in ("cta_edited", "cta_draft")}
            h["cta_body"] = h0.get("cta_draft") or h0["cta_body"]
            return view(store.save_handout(c["id"], {**keep, "handout": h}), c["brand_kit"])
        if not 3 <= len(msg) <= MESSAGE_MAX:
            raise HTTPException(422, {"error": "invalid", "message": f"Write 3 to {MESSAGE_MAX} characters."})
        try:
            core.clean_input(msg)
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        script = store.get_script(c["id"], row["script_id"])
        topic = topic_bank.bank().get(script["topic_id"]) if script else None
        sensitive = bool(topic and topic.sensitive)
        h = {**h0, "cta_body": msg, "cta_edited": True, "cta_draft": h0.get("cta_draft") or h0["cta_body"]}
        checked = guard.check("handout", handouts.guard_fields(h, brand=c["brand_kit"], sensitive=sensitive,
                                                              language=row["language"]),
                              sensitive=sensitive, language=row["language"], brand=c["brand_kit"])
        store.log_guard(c["id"], "handout", [(f.rule, "blocked") for f in checked.blocks] +
                        [(f.rule, "warned") for f in checked.warnings], checked.rules_version)
        if checked.blocks:
            raise HTTPException(422, {"error": "guard_blocked", "message": checked.blocks[0].message})
        saved = store.save_handout(c["id"], {**keep, "handout": h, "guard": checked.to_json()})
        return view(saved, c["brand_kit"])

    @app.get("/v1/growth/handouts/{hid}/pdf")
    def growth_handout_pdf(hid: str, c: dict = Depends(brand_kit_required)):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        script = store.get_script(c["id"], row["script_id"])
        topic = topic_bank.bank().get(script["topic_id"]) if script else None
        pdf, _ = render(c, row["handout"], row["language"], bool(topic and topic.sensitive), str(row["id"]))
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{row["keyword"]}-free-guide.pdf"',
                                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
