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
        self.held, self.settled, self.refuse = [], [], False

    def status(self, c):
        return {"pricing": True, "credits": 7}

    def authorize(self, c, key):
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
        self.assertEqual(self.create(language="hi").status_code, 422, "not in my Brand Kit")
        self.assertEqual(self.create(hook_family="dancing").status_code, 422)
        self.assertEqual(self.create(length_seconds=90).status_code, 422)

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

    def test_regenerate_makes_a_new_draft(self):
        self.confirm()
        self.answers(make_script(), api_score(9), make_script(keyword="HEARD"), api_score(9))
        first = self.create().json()
        r = self.client.post(f"/v1/growth/scripts/{first['id']}/regenerate", json={"part": "hooks"}).json()
        self.assertNotEqual(r["id"], first["id"])
        self.assertEqual(self.model.calls[2]["previous_output"]["keyword"], "LISTEN")
        self.assertIn("3 new hook options", self.model.calls[2]["rewrite"])
        self.assertEqual(len(self.client.get("/v1/growth/scripts").json()["scripts"]), 2)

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
        self.assertEqual(self.client.get("/v1/growth/credits").json(), {"pricing": True, "credits": 7})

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
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_scripts where clinician_id=%s", cid), [])


if __name__ == "__main__":
    unittest.main()
