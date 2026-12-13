"""
Growth Studio free-guide endpoints (step 6; growth-studio-kit/phase-1/P1-06). Installed from app/main.py.

  POST /v1/growth/handouts            make (or remake) the free guide for an approved script
  GET  /v1/growth/handouts            my guides
  GET  /v1/growth/handouts/{id}       one guide (its content, score, guard, pages)
  GET  /v1/growth/handouts/{id}/pdf   the PDF, rendered now with the current Brand Kit design
"""
import uuid

from . import core, handout_pdf, handouts, topics as topic_bank


def view(row: dict) -> dict:
    score = row.get("score") or {}
    h = row["handout"]
    return {"id": str(row["id"]), "script_id": str(row["script_id"]), "keyword": row["keyword"],
            "language": row["language"], "title": h.get("title", ""), "promise": h.get("promise", ""),
            "pages": row.get("pages") or 0, "handout": h,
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

    def parse(i: str) -> str:
        try:
            return str(uuid.UUID(i))
        except ValueError:
            raise HTTPException(404, {"error": "not_found", "message": "Not found."})

    def photo_of(c):
        img = store.image(c["id"], "photo")
        return img[0] if img else None

    @app.post("/v1/growth/handouts")
    def growth_handout_create(body: HandoutIn, c: dict = Depends(brand_kit_required)):
        script = store.get_script(c["id"], parse(body.script_id))
        if not script:
            raise HTTPException(404, {"error": "not_found", "message": "No such script."})
        if script["status"] != "approved":
            raise HTTPException(409, {"error": "script_not_approved", "message": "Approve the script first."})
        existing = store.get_handout(c["id"], script_id=script["id"])
        if existing and not body.remake:
            return view(existing)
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

        gen = make()
        _, pages = handout_pdf.render(gen.output, brand, photo=photo_of(c), language=language, sensitive=topic.sensitive)
        fix = handouts.page_fix(pages)
        if fix:                                   # one compact (or fuller) retry, then accept (kit P1-06)
            second = make({"previous_output": gen.output, "fix_instructions": [fix]})
            _, pages2 = handout_pdf.render(second.output, brand, photo=photo_of(c), language=language,
                                           sensitive=topic.sensitive)
            if abs(pages2 - 2.5) <= abs(pages - 2.5):
                gen, pages = second, pages2
        warnings = (gen.guard or {}).get("warnings") or []
        store.log_guard(c["id"], "handout", [(w["rule"], "warned") for w in warnings], gen.rules_version)
        row = store.save_handout(c["id"], {"script_id": script["id"], "keyword": script["keyword"],
                                           "language": language, "handout": gen.output, "score": gen.score,
                                           "guard": gen.guard, "pages": pages, "skill_version": gen.skill_version,
                                           "rules_version": gen.rules_version})
        return view(row)

    @app.get("/v1/growth/handouts")
    def growth_handouts(c: dict = Depends(brand_kit_required)):
        return {"handouts": [view(r) for r in store.list_handouts(c["id"])]}

    @app.get("/v1/growth/handouts/{hid}")
    def growth_handout(hid: str, c: dict = Depends(brand_kit_required)):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        return view(row)

    @app.get("/v1/growth/handouts/{hid}/pdf")
    def growth_handout_pdf(hid: str, c: dict = Depends(brand_kit_required)):
        row = store.get_handout(c["id"], hid=parse(hid))
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such guide."})
        script = store.get_script(c["id"], row["script_id"])
        topic = topic_bank.bank().get(script["topic_id"]) if script else None
        pdf, _ = handout_pdf.render(row["handout"], c["brand_kit"], photo=photo_of(c), language=row["language"],
                                    sensitive=bool(topic and topic.sensitive))
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{row["keyword"]}-free-guide.pdf"',
                                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
