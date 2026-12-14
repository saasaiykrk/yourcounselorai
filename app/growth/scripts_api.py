"""
Growth Studio script endpoints (step 5; growth-studio-kit/phase-1/P1-04). Installed from app/main.py.

  POST /v1/growth/scripts                    write a script for a confirmed topic (AI core: guard + grader loop)
  GET  /v1/growth/scripts                    my scripts, newest first
  GET  /v1/growth/scripts/{id}               one script
  PUT  /v1/growth/scripts/{id}               save my edits (cleaner + guard again; no re-grading)
  POST /v1/growth/scripts/{id}/regenerate    new hooks, a new caption, or a whole new script
  POST /v1/growth/scripts/{id}/approve       approve (guard must pass; keyword unique) → ready to record

Every route needs a complete Brand Kit (brand_kit_required) and Growth Studio switched on.
"""
import dataclasses
import uuid

from . import core, guard, scripts, topics as topic_bank

PARTS = {"hooks": "Write 3 new hook options; keep every other field exactly as in previous_output.",
         "caption": "Write a new caption, pinned comment and DM reply; keep every other field as in previous_output.",
         "all": "Write a fresh script on the same topic, different from previous_output."}


def view(row: dict) -> dict:
    s = row["script"]
    score = row.get("score") or {}
    return {"id": str(row["id"]), "topic_id": row["topic_id"], "status": row["status"],
            "hook_family": row["hook_family"], "language": row["language"], "keyword": row["keyword"],
            "script": s, "guard": row.get("guard") or {"block": False, "blocks": [], "warnings": []},
            "score": {"scores": score.get("scores") or {}, "average": core._average(score) if score else None,
                      "pass": core.score_passes(score) if score else False,
                      "fix_instructions": score.get("fix_instructions") or []},
            "estimated_seconds": scripts.estimate_seconds(s, row["language"]),
            "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else
            str(row["created_at"])}


