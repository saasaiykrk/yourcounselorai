"""
Growth Studio script endpoints (step 5; growth-studio-kit/phase-1/P1-04). Installed from app/main.py.

  POST /v1/growth/scripts                    write a script for a confirmed topic (AI core: guard + grader loop)
  GET  /v1/growth/scripts                    my scripts, newest first
  GET  /v1/growth/scripts/{id}               one script
  PUT  /v1/growth/scripts/{id}               save my edits (cleaner + guard again; no re-grading)
  POST /v1/growth/scripts/{id}/regenerate    new hooks, a new caption, or a whole new script
  POST /v1/growth/scripts/{id}/approve       approve (guard must pass; keyword unique) → ready to record
  PUT  /v1/growth/scripts/{id}/keyword       my own script's comment keyword, also after approval (until its guide)
  PUT  /v1/growth/scripts/{id}/post-texts    my own script's caption, pinned comment and keyword reply (any time)
  POST /v1/growth/scripts/own                paste my own script, or save changes to my own draft (free)
  POST /v1/growth/scripts/own/suggest        AI writes the caption, pinned comment, DM reply and keyword (1 credit)
  GET  /v1/growth/own-topic/options          "Your own topic": the kinds and styles (and which come with a guide)
  POST /v1/growth/own-topic/points           "Your own topic": AI suggests a title and 4 points (free; the AI gate
                                             counts it). Then POST /v1/growth/scripts with own_topic (1 credit).

My own scripts (owner, 24 December 2026): the Ethics Guard runs and only warns, never blocks; the identifier
cleaner still refuses client details.

Every route needs a complete Brand Kit (brand_kit_required) and Growth Studio switched on.
"""
import dataclasses
import uuid

from . import core, guard, languages, own_topics, scripts, topics as topic_bank

PARTS = {"hooks": "Write 3 new hook options; keep every other field exactly as in previous_output.",
         "caption": "Write a new caption, pinned comment and DM reply; keep every other field as in previous_output.",
         "all": "Write a fresh script on the same topic, different from previous_output."}


def view(row: dict) -> dict:
    s = row["script"]
    score = row.get("score") or {}
    keyword = row["keyword"]
    if scripts.is_own(row) and not s.get("keyword_chosen"):
        keyword, s = "", {**s, "keyword": ""}             # a hidden placeholder: the counsellor chose no keyword
    return {"id": str(row["id"]), "topic_id": row["topic_id"], "status": row["status"], "own": scripts.is_own(row),
            "hook_family": row["hook_family"], "language": row["language"], "keyword": keyword,
            "script": s, "guard": row.get("guard") or {"block": False, "blocks": [], "warnings": []},
            "score": {"scores": score.get("scores") or {}, "average": core._average(score) if score else None,
                      "pass": core.score_passes(score) if score else False,
                      "fix_instructions": score.get("fix_instructions") or []},
            "estimated_seconds": scripts.estimate_seconds(s, row["language"]),
            "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else
            str(row["created_at"])}


OWN_LOCKED = ("Pasting your own script and downloading your recorded videos are in Scale and BYOK Scale, or open "
              "while you have credits. Buy credits or choose a plan to use them.")


