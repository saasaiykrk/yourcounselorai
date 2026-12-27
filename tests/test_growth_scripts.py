"""Growth Studio step 5, the script engine (app/growth/scripts.py, scripts_api.py) with a fake model: only confirmed
topics, counsellor text with identifiers never reaches the model, the 4 points and keyword rules are enforced,
edits are cleaned and guarded again, approval needs a clean guard and an unused keyword, sensitive topics carry the
crisis line, the daily limit, and the Postgres store (TEST_DATABASE_URL). growth-studio-kit/phase-1/P1-04."""
import base64
import importlib.util
import os
import unittest
import uuid

from app.growth import core, crisis, scripts, topics as topic_bank
from app.growth.store import MemoryStore

FULL = {"display_name": "Meera Shah", "qualification": "M.A. Clinical Psychology",
        "specialties": ["relationship", "counselling"], "languages": ["en", "hinglish"], "city": "Pune",
        "colour_primary": "#6A11BA", "colour_accent": "#E83C7D", "whatsapp": "+919876543210",
        "offer": "Free 15-minute discovery call", "tone": "warm"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def make_script(topic_id="REL-001", keyword="LISTEN", hook="storytelling", extra_caption="", end_extra="",
                points=None):
    t = topic_bank.bank()[topic_id]
    pts = points or list(t.points)
    return {"hook_family": hook, "language": "en", "title": t.title, "label": "Stop the circle 🔁", "source": None,
            "hooks": ["Never argue again without this.", "Fights going in circles?", "The 4th one matters most."],
            "beats": [{"beat": b, "seconds": "0-8", "spoken": f"Line for {b} – short and clear.",
                       "visual": "Face to camera", "onscreen": "Point"} for b in ("H", "P1", "P2", "C")],
            "points": [{"title": p, "spoken": p} for p in pts], "retention_notes": "Loop closes at point 4.",
            "keyword": keyword, "guide_name": "Listening Checklist",
            "caption": {"first_line": f"Comment {keyword} for my free Listening Checklist." + extra_caption,
                        "body": "Small changes help couples feel heard.", "hashtags": ["#couples", "#pune"]},
            "pinned_comment": f"Comment {keyword} and I'll send the checklist.",
            "dm_reply": "Thank you! Here is your guide: {GUIDE_LINK}. Book a call: {BOOKING_LINK}",
            "filming_notes": "Window light, phone at eye level.", "end_card": f"Comment {keyword}" + end_extra,
            "metric": "Keyword comments", "honesty_notes": [], "estimated_seconds": 40}


def api_score(n=9):
    return {"scores": [{"key": k, "value": n} for k in ("scroll_stop", "audience_fit", "proof", "ethics_compliance")],
            "average": float(n), "pass": True, "weakest": [], "ethics_issues": [], "fix_instructions": ["Sharper hook."]}


class FakeModel:
    model = "fake-model"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def run_structured(self, system, user, schema, max_tokens=2000):
        import json
        self.calls.append(json.loads(user))
        return self.answers.pop(0), {"input_tokens": 10, "output_tokens": 5}


class FakeCredits:
    """Records what the routes charge; `refuse` makes the next authorize raise the 402 billing would."""

    def __init__(self):
        self.held, self.settled, self.refuse, self.own = [], [], False, True

    def status(self, c):
        return {"pricing": True, "credits": 7, "own": self.own}

    def authorize(self, c, key, kind="script"):
        self.kinds = [*getattr(self, "kinds", []), kind]
        if self.refuse:
            from fastapi import HTTPException
            raise HTTPException(402, {"error": "payment_required", "plan": "growth_pack"})
        self.held.append(key)
        return key

    def settle(self, c, funding, delivered):
        self.settled.append((funding, delivered))


class HelperTests(unittest.TestCase):
    def test_points_keyword_and_language_rules(self):
        t = topic_bank.bank()["REL-001"]
        self.assertEqual(scripts.extra_problems(make_script(), t, [], "storytelling", "en"), [])
        wrong = scripts.extra_problems(make_script(points=["a", "b", "c", "d"]), t, [], "storytelling", "en")
        self.assertIn("exactly the topic's 4 points", wrong[0])
        self.assertIn("already used", scripts.extra_problems(make_script(), t, ["LISTEN"], "storytelling", "en")[0])
        no_kw = make_script()
        no_kw["end_card"] = "Thanks for watching"
        self.assertTrue(any("end card" in p for p in scripts.extra_problems(no_kw, t, [], "storytelling", "en")))

    def test_edits_keep_structure_keyword_and_points(self):
        s = make_script()
        new = scripts.apply_edits(s, {"keyword": "HACK", "points": [], "title": "New title",
                                      "beats": [{"spoken": "Edited."}, {}, {}, {}], "caption": {"hashtags": list("abcdefg")}})
        self.assertEqual((new["keyword"], new["points"], new["title"]), ("LISTEN", s["points"], "New title"))
        self.assertEqual(new["beats"][0]["spoken"], "Edited.")
        self.assertEqual(new["beats"][0]["visual"], "Face to camera")
        self.assertEqual(len(new["caption"]["hashtags"]), 5)

    def test_generated_script_matches_the_kit_schema(self):
        self.assertEqual(core.validate(make_script(), core.schema("script")), [])


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class ScriptApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import api, scripts_api
        self.store = MemoryStore()
        self.store.set_enabled(True, "a")
        self.model = FakeModel()
        self.credits = FakeCredits()
        app = FastAPI()
        required = api.install(app, self.store, lambda: {"id": "c1"}, lambda: {"id": "admin"}, lambda s: s,
                               credits=self.credits)
        scripts_api.install(app, self.store, core.GrowthAI(self.model), required, credits=self.credits)
        self.client = TestClient(app)
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})

    def answers(self, *a):
        self.model.answers = list(a)

    def confirm(self, topic_id="REL-001", ack=False):
        self.client.post(f"/v1/growth/topics/{topic_id}/confirm", json={"sensitive_ack": ack})

    def create(self, **body):
        return self.client.post("/v1/growth/scripts", json={"topic_id": "REL-001", "hook_family": "storytelling",
                                                            "language": "en", **body})

    def test_only_confirmed_topics(self):
        r = self.create()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "topic_not_confirmed"))

    def test_a_personal_line_with_identifiers_never_reaches_the_model(self):
        self.confirm()
        r = self.create(personal_line="Mrs. Kavita Rao (98123 45678) told me her husband never listens.")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertEqual(self.model.calls, [])

    def test_bad_choices(self):
        self.confirm()
        self.assertEqual(self.create(language="klingon").status_code, 422, "not a language we offer")
        self.assertEqual(self.create(hook_family="dancing").status_code, 422)
        self.assertEqual(self.create(length_seconds=90).status_code, 422)

    def test_any_topic_language_even_if_not_in_my_brand_kit(self):
        """Owner, 25 Dec 2026: the Brand Kit language is the default, not a limit (this kit is English + Hinglish)."""
        self.confirm()
        self.answers({**make_script(), "language": "hi"}, api_score(9))
        r = self.create(language="hi")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["language"], "hi")

    def test_write_edit_guard_and_approve(self):
        self.confirm()
        self.answers(make_script(points=["a", "b", "c", "d"]), make_script(), api_score(9))
        r = self.create(personal_line="Couples I see often argue about chores.")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIn("exactly the topic's 4 points", self.model.calls[1]["fix_instructions"][0])
        self.assertEqual((body["status"], body["keyword"], body["score"]["pass"]), ("draft", "LISTEN", True))
        sid = body["id"]
        # A second draft written before the first is approved can carry the same keyword.
        self.answers(make_script(), api_score(9))
        twin = self.create().json()

        bad = self.client.put(f"/v1/growth/scripts/{sid}", json={"script": {"title": "Call Kavita on 98123 45678"}})
        self.assertEqual(bad.json()["detail"]["error"], "identifiers_detected")
        cure = self.client.put(f"/v1/growth/scripts/{sid}", json={"script": {"title": "This will cure arguments"}})
        self.assertTrue(cure.json()["guard"]["block"])
        blocked = self.client.post(f"/v1/growth/scripts/{sid}/approve")
        self.assertEqual((blocked.status_code, blocked.json()["detail"]["error"]), (409, "blocked"))
        self.client.put(f"/v1/growth/scripts/{sid}", json={"script": {"title": "Why your partner stops listening"}})
        ok = self.client.post(f"/v1/growth/scripts/{sid}/approve").json()
        self.assertEqual(ok["status"], "approved")
        self.assertEqual(self.store.uses("c1")[0]["topic_id"], "REL-001")
        self.assertEqual(self.client.put(f"/v1/growth/scripts/{sid}", json={"script": {}}).status_code, 409)

        # The same keyword can't be approved twice ...
        again = self.client.post(f"/v1/growth/scripts/{twin['id']}/approve")
        self.assertEqual(again.json()["detail"]["error"], "keyword_taken")
        # ... and a new script is asked for a fresh one.
        self.answers(make_script(), make_script(keyword="HEARD"), api_score(9))
        fresh = self.create().json()
        self.assertEqual(fresh["keyword"], "HEARD")
        self.assertIn("LISTEN", self.model.calls[-3]["taken_keywords"])
        self.assertIn("already used", " ".join(self.model.calls[-2]["fix_instructions"]))

    # --- my own script, pasted (owner, 24 December 2026) ---------------------------------------------------
    def own(self, **body):
        return self.client.post("/v1/growth/scripts/own", json={"title": "Sleep before exams",
                                                                "text": "First line.\n\nSecond part.", **body})

    def test_a_pasted_script_is_free_kept_as_written_and_ready_for_the_teleprompter(self):
        r = self.own(caption="Comment CALM for more.\nSleep matters.", keyword="calm", dm_reply="Thanks!")
        self.assertEqual(r.status_code, 200, r.text)
        b = r.json()
        self.assertEqual((b["own"], b["status"], b["keyword"], b["topic_id"]), (True, "draft", "CALM", "OWN-000"))
        self.assertEqual([x["spoken"] for x in b["script"]["beats"]], ["First line.", "Second part."],
                         "each paragraph is one teleprompter part, in the counsellor's own words")
        self.assertEqual(b["script"]["caption"]["first_line"], "Comment CALM for more.")
        self.assertEqual((self.model.calls, self.credits.held), ([], []), "no AI and no credit")
        self.assertEqual(self.store.scripts_today("c1"), 0, "doesn't use up today's AI scripts")
        ok = self.client.post(f"/v1/growth/scripts/{b['id']}/approve").json()
        self.assertEqual(ok["status"], "approved")
        self.assertEqual(self.store.uses("c1"), [], "no topic was used")

    def test_an_edit_plan_is_made_from_the_script_without_ai_and_without_changing_it(self):
        b = self.own(text="Never sleep with a racing mind.\n\nOne – write your worries down. Comment CALM now.",
                     keyword="calm").json()
        calls, before = len(self.model.calls), self.client.get(f"/v1/growth/scripts/{b['id']}").json()
        r = self.client.get(f"/v1/growth/scripts/{b['id']}/edit-plan")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn('Comment CALM|TEXT|"COMMENT CALM"', r.json()["edit_list"])
        self.assertEqual(len(self.model.calls), calls, "no AI")
        self.assertEqual(self.client.get(f"/v1/growth/scripts/{b['id']}").json(), before, "the script is unchanged")
        self.assertEqual(self.client.get("/v1/growth/scripts/00000000-0000-0000-0000-000000000000/edit-plan")
                         .status_code, 404)

    def test_my_own_scripts_keyword_can_be_added_after_approval_until_its_guide(self):
        # Owner, 26 Dec 2026: a free guide needs a keyword; an approved script can't be edited, so only the keyword
        # can be set, also after approval. The words never change.
        b = self.own().json()
        self.assertEqual(b["keyword"], "", "no keyword chosen: a hidden placeholder")
        self.client.post(f"/v1/growth/scripts/{b['id']}/approve")
        url = f"/v1/growth/scripts/{b['id']}/keyword"
        for bad in ("", "AB", "TWO WORDS", "TOOLONGKEYWORD", "CALM1"):
            r = self.client.put(url, json={"keyword": bad})
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "invalid"), bad)
        r = self.client.put(url, json={"keyword": "calm"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["keyword"], r.json()["status"]), ("CALM", "approved"))
        self.assertEqual([x["spoken"] for x in r.json()["script"]["beats"]], ["First line.", "Second part."])
        self.assertEqual(self.client.put(url, json={"keyword": "CALM"}).status_code, 200, "the same again is fine")
        other = self.own(keyword="SLEEP").json()
        self.client.post(f"/v1/growth/scripts/{other['id']}/approve")
        r = self.client.put(url, json={"keyword": "SLEEP"})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "keyword_taken"))
        self.store.save_handout("c1", {"script_id": b["id"], "keyword": "CALM", "language": "en", "handout": {},
                                       "pages": 2})
        r = self.client.put(url, json={"keyword": "REST"})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "has_guide"), "the guide carries it")
        self.assertEqual((self.model.calls, self.credits.held), ([], []), "no AI and no credit")

    def test_my_own_scripts_post_texts_can_be_written_after_approval(self):
        # Owner, 26 Dec 2026: the caption, pinned comment and keyword reply go with the shared video and guide;
        # an own script approved without them gets them later. Free, and the spoken words never change.
        b = self.own().json()
        self.client.post(f"/v1/growth/scripts/{b['id']}/approve")
        url = f"/v1/growth/scripts/{b['id']}/post-texts"
        r = self.client.put(url, json={"caption": "Can't sleep before exams?\nComment CALM for my guide.",
                                       "pinned_comment": "Comment CALM.", "dm_reply": "Thank you! Here's the guide."})
        self.assertEqual(r.status_code, 200, r.text)
        s = r.json()["script"]
        self.assertEqual((s["caption"]["first_line"], s["caption"]["body"]),
                         ("Can't sleep before exams?", "Comment CALM for my guide."))
        self.assertEqual((s["pinned_comment"], s["dm_reply"]), ("Comment CALM.", "Thank you! Here's the guide."))
        self.assertEqual(r.json()["status"], "approved")
        self.assertEqual([x["spoken"] for x in s["beats"]], ["First line.", "Second part."], "the words stay")
        self.assertEqual((self.model.calls, self.credits.held), ([], []), "no AI and no credit")
        r = self.client.put(url, json={"caption": "Guaranteed cure in 7 days."})
        self.assertEqual(r.status_code, 200, "own words: the Ethics Guard only warns")
        self.assertTrue(r.json()["guard"]["warnings"])
        r = self.client.put(url, json={"dm_reply": "x" * 2000})
        self.assertEqual(r.status_code, 422)
        r = self.client.put(url, json={"dm_reply": "Call Ravi Kumar on 9876543210 for his session notes"})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertNotIn("9876543210", r.text, "identifier values are never returned")

    def test_an_ai_scripts_keyword_isnt_changed_this_way(self):
        sid = self.store.create_script("c1", {"topic_id": "REL-001", "topic_version": 1, "hook_family": "retention",
                                              "language": "en", "keyword": "LISTEN", "script": {"keyword": "LISTEN"}})
        r = self.client.put(f"/v1/growth/scripts/{sid['id']}/keyword", json={"keyword": "CALM"})
        self.assertEqual(r.status_code, 422)

    def test_pasting_needs_scale_byok_or_credits(self):
        self.credits.own = False
        r = self.own()
        self.assertEqual((r.status_code, r.json()["detail"]["error"], r.json()["detail"]["feature"]),
                         (402, "plan_required", "own_scripts"))
        self.assertIn("Scale", r.json()["detail"]["message"])
        self.assertEqual(self.store.list_scripts("c1"), [], "nothing saved")

    def test_the_ethics_guard_only_warns_on_my_own_words(self):
        r = self.own(text="This will cure your anxiety in 7 days.", caption="Guaranteed results.").json()
        g = r["guard"]
        self.assertFalse(g["block"])
        self.assertEqual(g["blocks"], [])
        self.assertTrue(g["warnings"], "the problems are shown as warnings")
        ok = self.client.post(f"/v1/growth/scripts/{r['id']}/approve")
        self.assertEqual((ok.status_code, ok.json()["status"]), (200, "approved"), "never blocked")
        self.assertFalse(ok.json()["guard"]["block"])

    def test_client_details_are_still_refused(self):
        r = self.own(text="Mrs. Kavita Rao (98123 45678) told me her husband never listens.")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertEqual(self.store.list_scripts("c1"), [])

    def test_no_keyword_is_fine_and_a_chosen_one_must_be_new(self):
        a = self.own().json()
        self.assertEqual((a["keyword"], a["script"]["keyword"]), ("", ""), "no keyword shown when none chosen")
        self.assertEqual(self.client.post(f"/v1/growth/scripts/{a['id']}/approve").json()["status"], "approved")
        self.assertEqual(self.own(keyword="no way").status_code, 422, "one word, letters only")
        first = self.own(keyword="CALM").json()
        self.client.post(f"/v1/growth/scripts/{first['id']}/approve")
        twin = self.own(keyword="CALM").json()
        again = self.client.post(f"/v1/growth/scripts/{twin['id']}/approve")
        self.assertEqual(again.json()["detail"]["error"], "keyword_taken")

    def test_my_own_draft_is_changed_by_pasting_again_and_cant_be_rewritten_by_ai(self):
        a = self.own().json()
        b = self.own(id=a["id"], text="New words.", title="New title").json()
        self.assertEqual((b["id"], b["script"]["title"], b["script"]["beats"][0]["spoken"]),
                         (a["id"], "New title", "New words."))
        self.assertEqual(len(self.store.list_scripts("c1")), 1)
        self.assertEqual(self.client.put(f"/v1/growth/scripts/{a['id']}", json={"script": {}}).status_code, 422)
        self.assertEqual(self.client.post(f"/v1/growth/scripts/{a['id']}/regenerate", json={}).status_code, 422)
        self.assertEqual(self.own(title="", text="x").status_code, 422)
        self.assertEqual(self.own(text="x" * 8001).status_code, 422)

    def test_ai_writes_the_post_text_for_one_credit(self):
        self.answers({"keyword": "CALM", "caption": {"first_line": "Comment CALM and I'll send more.",
                                                     "body": "Sleep helps memory.", "hashtags": ["#exams", "#pune"]},
                      "pinned_comment": "Comment CALM 🌿", "dm_reply": "Thanks! Book: {BOOKING_LINK}"})
        r = self.client.post("/v1/growth/scripts/own/suggest", json={"title": "Sleep", "text": "Sleep well."})
        self.assertEqual(r.status_code, 200, r.text)
        b = r.json()
        self.assertEqual(b["keyword"], "CALM")
        self.assertIn("#exams #pune", b["caption"])
        self.assertEqual((len(self.credits.held), self.credits.kinds), (1, ["post_texts"]), "one credit")
        self.assertEqual(self.model.calls[0]["script"], "Sleep well.")
        self.assertEqual(self.store.list_scripts("c1"), [], "nothing saved until the counsellor saves")
        bad = self.client.post("/v1/growth/scripts/own/suggest", json={"title": "x", "text": "Call 98123 45678"})
        self.assertEqual(bad.json()["detail"]["error"], "identifiers_detected")
        self.assertEqual(len(self.model.calls), 1, "client details never reach the model")

    def test_regenerate_makes_a_new_draft(self):
        self.confirm()
        self.answers(make_script(), api_score(9), make_script(keyword="HEARD"), api_score(9))
        first = self.create().json()
        r = self.client.post(f"/v1/growth/scripts/{first['id']}/regenerate", json={"part": "hooks"}).json()
        self.assertNotEqual(r["id"], first["id"])
        self.assertEqual(self.model.calls[2]["previous_output"]["keyword"], "LISTEN")
        self.assertIn("3 new hook options", self.model.calls[2]["rewrite"])
        self.assertEqual(len(self.client.get("/v1/growth/scripts").json()["scripts"]), 2)
        self.assertEqual(self.credits.kinds, ["script", "remake"], "a new script, then a remake: 1 credit each")

    def test_sensitive_topic_needs_the_crisis_line(self):
        t = next(t for t in topic_bank.bank().values() if t.sensitive and t.specialty_id == "counselling")
        self.confirm(t.id, ack=True)
        line = crisis.short_line()
        without = make_script(t.id, keyword=t.keyword_suggestion, hook=t.hook_families[0])
        with_line = make_script(t.id, keyword=t.keyword_suggestion, hook=t.hook_families[0],
                                extra_caption=" " + line, end_extra=" · " + line)
        self.answers(without, with_line, api_score(9))
        r = self.client.post("/v1/growth/scripts", json={"topic_id": t.id, "language": "en"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(line, r.json()["script"]["end_card"])
        self.assertTrue(any("crisis line" in f.lower() for f in self.model.calls[1]["fix_instructions"]))
        self.assertIn("crisis_line", self.model.calls[0])

    def test_model_failure_is_a_clear_error(self):
        self.confirm()
        self.answers(None, None)
        r = self.create()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (502, "generation_failed"))

    def test_a_new_script_and_a_remake_cost_one_credit_each_and_edits_are_free(self):
        self.confirm()
        self.answers(make_script(), api_score(9), make_script(keyword="HEARD"), api_score(9))
        first = self.create().json()
        self.assertEqual(len(self.credits.held), 1)
        self.assertEqual(self.credits.settled, [(self.credits.held[0], True)])
        self.client.put(f"/v1/growth/scripts/{first['id']}", json={"script": {"title": "Why listening matters"}})
        self.client.post(f"/v1/growth/scripts/{first['id']}/regenerate", json={"part": "hooks"})
        self.assertEqual(len(self.credits.held), 2, "the edit cost nothing; the remake one")
        self.assertEqual(self.client.get("/v1/growth/credits").json(), {"pricing": True, "credits": 7, "own": True})

    def test_the_script_is_built_on_the_counsellors_own_points(self):
        mine = ["Say what you heard", "Ask before you fix", "Lower your voice", "Agree a pause word"]
        r = self.client.post("/v1/growth/topics/REL-001/confirm", json={"points": mine})
        self.assertEqual(r.status_code, 200, r.text)
        self.answers(make_script(), make_script(points=mine), api_score(9))
        r = self.create()
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.model.calls[0]["topic"]["points"], mine, "the AI is given their points")
        self.assertIn("exactly the topic's 4 points", self.model.calls[1]["fix_instructions"][0],
                      "a script on the bank's points is sent back")
        self.assertEqual([p["title"] for p in r.json()["script"]["points"]], mine)

    def test_a_failed_script_gives_its_credit_back(self):
        self.confirm()
        self.answers(None, None)
        self.assertEqual(self.create().status_code, 502)
        self.assertEqual(self.credits.settled, [(self.credits.held[0], False)])

    def test_no_credit_means_402_before_any_ai_call(self):
        self.confirm()
        self.credits.refuse = True
        r = self.create()
        self.assertEqual((r.status_code, r.json()["detail"]["plan"]), (402, "growth_pack"))
        self.assertEqual(self.model.calls, [], "nothing was written")
        self.assertEqual(self.client.get("/v1/growth/scripts").json()["scripts"], [])

    def test_daily_limit(self):
        self.confirm()
        for _ in range(scripts.DAILY_LIMIT):
            self.store.create_script("c1", {"topic_id": "REL-001", "topic_version": 1, "hook_family": "storytelling",
                                            "language": "en", "keyword": "LISTEN", "script": make_script(),
                                            "score": None, "guard": None, "skill_version": "1", "rules_version": "1"})
        self.assertEqual(self.create().status_code, 429)


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class ScriptDbTests(unittest.TestCase):
    def test_store_and_account_deletion(self):
        import psycopg
        from psycopg.rows import dict_row

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        store, cid = DbStore(db._conn), str(uuid.uuid4())

        def q(sql, *a):
            with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
                cur = c.execute(sql, a)
                return cur.fetchall() if cur.description else None
        q("insert into auth.users (id, email) values (%s,%s)", cid, f"gs-{cid[:8]}@clinic.test")
        q("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
               verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1','Dr X','L2',
               'verified','v5',now())""", cid)
        row = store.create_script(cid, {"topic_id": "REL-001", "topic_version": 1, "hook_family": "storytelling",
                                        "language": "en", "keyword": "LISTEN", "script": make_script(),
                                        "score": {"scores": {"proof": 9}}, "guard": {"block": False},
                                        "skill_version": "1.0", "rules_version": "0.1.0"})
        self.assertEqual(row["status"], "draft")
        self.assertEqual(store.get_script(cid, row["id"])["script"]["keyword"], "LISTEN")
        self.assertIsNone(store.get_script(str(uuid.uuid4()), row["id"]), "only the owner")
        self.assertEqual(store.scripts_today(cid), 1)
        self.assertEqual(store.taken_keywords(cid), [])
        updated = store.update_script(cid, row["id"], {"status": "approved", "guard": {"block": False}})
        self.assertIsNotNone(updated["approved_at"])
        self.assertEqual(store.taken_keywords(cid), ["LISTEN"])
        self.assertEqual(len(store.list_scripts(cid)), 1)
        # A pasted script of my own fits the table (reserved topic id, hidden keyword) and isn't an AI script.
        own = scripts.own_script(title="Sleep", text="One.\n\nTwo.", keyword="OWNABCDE", keyword_chosen=False)
        orow = store.create_script(cid, {"topic_id": scripts.OWN_TOPIC, "topic_version": 0, "hook_family": "own",
                                         "language": "en", "keyword": "OWNABCDE", "script": own, "score": None,
                                         "guard": {"block": False}, "skill_version": "own", "rules_version": "0.1.0"})
        self.assertEqual(store.scripts_today(cid), 1, "only the AI script counts")
        self.assertEqual(store.update_script(cid, orow["id"], {"language": "hi"})["language"], "hi")
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_scripts where clinician_id=%s", cid), [])

    def test_every_listed_language_saves_a_script_and_its_guide(self):
        # Owner, 27 Dec 2026: Marathi scripts were written by the AI and then lost with "Something went wrong": the
        # tables still allowed only English, Hindi and Hinglish (migrations 025, 026). Every language in the list saves.
        import psycopg

        from app import db
        from app.growth import languages
        from app.growth.store import DbStore
        db._DSN = URL
        store, cid = DbStore(db._conn), str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"gl-{cid[:8]}@clinic.test"))
            c.execute("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
                           verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1',
                           'Dr X','L2','verified','v5',now())""", (cid,))
        try:
            for i, code in enumerate(languages.ALL):
                with self.subTest(language=code):
                    kw = "LANG" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i]
                    row = store.create_script(cid, {"topic_id": "REL-001", "topic_version": 1,
                                                    "hook_family": "storytelling", "language": code, "keyword": kw,
                                                    "script": make_script(), "score": None, "guard": {"block": False},
                                                    "skill_version": "1.0", "rules_version": "0.1.0"})
                    self.assertEqual(row["language"], code)
                    g = store.save_handout(cid, {"script_id": row["id"], "keyword": kw, "language": code,
                                                 "handout": {"title": "x"}, "score": None, "guard": {"block": False},
                                                 "pages": 1, "skill_version": "3.0", "rules_version": "0.1.0"})
                    self.assertEqual(g["language"], code)
        finally:
            db.delete_account(cid)