def install(app, store, ai, brand_kit_required, credits=None):
    """`credits`: app/growth/credits.Billed in the server (a new script or a remake costs one Growth credit, or
    today's free script); Free when not given."""
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel

    from .credits import Free, charged
    credits = credits or Free()

    class ScriptIn(BaseModel):
        topic_id: str
        language: str = "en"
        hook_family: str | None = None
        personal_line: str | None = None
        length_seconds: int = 40

    class EditIn(BaseModel):
        script: dict

    class RegenerateIn(BaseModel):
        part: str = "all"

    def topic_for(c: dict, topic_id: str):
        t = topic_bank.bank().get(topic_id)
        if t is None or t.id in store.hidden_topics():
            raise HTTPException(404, {"error": "not_found", "message": "That topic is not available."})
        if store.confirmations(c["id"]).get(t.id) != t.version:
            raise HTTPException(409, {"error": "topic_not_confirmed",
                                      "message": "Confirm the topic's 4 points first."})
        own = store.my_points(c["id"]).get(t.id)
        return dataclasses.replace(t, points=tuple(own)) if own else t      # the counsellor's own wording

    def mine(c: dict, sid: str) -> dict:
        try:
            uuid.UUID(sid)
        except ValueError:
            raise HTTPException(404, {"error": "not_found", "message": "No such script."})
        row = store.get_script(c["id"], sid)
        if not row:
            raise HTTPException(404, {"error": "not_found", "message": "No such script."})
        return row

    def run(c: dict, t, *, hook_family: str, language: str, length: int, personal_line: str | None,
            extra_inputs: dict | None = None):
        brand = c["brand_kit"]
        taken = store.taken_keywords(c["id"])
        inputs = {**scripts.generation_inputs(t, hook_family=hook_family, language=language, length_seconds=length,
                                              personal_line=personal_line, taken_keywords=taken),
                  **(extra_inputs or {})}
        try:
            gen = ai.produce("script-engine", "script-grader", inputs, "script", kind="script",
                             guard_fields=scripts.guard_fields, brand=brand, sensitive=t.sensitive,
                             hook_family=hook_family, language=language, cid=c["id"],
                             extra_check=lambda s: scripts.extra_problems(s, t, taken, hook_family, language))
        except core.GrowthAIError as e:
            raise HTTPException(502, {"error": "generation_failed", "message": e.message})
        warnings = (gen.guard or {}).get("warnings") or []
        store.log_guard(c["id"], "script", [(w["rule"], "warned") for w in warnings], gen.rules_version)
        return gen

    @app.post("/v1/growth/scripts")
    def growth_script_create(body: ScriptIn, c: dict = Depends(brand_kit_required)):
        t = topic_for(c, body.topic_id)
        kit = c["brand_kit"]
        if body.language not in t.languages or body.language not in (kit.get("languages") or []):
            raise HTTPException(422, {"error": "invalid", "message": "Choose one of the languages in your Brand Kit."})
        hook = body.hook_family or t.hook_families[0]
        if hook not in t.hook_families:
            raise HTTPException(422, {"error": "invalid", "message": "That hook style isn't used for this topic."})
        if not scripts.LENGTHS[0] <= body.length_seconds <= scripts.LENGTHS[1]:
            raise HTTPException(422, {"error": "invalid", "message": "Length: 30 to 50 seconds."})
        if store.scripts_today(c["id"]) >= scripts.DAILY_LIMIT:
            raise HTTPException(429, {"error": "too_many", "message": "That's today's limit of new scripts. "
                                                                      "Try again tomorrow."})
        try:
            line = core.clean_input((body.personal_line or "")[:300])
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        with charged(credits, c):
            gen = run(c, t, hook_family=hook, language=body.language, length=body.length_seconds, personal_line=line)
            row = store.create_script(c["id"], {"topic_id": t.id, "topic_version": t.version, "hook_family": hook,
                                                "language": body.language, "keyword": gen.output["keyword"],
                                                "script": gen.output, "score": gen.score, "guard": gen.guard,
                                                "skill_version": gen.skill_version, "rules_version": gen.rules_version})
        return view(row)

    @app.get("/v1/growth/scripts")
    def growth_scripts(c: dict = Depends(brand_kit_required)):
        return {"scripts": [view(r) for r in store.list_scripts(c["id"])]}

    @app.get("/v1/growth/scripts/{sid}")
    def growth_script(sid: str, c: dict = Depends(brand_kit_required)):
        return view(mine(c, sid))

    @app.put("/v1/growth/scripts/{sid}")
    def growth_script_edit(sid: str, body: EditIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if row["status"] == "approved":
            raise HTTPException(409, {"error": "approved", "message": "This script is approved; write a new one "
                                                                    "to change it."})
        new = scripts.apply_edits(row["script"], body.script)
        problems = core.validate(new, core.schema("script"))
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": "Some parts are too long or empty.",
                                      "problems": problems[:5]})
        try:
            core.clean_input(scripts.edited_text(new))
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        t = topic_bank.bank().get(row["topic_id"])
        checked = guard.check("script", scripts.guard_fields(new), sensitive=bool(t and t.sensitive),
                              hook_family=row["hook_family"], language=row["language"], brand=c["brand_kit"])
        store.log_guard(c["id"], "script", [(f.rule, "blocked") for f in checked.blocks] +
                        [(f.rule, "warned") for f in checked.warnings], checked.rules_version)
        return view(store.update_script(c["id"], sid, {"script": new, "guard": checked.to_json()}))

    @app.post("/v1/growth/scripts/{sid}/regenerate")
    def growth_script_regenerate(sid: str, body: RegenerateIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if body.part not in PARTS or row["status"] == "approved":
            raise HTTPException(422, {"error": "invalid", "message": "That can't be rewritten."})
        if store.scripts_today(c["id"]) >= scripts.DAILY_LIMIT:
            raise HTTPException(429, {"error": "too_many", "message": "That's today's limit. Try again tomorrow."})
        t = topic_for(c, row["topic_id"])
        with charged(credits, c):
            gen = run(c, t, hook_family=row["hook_family"], language=row["language"],
                      length=max(scripts.LENGTHS[0], min(scripts.LENGTHS[1],
                                                         scripts.estimate_seconds(row["script"], row["language"]))),
                      personal_line=None, extra_inputs={"previous_output": row["script"], "rewrite": PARTS[body.part]})
            new = store.create_script(c["id"], {"topic_id": t.id, "topic_version": t.version,
                                                "hook_family": row["hook_family"], "language": row["language"],
                                                "keyword": gen.output["keyword"], "script": gen.output,
                                                "score": gen.score, "guard": gen.guard,
                                                "skill_version": gen.skill_version, "rules_version": gen.rules_version})
        return view(new)

    @app.post("/v1/growth/scripts/{sid}/approve")
    def growth_script_approve(sid: str, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if row["status"] == "approved":
            return view(row)
        t = topic_bank.bank().get(row["topic_id"])
        checked = guard.check("script", scripts.guard_fields(row["script"]), sensitive=bool(t and t.sensitive),
                              hook_family=row["hook_family"], language=row["language"], brand=c["brand_kit"])
        if checked.block:
            store.update_script(c["id"], sid, {"guard": checked.to_json()})
            raise HTTPException(409, {"error": "blocked", "message": "Fix the highlighted problems first.",
                                      "guard": checked.to_json()})
        if row["keyword"] in store.taken_keywords(c["id"]):
            raise HTTPException(409, {"error": "keyword_taken",
                                      "message": f"You already used the keyword {row['keyword']}. Rewrite the "
                                                 "caption to get a new one."})
        approved = store.update_script(c["id"], sid, {"status": "approved", "guard": checked.to_json()})
        store.record_use(c["id"], row["topic_id"], row["hook_family"], c["brand_kit"].get("city"))
        return view(approved)