def install(app, store, ai, brand_kit_required, credits=None):
    """`credits`: app/growth/credits.Billed in the server (a new script or a remake costs one Growth credit, or
    today's free script); Free when not given."""
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel

    from .credits import Free, can_write, charged, gated_free
    credits = credits or Free()

    class OwnTopicIn(BaseModel):
        title: str
        kind: str
        style: str
        facts: str = ""
        view: str = ""
        language: str = "en"

    class OwnTopicConfirmed(OwnTopicIn):
        points: list[str]
        sensitive: bool = False
        sensitive_ack: bool = False
        audience: str = ""
        pain: str = ""
        tool_type: str = ""
        keyword_suggestion: str = ""

    class ScriptIn(BaseModel):
        topic_id: str | None = None
        own_topic: OwnTopicConfirmed | None = None      # "Your own topic" instead of a bank topic
        language: str = "en"
        hook_family: str | None = None
        personal_line: str | None = None
        length_seconds: int = 40

    class EditIn(BaseModel):
        script: dict

    class RegenerateIn(BaseModel):
        part: str = "all"

    class OwnIn(BaseModel):
        id: str | None = None             # a draft of my own to change; none = a new one
        title: str
        text: str
        caption: str = ""
        keyword: str = ""
        pinned_comment: str = ""
        dm_reply: str = ""
        language: str | None = None

    class SuggestIn(BaseModel):
        title: str
        text: str
        language: str | None = None

    def warn_only(checked) -> dict:
        """The Ethics Guard's answer for my own words: every finding is a warning; nothing blocks."""
        j = checked.to_json()
        return {**j, "block": False, "blocks": [], "warnings": j["blocks"] + j["warnings"]}

    def own_guard(c: dict, s: dict) -> dict:
        checked = guard.check("script", scripts.guard_fields(s), sensitive=False, hook_family=None,
                              language=s["language"], brand=c["brand_kit"])
        out = warn_only(checked)
        store.log_guard(c["id"], "script", [(w["rule"], "warned") for w in out["warnings"]], checked.rules_version)
        return out

    def no_identifiers(*texts: str) -> None:
        try:
            core.clean_input("\n".join(t for t in texts if t))
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})

    def topic_for(c: dict, topic_id: str):
        t = topic_bank.bank().get(topic_id)
        if t is None or t.id in store.hidden_topics():
            raise HTTPException(404, {"error": "not_found", "message": "That topic is not available."})
        if store.confirmations(c["id"]).get(t.id) != t.version:
            raise HTTPException(409, {"error": "topic_not_confirmed",
                                      "message": "Confirm the topic's 4 points first."})
        own = store.my_points(c["id"]).get(t.id)
        return dataclasses.replace(t, points=tuple(own)) if own else t      # the counsellor's own wording

    def row_topic(row: dict):
        """The topic a stored script was written from: its own topic (carried in the script) or the bank's."""
        if own_topics.is_mine(row):
            return own_topics.topic(row["script"]["own_topic"])
        return topic_bank.bank().get(row["topic_id"])

    def own_topic_checked(c: dict, o) -> dict:
        """The counsellor's confirmed own topic, ready to store, or the HTTP error to show."""
        problems = own_topics.request_problems(o.title, o.kind, o.style, o.facts, o.view)
        points = [str(p) for p in o.points]
        problems += own_topics.points_problems(points)
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": problems[0], "problems": problems})
        no_identifiers(o.title, o.facts, o.view, *points, o.audience, o.pain)
        sensitive = o.sensitive or own_topics.looks_sensitive(o.title, o.facts, o.view, *points)
        if sensitive and not o.sensitive_ack:
            raise HTTPException(409, {"error": "sensitive_ack_required", "sensitive": True,
                                      "message": "This topic is sensitive. Confirm once more: the crisis line and "
                                                 "safe-messaging rules apply."})
        style, _ = own_topics.style_for(o.kind, o.style, sensitive)
        return own_topics.stored(title=o.title, kind=o.kind, style=style, facts=o.facts, view=o.view, points=points,
                                 sensitive=sensitive, audience=o.audience, pain=o.pain, tool_type=o.tool_type,
                                 keyword_suggestion=o.keyword_suggestion)

    @app.get("/v1/growth/own-topic/options")
    def growth_own_topic_options(c: dict = Depends(brand_kit_required)):
        return own_topics.options()

    @app.post("/v1/growth/own-topic/points")
    def growth_own_topic_points(body: OwnTopicIn, c: dict = Depends(brand_kit_required)):
        problems = own_topics.request_problems(body.title, body.kind, body.style, body.facts, body.view)
        if body.language not in languages.ALL:
            problems.append("Choose one of the languages in the list.")
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": problems[0], "problems": problems})
        no_identifiers(body.title, body.facts, body.view)
        status = credits.status(c)
        if not can_write(status):
            raise HTTPException(402, {"error": "payment_required", "message": status.get("message") or
                                      "Buy credits or choose a plan to write scripts."})
        if store.scripts_today(c["id"]) >= scripts.DAILY_LIMIT:
            raise HTTPException(429, {"error": "too_many", "message": "That's today's limit of new scripts. "
                                                                      "Try again tomorrow."})
        with gated_free(credits, c):
            try:
                out = ai.generate("own-topic", own_topics.suggest_inputs(
                    body.title, body.kind, body.style, body.facts, body.view, body.language,
                    list(c["brand_kit"].get("specialties") or [])), "own-topic", brand=c["brand_kit"], cid=c["id"])
            except core.GrowthAIError as e:
                raise HTTPException(502, {"error": "generation_failed", "message": e.message})
        sensitive = bool(out["sensitive"]) or own_topics.looks_sensitive(body.title, body.facts, body.view,
                                                                         *out["points"])
        style, note = own_topics.style_for(body.kind, body.style, sensitive)
        return {"title": out["title"], "kind": body.kind, "style": style, "style_note": note,
                "guide": own_topics.styles()[style]["guide"], "points": out["points"], "sensitive": sensitive,
                "hook_families": list(own_topics.hook_families(style, sensitive)),
                "audience": out["audience"], "pain": out["pain"], "tool_type": out["tool_type"],
                "keyword_suggestion": out["keyword_suggestion"], "facts": body.facts.strip(),
                "view": body.view.strip(), "language": body.language}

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
            extra_inputs: dict | None = None, own: dict | None = None):
        brand = c["brand_kit"]
        if own is not None:
            extra_inputs = {**own_topics.engine_inputs(own), **(extra_inputs or {})}
        taken = store.taken_keywords(c["id"])
        inputs = {**scripts.generation_inputs(t, hook_family=hook_family, language=language, length_seconds=length,
                                              personal_line=personal_line, taken_keywords=taken,
                                              country=brand.get("country")),
                  **(extra_inputs or {})}
        try:
            gen = ai.produce("script-engine", "script-grader", inputs, "script", kind="script",
                             guard_fields=scripts.guard_fields, brand=brand, sensitive=t.sensitive,
                             hook_family=hook_family, language=language, cid=c["id"],
                             extra_check=lambda s: scripts.extra_problems(s, t, taken, hook_family, language))
        except core.GrowthAIError as e:
            raise HTTPException(502, {"error": "generation_failed", "message": e.message})
        gen.output = scripts.speakable(gen.output)       # owner, 25 Dec 2026: no dashes left to read aloud
        if own is not None:
            gen.output["own_topic"] = own                # the topic travels with its script
        warnings = (gen.guard or {}).get("warnings") or []
        store.log_guard(c["id"], "script", [(w["rule"], "warned") for w in warnings], gen.rules_version)
        return gen

    @app.post("/v1/growth/scripts")
    def growth_script_create(body: ScriptIn, c: dict = Depends(brand_kit_required)):
        own = None
        if body.own_topic is not None:
            own = own_topic_checked(c, body.own_topic)
            t = own_topics.topic(own)
        elif body.topic_id:
            t = topic_for(c, body.topic_id)
        else:
            raise HTTPException(422, {"error": "invalid", "message": "Choose a topic or type your own."})
        # Owner, 25 Dec 2026: the Brand Kit language is only the default; any language of the topic can be chosen.
        if not topic_bank.writable(t, body.language):
            raise HTTPException(422, {"error": "invalid", "message": "Choose one of the languages in the list."})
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
            gen = run(c, t, hook_family=hook, language=body.language, length=body.length_seconds, personal_line=line,
                      own=own)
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

    @app.get("/v1/growth/scripts/{sid}/edit-plan")
    def growth_script_edit_plan(sid: str, c: dict = Depends(brand_kit_required)):
        """An optional edit list for AI Reel Studio, made by plain code from the script as it is (no AI, no tokens,
        the script unchanged). The counsellor chooses whether to use it."""
        from video.reel.editlist import from_growth_script
        return {"edit_list": from_growth_script(mine(c, sid)["script"])}

    @app.put("/v1/growth/scripts/{sid}")
    def growth_script_edit(sid: str, body: EditIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if row["status"] == "approved":
            raise HTTPException(409, {"error": "approved", "message": "This script is approved; write a new one "
                                                                    "to change it."})
        if scripts.is_own(row):
            raise HTTPException(422, {"error": "invalid", "message": "Change your own script by pasting it again."})
        new = scripts.apply_edits(row["script"], body.script)
        edited_extra = languages.is_extra(row["language"]) and scripts.spoken_changed(row["script"], new)
        if edited_extra:            # the English meaning no longer matches the counsellor's words
            new.pop("meaning_en", None)
        problems = core.validate(new, core.schema("script"))
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": "Some parts are too long or empty.",
                                      "problems": problems[:5]})
        try:
            core.clean_input(scripts.edited_text(new))
        except core.IdentifiersInInput as e:
            raise HTTPException(422, {"error": "identifiers_detected", "types": sorted(e.counts)})
        t = row_topic(row)
        checked = guard.check("script", scripts.guard_fields(new), sensitive=bool(t and t.sensitive),
                              hook_family=row["hook_family"], language=row["language"], brand=c["brand_kit"])
        if edited_extra or (languages.is_extra(row["language"]) and not row["script"].get("meaning_en")):
            checked.warnings.append(guard.Finding(
                "language.unchecked", "warn", "spoken",
                f"Your edits in {languages.NAMES[row['language']]} can't be checked automatically.",
                "Read it once more: no client details, no promises or cure claims, no diagnosis."))
        store.log_guard(c["id"], "script", [(f.rule, "blocked") for f in checked.blocks] +
                        [(f.rule, "warned") for f in checked.warnings], checked.rules_version)
        return view(store.update_script(c["id"], sid, {"script": new, "guard": checked.to_json()}))

    @app.post("/v1/growth/scripts/{sid}/regenerate")
    def growth_script_regenerate(sid: str, body: RegenerateIn, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if body.part not in PARTS or row["status"] == "approved" or scripts.is_own(row):
            raise HTTPException(422, {"error": "invalid", "message": "That can't be rewritten."})
        if store.scripts_today(c["id"]) >= scripts.DAILY_LIMIT:
            raise HTTPException(429, {"error": "too_many", "message": "That's today's limit. Try again tomorrow."})
        own = row["script"].get("own_topic") if own_topics.is_mine(row) else None
        t = own_topics.topic(own) if own is not None else topic_for(c, row["topic_id"])
        with charged(credits, c, "remake"):
            gen = run(c, t, own=own, hook_family=row["hook_family"], language=row["language"],
                      length=max(scripts.LENGTHS[0], min(scripts.LENGTHS[1],
                                                         scripts.estimate_seconds(row["script"], row["language"]))),
                      personal_line=None, extra_inputs={"previous_output": row["script"], "rewrite": PARTS[body.part]})
            new = store.create_script(c["id"], {"topic_id": t.id, "topic_version": t.version,
                                                "hook_family": row["hook_family"], "language": row["language"],
                                                "keyword": gen.output["keyword"], "script": gen.output,
                                                "score": gen.score, "guard": gen.guard,
                                                "skill_version": gen.skill_version, "rules_version": gen.rules_version})
        return view(new)

    class KeywordIn(BaseModel):
        keyword: str

    @app.put("/v1/growth/scripts/{sid}/keyword")
    def growth_script_keyword(sid: str, body: KeywordIn, c: dict = Depends(brand_kit_required)):
        """The comment keyword of my own script, also after approval (owner, 26 Dec 2026): a free guide needs one
        ("you commented CALM"). Only the keyword changes, never the words. Not once its guide exists: the guide
        carries the keyword."""
        row = mine(c, sid)
        if not scripts.is_own(row):
            raise HTTPException(422, {"error": "invalid", "message": "An AI script's keyword comes with the script."})
        k = body.keyword.strip().upper()
        if not k or scripts.own_problems("x", "x", "", k, "", ""):
            raise HTTPException(422, {"error": "invalid", "message": "The keyword is one word of 3 to 10 letters "
                                                                     "(A to Z), e.g. CALM."})
        if store.get_handout(c["id"], script_id=row["id"]):
            raise HTTPException(409, {"error": "has_guide", "message": "This script already has its free guide, "
                                                                       "which carries the keyword."})
        if k != row["keyword"] and k in store.taken_keywords(c["id"]):
            raise HTTPException(409, {"error": "keyword_taken",
                                      "message": f"You already used the keyword {k}. Choose another one."})
        new = {**row["script"], "keyword": k, "keyword_chosen": True}
        return view(store.update_script(c["id"], row["id"], {"script": new, "keyword": k}))

    class PostTextsIn(BaseModel):
        caption: str = ""
        pinned_comment: str = ""
        dm_reply: str = ""

    @app.put("/v1/growth/scripts/{sid}/post-texts")
    def growth_script_post_texts(sid: str, body: PostTextsIn, c: dict = Depends(brand_kit_required)):
        """My own script's post texts (caption, pinned comment, keyword reply), also after approval (owner,
        26 Dec 2026): they go with the shared video and guide. Free; the spoken words never change. The Ethics
        Guard only warns; the cleaner refuses client details."""
        row = mine(c, sid)
        if not scripts.is_own(row):
            raise HTTPException(422, {"error": "invalid", "message": "An AI script's texts are changed in the script."})
        problems = scripts.own_problems("x", "x", body.caption, "", body.pinned_comment, body.dm_reply)
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": problems[0], "problems": problems})
        no_identifiers(body.caption, body.pinned_comment, body.dm_reply)
        first, _, rest = body.caption.strip().partition("\n")
        new = {**row["script"], "caption": {"first_line": first.strip(), "body": rest.strip(), "hashtags": []},
               "pinned_comment": body.pinned_comment.strip(), "dm_reply": body.dm_reply.strip()}
        return view(store.update_script(c["id"], row["id"], {"script": new, "guard": own_guard(c, new)}))

    @app.post("/v1/growth/scripts/{sid}/approve")
    def growth_script_approve(sid: str, c: dict = Depends(brand_kit_required)):
        row = mine(c, sid)
        if row["status"] == "approved":
            return view(row)
        if scripts.is_own(row):
            s = row["script"]
            if s.get("keyword_chosen") and row["keyword"] in store.taken_keywords(c["id"]):
                raise HTTPException(409, {"error": "keyword_taken",
                                          "message": f"You already used the keyword {row['keyword']}. Choose "
                                                     "another one."})
            return view(store.update_script(c["id"], sid, {"status": "approved", "guard": own_guard(c, s)}))
        t = row_topic(row)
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
        if not own_topics.is_mine(row):                  # own topics aren't in Today's 5 rotation
            store.record_use(c["id"], row["topic_id"], row["hook_family"], c["brand_kit"].get("city"))
        return view(approved)

    @app.post("/v1/growth/scripts/own")
    def growth_script_own(body: OwnIn, c: dict = Depends(brand_kit_required)):
        if not credits.status(c).get("own", True):        # Scale / BYOK Scale, or any credits left (owner)
            raise HTTPException(402, {"error": "plan_required", "feature": "own_scripts", "message": OWN_LOCKED})
        problems = scripts.own_problems(body.title, body.text, body.caption, body.keyword, body.pinned_comment,
                                        body.dm_reply)
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": problems[0], "problems": problems})
        no_identifiers(body.title, body.text, body.caption, body.pinned_comment, body.dm_reply)
        row = mine(c, body.id) if body.id else None
        if row is not None and (not scripts.is_own(row) or row["status"] == "approved"):
            raise HTTPException(409, {"error": "approved", "message": "That script can't be changed here."})
        language = scripts.own_language(body.text, body.language)
        keyword, chosen = scripts.own_keyword(body.keyword, store.taken_keywords(c["id"]))
        if row is not None and not chosen and not row["script"].get("keyword_chosen"):
            keyword = row["keyword"]                      # keep the hidden placeholder
        s = scripts.own_script(title=body.title, text=body.text, caption=body.caption, keyword=keyword,
                               keyword_chosen=chosen, pinned_comment=body.pinned_comment, dm_reply=body.dm_reply,
                               language=language)
        g = own_guard(c, s)
        if row is not None:
            return view(store.update_script(c["id"], row["id"], {"script": s, "guard": g, "language": language,
                                                                 "keyword": keyword}))
        return view(store.create_script(c["id"], {"topic_id": scripts.OWN_TOPIC, "topic_version": 0,
                                                  "hook_family": scripts.OWN_HOOK, "language": language,
                                                  "keyword": keyword, "script": s, "score": None, "guard": g,
                                                  "skill_version": "own", "rules_version": g["rules_version"]}))

    @app.post("/v1/growth/scripts/own/suggest")
    def growth_script_own_suggest(body: SuggestIn, c: dict = Depends(brand_kit_required)):
        problems = scripts.own_problems(body.title, body.text, "", "", "", "")
        if problems:
            raise HTTPException(422, {"error": "invalid", "message": problems[0], "problems": problems})
        no_identifiers(body.title, body.text)
        language = scripts.own_language(body.text, body.language)
        with charged(credits, c, "post_texts"):
            try:
                out = ai.generate("own-script-post", {"title": body.title, "script": body.text, "language": language,
                                                      "taken_keywords": store.taken_keywords(c["id"])},
                                  "own-post", brand=c["brand_kit"], cid=c["id"])
            except core.GrowthAIError as e:
                raise HTTPException(502, {"error": "generation_failed", "message": e.message})
        cap = out["caption"]
        caption = "\n".join([cap["first_line"], cap["body"], " ".join(cap.get("hashtags") or [])]).strip()
        s = scripts.own_script(title=body.title, text=body.text, caption=caption, keyword=out["keyword"],
                               keyword_chosen=True, pinned_comment=out["pinned_comment"], dm_reply=out["dm_reply"],
                               language=language)
        return {"caption": caption, "keyword": out["keyword"], "pinned_comment": out["pinned_comment"],
                "dm_reply": out["dm_reply"], "guard": own_guard(c, s)}