if __name__ == "__main__":
    unittest.main()


class SpeakableTests(unittest.TestCase):
    """Owner, 25 December 2026: scripts must sound natural to speak (no dashes or written punctuation)."""

    def test_owner_example_has_no_dashes(self):
        from app.growth.scripts import _say
        line = ("One – set end times – fix a non-negotiable hour when your workday officially stops. "
                "Two – separate spaces – never work where you rest or sleep.")
        said = _say(line)
        self.assertNotIn("–", said)
        self.assertEqual(said, "One, set end times, fix a non-negotiable hour when your workday officially stops. "
                               "Two, separate spaces, never work where you rest or sleep.")

    def test_words_never_change_and_times_stay(self):
        from app.growth.scripts import _say
        self.assertEqual(_say("Tip: sleep by 10:30; wake at 6—every day."), "Tip, sleep by 10:30. Wake at 6, every day.")
        self.assertEqual(_say("A well-known step-by-step plan"), "A well-known step-by-step plan", "hyphenated words stay")
        self.assertEqual(_say("चिंता – शरीर का अलार्म है।"), "चिंता, शरीर का अलार्म है।")

    def test_only_spoken_parts_change(self):
        from app.growth.scripts import speakable
        s = {"hooks": ["Stop – read this"], "beats": [{"beat": "H", "spoken": "Never – ever", "onscreen": "A – B"}],
             "points": [{"title": "Set end times", "spoken": "One – set end times"}], "caption": {"body": "x – y"}}
        out = speakable(s)
        self.assertEqual(out["hooks"], ["Stop, read this"])
        self.assertEqual(out["beats"][0], {"beat": "H", "spoken": "Never, ever", "onscreen": "A – B"})
        self.assertEqual(out["points"][0]["spoken"], "One, set end times")
        self.assertEqual(out["caption"], {"body": "x – y"}, "captions and on-screen text are not touched")
