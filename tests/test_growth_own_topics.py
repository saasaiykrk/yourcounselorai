""""Your own topic" (owner, 27 December 2026; app/growth/own_topics.py, scripts_api.py, handouts_api.py), with a fake
model: any topic, psychology or general / trending, in the same structure as a bank topic (4 points to confirm, the
script, the free guide); client details never reach the model; news facts come only from the counsellor; a sensitive
topic needs a second confirmation, gets the crisis line and never a funny style; which styles come with a free guide;
the Postgres store accepts the reserved topic id (TEST_DATABASE_URL)."""
import base64
import copy
import importlib.util
import json
import pathlib
import unittest
import uuid

from app.growth import core, crisis, own_topics, topics as topic_bank
from app.growth.store import MemoryStore
from tests.test_growth_scripts import FULL, PNG, URL, HAVE_DB, FakeCredits, FakeModel, api_score, make_script

POINTS = list(topic_bank.bank()["WRK-001"].points)       # the guide example's points, so its guide matches
EX = pathlib.Path(__file__).resolve().parents[1] / "app" / "growth" / "rules" / "examples"


def points_answer(sensitive=False, points=None, title="Monday blues at work"):
    return {"title": title, "audience": "Office workers", "pain": "Dread every Sunday night",
            "points": points or POINTS, "sensitive": sensitive, "tool_type": "checklist",
            "keyword_suggestion": "MONDAY"}


def own_script(keyword="MONDAY", hook="hppc", extra_caption="", end_extra=""):
    return make_script("WRK-001", keyword=keyword, hook=hook, extra_caption=extra_caption, end_extra=end_extra,
                       points=POINTS)


class RulesTests(unittest.TestCase):
    def test_the_styles_and_which_come_with_a_free_guide(self):
        """The owner's table: every psychology style has a guide; funny, trend and story-time general reels don't."""
        o = own_topics.options()
        kinds = {k["id"]: {s["id"]: s["guide"] for s in k["styles"]} for k in o["kinds"]}
        self.assertEqual(kinds["psychology"], {"insight": True, "tips": True, "story": True, "myth": True,
                                               "funny": True, "someone_you_care": True})
        self.assertEqual(kinds["general"], {"behind_it": True, "list": True, "news": True, "my_take": True,
                                            "relatable": False, "trend": False, "story_time": False})

    def test_sensitive_topics_are_found_and_lose_the_funny_style(self):
        for text in ("Celebrity suicide in the news", "self-harm in teens", "आत्महत्या की खबर", "Grief at Diwali"):
            self.assertTrue(own_topics.looks_sensitive(text), text)
        for text in ("Monday blues", "Exam pressure", "Political stress at dinner"):
            self.assertFalse(own_topics.looks_sensitive(text), text)
        self.assertEqual(own_topics.style_for("general", "relatable", True)[0], "behind_it")
        self.assertEqual(own_topics.style_for("psychology", "funny", True)[0], "insight")
        self.assertEqual(own_topics.style_for("general", "relatable", False), ("relatable", None))
        families = {f["id"]: f for f in core.data("hook-families")["families"]}
        for style in own_topics.styles():
            hooks = own_topics.hook_families(style, True)
            self.assertTrue(hooks and all(families[h]["sensitive_ok"] for h in hooks), style)
            self.assertTrue(set(own_topics.hook_families(style, False)) <= set(families), style)

    def test_news_needs_facts_and_my_take_needs_a_view(self):
        self.assertIn("news facts", own_topics.request_problems("Budget day", "general", "news", "", "")[0])
        self.assertIn("view", own_topics.request_problems("Budget day", "general", "my_take", "", "")[0])
        self.assertEqual(own_topics.request_problems("Budget day", "general", "news",
                                                     "The budget was presented today in Parliament.", ""), [])
        self.assertTrue(own_topics.request_problems("Budget", "psychology", "news", "", ""), "style of another kind")
        self.assertTrue(own_topics.request_problems("ab", "psychology", "tips", "", ""))
        self.assertTrue(own_topics.points_problems(["a", "b", "c"]))
        self.assertTrue(own_topics.points_problems(["a", "a", "b", "c"]))
        self.assertEqual(own_topics.points_problems(POINTS), [])

    def test_the_reserved_topic_id_fits_the_database_rule(self):
        import re
        self.assertRegex(own_topics.OWN_TOPIC_ID, re.compile(r"^[A-Z]{2,4}-\d{3}$"))
        self.assertNotIn(own_topics.OWN_TOPIC_ID, topic_bank.bank())

    def test_the_ai_answer_schema(self):
        self.assertEqual(core.validate(points_answer(), core.schema("own-topic")), [])
        self.assertTrue(core.validate({**points_answer(), "points": POINTS[:3]}, core.schema("own-topic")))


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class OwnTopicApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import api, handouts_api, scripts_api
        self.store = MemoryStore()
        self.store.set_enabled(True, "a")
        self.model = FakeModel()
        self.credits = FakeCredits()
        app = FastAPI()
        required = api.install(app, self.store, lambda: {"id": "c1"}, lambda: {"id": "admin"}, lambda s: s,
                               credits=self.credits)
        ai = core.GrowthAI(self.model)
        scripts_api.install(app, self.store, ai, required, credits=self.credits)
        handouts_api.install(app, self.store, ai, required, credits=self.credits)
        self.client = TestClient(app)
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})

    def ask(self, **body):
        return self.client.post("/v1/growth/own-topic/points",
                                json={"title": "Monday blues", "kind": "psychology", "style": "tips", **body})

    def write(self, topic: dict, **body):
        return self.client.post("/v1/growth/scripts", json={"own_topic": topic, "language": "en", **body})

    def test_options(self):
        r = self.client.get("/v1/growth/own-topic/options")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([k["id"] for k in r.json()["kinds"]], ["psychology", "general"])

    def test_four_points_then_the_script_then_the_free_guide(self):
        self.model.answers = [points_answer()]
        p = self.ask()
        self.assertEqual(p.status_code, 200, p.text)
        got = p.json()
        self.assertEqual((got["points"], got["sensitive"], got["guide"], got["style"]), (POINTS, False, True, "tips"))
        self.assertEqual(self.model.calls[0]["topic"], "Monday blues")
        self.assertEqual(self.credits.held, [], "the 4 points are free")

        # The counsellor edits one point and confirms; the script uses exactly their 4 points.
        self.model.answers = [own_script(), api_score(9)]
        r = self.write(got)
        self.assertEqual(r.status_code, 200, r.text)
        s = r.json()
        self.assertEqual(s["topic_id"], own_topics.OWN_TOPIC_ID)
        self.assertEqual(s["script"]["own_topic"]["points"], POINTS)
        self.assertEqual(s["script"]["own_topic"]["style"], "tips")
        call = self.model.calls[1]
        self.assertEqual((call["topic"]["points"], call["own_topic"]["style"], call["hook_family"]),
                         (POINTS, "tips", "hppc"))
        self.assertEqual(self.credits.kinds, ["script"], "1 credit, as for any script")

        ok = self.client.post(f"/v1/growth/scripts/{s['id']}/approve")
        self.assertEqual(ok.json()["status"], "approved", ok.text)
        self.assertEqual(self.store.uses("c1"), [], "not part of Today's 5 rotation")

        # A remake keeps the topic; the free guide is built on the same 4 points.
        guide = {**copy.deepcopy(json.loads((EX / "guide-self_check.json").read_text())), "keyword": "MONDAY"}
        self.model.answers = [guide, api_score(9)]
        h = self.client.post("/v1/growth/handouts", json={"script_id": s["id"]})
        self.assertEqual(h.status_code, 200, h.text)
        self.assertEqual(h.json()["format"]["type"], "self_check", "a checklist topic → a self-check")
        self.assertEqual(self.model.calls[-2]["topic"]["points"], POINTS)
        self.assertEqual(self.model.calls[-2]["script"]["own_topic"]["title"], "Monday blues at work")

    def test_a_remake_keeps_the_own_topic(self):
        self.model.answers = [points_answer()]
        got = self.ask().json()
        self.model.answers = [own_script(), api_score(9), own_script(keyword="BLUES"), api_score(9)]
        sid = self.write(got).json()["id"]
        r = self.client.post(f"/v1/growth/scripts/{sid}/regenerate", json={"part": "all"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["script"]["own_topic"]["title"], "Monday blues at work")
        self.assertEqual(self.model.calls[-2]["own_topic"]["style"], "tips")

    def test_client_details_never_reach_the_model(self):
        for body in ({"title": "Kavita Rao (98123 45678) and her panic attacks"},
                     {"kind": "general", "style": "news", "facts": "Call Kavita on 98123 45678 about the story"}):
            r = self.ask(**body)
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"), body)
        self.assertEqual(self.model.calls, [])
        bad = {**points_answer(), "kind": "psychology", "style": "tips",
               "points": [*POINTS[:3], "Call Kavita on 98123 45678"]}
        r = self.write(bad)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertEqual(self.model.calls, [])

    def test_news_needs_the_counsellors_facts(self):
        r = self.ask(kind="general", style="news", title="Budget day")
        self.assertEqual(r.status_code, 422)
        self.assertIn("doesn't know today's news", r.json()["detail"]["message"])
        self.model.answers = [points_answer()]
        facts = "The Union Budget was presented today. Income tax slabs changed."
        r = self.ask(kind="general", style="news", title="Budget day", facts=facts)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.model.calls[0]["facts"], facts)

    def test_a_sensitive_topic_confirms_twice_carries_the_crisis_line_and_is_never_funny(self):
        self.model.answers = [points_answer(sensitive=False, title="Grief during festivals")]
        got = self.ask(title="Grief during festivals", kind="general", style="relatable").json()
        self.assertTrue(got["sensitive"], "found by plain code, whatever the AI said")
        self.assertEqual((got["style"], got["guide"]), ("behind_it", True))
        self.assertIn("funny style is switched off", got["style_note"])

        r = self.write({**got, "style": "relatable", "sensitive": False})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "sensitive_ack_required"))
        line = crisis.short_line()
        self.model.answers = [own_script(hook="retention"),
                              own_script(hook="retention", extra_caption=" " + line, end_extra=" · " + line),
                              api_score(9)]
        r = self.write({**got, "style": "relatable", "sensitive_ack": True})
        self.assertEqual(r.status_code, 200, r.text)
        s = r.json()
        self.assertEqual(s["script"]["own_topic"]["style"], "behind_it", "humour off, even if the app asks for it")
        self.assertIn(line, s["script"]["end_card"])
        self.assertIn("crisis_line", self.model.calls[1])
        self.assertTrue(any("crisis line" in f.lower() for f in self.model.calls[2]["fix_instructions"]))

        # Editing it later is still checked as sensitive.
        cut = self.client.put(f"/v1/growth/scripts/{s['id']}", json={"script": {"end_card": "Comment MONDAY"}})
        self.assertTrue(cut.json()["guard"]["block"])

    def test_styles_without_a_guide_say_so(self):
        self.model.answers = [points_answer()]
        got = self.ask(kind="general", style="trend", title="The new dance trend").json()
        self.assertEqual((got["style"], got["guide"]), ("trend", False))
        self.model.answers = [own_script(hook="trending_news"), api_score(9)]
        s = self.write(got).json()
        self.assertFalse(s["script"]["own_topic"]["guide"])
        self.assertFalse(self.model.calls[1]["own_topic"]["guide"])

    def test_bad_requests(self):
        self.assertEqual(self.ask(kind="politics").status_code, 422)
        self.assertEqual(self.ask(style="news").status_code, 422, "a general style under psychology")
        self.assertEqual(self.ask(language="klingon").status_code, 422)
        self.assertEqual(self.client.post("/v1/growth/scripts", json={"language": "en"}).status_code, 422)
        topic = {**points_answer(), "kind": "psychology", "style": "tips", "points": POINTS[:3]}
        self.assertEqual(self.write(topic).status_code, 422)
        self.assertEqual(self.model.calls, [])

    def test_no_credits_no_points(self):
        self.credits.status = lambda c: {"pricing": True, "credits": 0, "daily_left": 0, "own": False,
                                         "message": "Buy credits to write scripts."}
        r = self.ask()
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (402, "payment_required"))
        self.assertEqual(self.model.calls, [])


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class OwnTopicDbTests(unittest.TestCase):
    def test_postgres_accepts_an_own_topic_script(self):
        import psycopg

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        store, cid = DbStore(db._conn), str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"ot-{cid[:8]}@clinic.test"))
            c.execute("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
                         verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1',
                         'Dr X','L2','verified','v5',now())""", (cid,))
        try:
            topic = own_topics.stored(title="Monday blues", kind="psychology", style="tips", facts="", view="",
                                      points=POINTS, sensitive=False)
            row = store.create_script(cid, {"topic_id": own_topics.OWN_TOPIC_ID, "topic_version": 0,
                                            "hook_family": "hppc", "language": "en", "keyword": "MONDAY",
                                            "script": {**own_script(), "own_topic": topic}, "score": None,
                                            "guard": None, "skill_version": "1.3", "rules_version": "1"})
            got = store.get_script(cid, row["id"])
            self.assertEqual(got["script"]["own_topic"]["points"], POINTS)
            self.assertEqual(store.scripts_today(cid), 1, "an AI script: it counts toward the daily limit")
        finally:
            with psycopg.connect(URL, autocommit=True) as c:
                c.execute("delete from auth.users where id=%s", (cid,))


if __name__ == "__main__":
    unittest.main()
