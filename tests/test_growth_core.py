"""Growth Studio's AI core (app/growth/core.py), against a fake model: prompts and schemas load with versions, the kit
schemas become strict model schemas and are checked again on the answer, counsellor text with identifiers never
reaches the model, an unusable answer is repaired once, the guard and grader loop stops after 2 retries and keeps the
best version, and every call is logged without text (growth-studio-kit/phase-1/P1-02 acceptance checks)."""
import importlib.util
import json
import os
import unittest
import uuid

from app.growth import core, crisis

BRAND = {"display_name": "Meera Shah", "qualification": "M.A. Clinical Psychology", "city": "Pune",
         "whatsapp": "+919876543210", "tone": "warm", "offer": "Free 15-minute discovery call"}
TEST_SCHEMA = {"type": "object", "required": ["keyword", "spoken", "caption"],
               "properties": {"keyword": {"type": "string", "pattern": "^[A-Z]{3,10}$"},
                              "spoken": {"type": "string", "maxLength": 400},
                              "caption": {"type": "string"}}}
GOOD = {"keyword": "CALM", "spoken": "Four small steps help when worry builds up.", "caption": "Comment CALM"}


def score(n, lowest=None):
    scores = {c: n for c in ("scroll_stop", "audience_fit", "proof", "speakability")}
    if lowest is not None:
        scores["proof"] = lowest
    return {"scores": [{"key": k, "value": v} for k, v in scores.items()], "average": 9.9, "pass": True,
            "weakest": [], "ethics_issues": [], "fix_instructions": ["Make the proof concrete."]}


class FakeModel:
    """Answers in order; records what it was sent."""
    model = "fake-model"

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def run_structured(self, system, user, schema, max_tokens=2000):
        self.calls.append({"system": system, "user": json.loads(user), "schema": schema, "max_tokens": max_tokens})
        return self.answers.pop(0), {"input_tokens": 100, "output_tokens": 50}


class Base(unittest.TestCase):
    def setUp(self):
        self._schema = core.schema
        core.schema = lambda name: TEST_SCHEMA if name == "test" else self._schema(name)
        self.log = []

    def tearDown(self):
        core.schema = self._schema

    def ai(self, *answers):
        self.model = FakeModel(*answers)
        return core.GrowthAI(self.model, log=self.log.append)


class FilesTests(unittest.TestCase):
    def test_prompts_schemas_and_data_load_with_versions(self):
        v = core.versions()
        for name in ("script-engine", "script-grader", "guide-engine", "guide-grader", "gmb-writer"):
            self.assertNotEqual(v["skills"][name], "unknown", name)
        self.assertNotIn("---", core.skill("script-engine").text[:3], "front matter stripped")
        for name in ("script", "guide-cheat_sheet", "guide-self_check", "guide-workbook", "guide-say_cards",
                     "guide-myth_fact", "score", "topic", "brand-kit", "gmb-audit"):
            self.assertEqual(core.schema(name)["type"], "object")
        self.assertIn("families", json.dumps(core.data("hook-families")).lower())

    def test_api_schema_is_strict_and_maps_round_trip(self):
        def walk(s):
            if s.get("type") == "object":
                self.assertFalse(s["additionalProperties"])
                self.assertEqual(sorted(s["required"]), sorted(s["properties"]))
                for v in s["properties"].values():
                    walk(v)
            for k in core._UNSUPPORTED:
                self.assertNotIn(k, s)
            if s.get("type") == "array":
                walk(s["items"])
        for name in ("script", "guide-cheat_sheet", "guide-self_check", "guide-workbook", "guide-say_cards",
                     "guide-myth_fact", "score"):
            walk(core.api_schema(core.schema(name)))
        back = core.from_api(score(9), core.schema("score"))
        self.assertEqual(back["scores"]["proof"], 9)
        self.assertEqual(core.validate(back, core.schema("score")), [])

    def test_validate_reports_the_kit_rules(self):
        problems = core.validate({"keyword": "calm", "spoken": "x" * 401}, TEST_SCHEMA)
        self.assertEqual(len(problems), 3, problems)       # pattern, maxLength, missing caption

    def test_score_pass_is_our_own_arithmetic(self):
        s = core.from_api(score(9, lowest=7), core.schema("score"))
        self.assertFalse(core.score_passes(s), "one score below 8 fails, whatever the grader says")
        self.assertTrue(core.score_passes(core.from_api(score(9), core.schema("score"))))


class InputTests(Base):
    def test_identifiers_in_counsellor_text_never_reach_the_model(self):
        with self.assertRaises(core.IdentifiersInInput) as e:
            core.clean_input("My client Mrs. Kavita Rao (98123 45678) worries about money.")
        self.assertIn("PHONE", e.exception.counts)
        self.assertNotIn("Kavita", json.dumps(e.exception.counts))
        self.assertEqual(core.clean_input("  Couples I see   argue about money. "), "Couples I see argue about money.")


class GenerateTests(Base):
    def test_valid_answer_with_versions_and_usage_logged(self):
        out = self.ai(GOOD).generate("script-engine", {"topic": "worry"}, "test", brand=BRAND, cid="c1")
        self.assertEqual(out, GOOD)
        sent = self.model.calls[0]
        self.assertIn("Ethics Guard", "\n".join(sent["system"]) if isinstance(sent["system"], list) else sent["system"])
        self.assertIn("Meera Shah", sent["system"] if isinstance(sent["system"], str) else sent["system"][-1])
        self.assertNotIn("pattern", json.dumps(sent["schema"]), "the model gets the strict form")
        self.assertEqual(self.log, [{"clinician_id": "c1", "skill": "script-engine",
                                     "skill_version": core.skill("script-engine").version, "model": "fake-model",
                                     "ok": True, "input_tokens": 100, "output_tokens": 50,
                                     "latency_ms": self.log[0]["latency_ms"]}])
        self.assertNotIn("worry", json.dumps(self.log), "never the text")

    def test_text_still_too_long_after_the_repairs_is_shortened_not_lost(self):
        s = {"type": "object", "properties": {"a": {"type": "string", "maxLength": 12},
                                              "b": {"type": "array", "items": {"type": "string", "maxLength": 5}}}}
        self.assertEqual(core.fit_lengths({"a": "one two three four", "b": ["abc", "abcdef ghi"]}, s),
                         {"a": "one two", "b": ["abc", "abcde"]})

    def test_unusable_answer_is_repaired_twice(self):
        # Live, Gemini overshot the guide's length limits twice in a row: a second repair round, then a clear error.
        out = self.ai(None, {**GOOD, "keyword": "calm"}, {**GOOD, "keyword": "calm"}, GOOD)
        with self.assertLogs("app.growth.core", level="WARNING") as cm:
            with self.assertRaises(core.GrowthAIError):
                out.generate("script-engine", {"topic": "worry"}, "test", brand=BRAND)
        self.assertEqual(len(self.model.calls), 3, "two repairs, then a clear error")
        self.assertIn("fix_instructions", self.model.calls[1]["user"])
        line = " ".join(cm.output)
        self.assertIn("$.keyword: does not match", line, "which rule failed is in the server log")
        self.assertNotIn("worry", line, "never the inputs")
        self.assertNotIn("calm", line, "never the output")
        ok = self.ai({**GOOD, "keyword": "calm"}, GOOD).generate("script-engine", {}, "test", brand=BRAND)
        self.assertEqual(ok, GOOD)
        self.assertIn("$.keyword: does not match", self.model.calls[1]["user"]["fix_instructions"][0])


def fields(out):
    return {"spoken": out["spoken"], "caption": out["caption"]}


class ProduceTests(Base):
    def produce(self, ai, **kw):
        return ai.produce("script-engine", "script-grader", {"topic": "worry"}, "test", kind="script",
                          guard_fields=fields, brand=BRAND, **kw)

    def test_passes_first_time(self):
        g = self.produce(self.ai(GOOD, score(9)))
        self.assertEqual((g.output, g.attempts), (GOOD, 1))
        self.assertTrue(core.score_passes(g.score))
        self.assertEqual(len(self.model.calls), 2)

    def test_the_grader_has_room_for_a_thinking_model(self):
        # Gemini 3.x counts its thinking in the output limit: at 1,500 the grader's answer was cut off live.
        self.produce(self.ai(GOOD, score(9)))
        self.assertGreaterEqual(self.model.calls[1]["max_tokens"], core.GRADER_MAX_TOKENS)
        self.assertGreaterEqual(core.GRADER_MAX_TOKENS, 4000)
        self.assertGreaterEqual(self.model.calls[0]["max_tokens"], 8000, "a 2-page guide plus thinking fits")

    def test_a_provider_error_is_logged_with_its_reason_but_no_content(self):
        class Refusing(FakeModel):
            def run_structured(self, system, user, schema, max_tokens=2000):
                raise RuntimeError("Gemini 400: Request contains an invalid argument.")
        ai = core.GrowthAI(Refusing(), log=self.log.append)
        with self.assertLogs("app.growth.core", level="WARNING") as cm:
            with self.assertRaises(core.GrowthAIError):
                ai.generate("script-engine", {"topic": "worry"}, "test", brand=BRAND)
        line = " ".join(cm.output)
        self.assertIn("Gemini 400: Request contains an invalid argument.", line)
        self.assertIn("script-engine", line)
        self.assertNotIn("worry", line, "never the inputs")
        self.assertEqual(self.log[-1]["error"], "RuntimeError")

    def test_a_failed_quality_check_keeps_the_finished_draft(self):
        # Live, Google refused the grader's call while the script itself was written: the draft is kept.
        g = self.produce(self.ai(GOOD, None, None))
        self.assertEqual((g.output, g.score), (GOOD, None), "kept without a score")
        later = {**GOOD, "spoken": "Version b."}
        g = self.produce(self.ai(GOOD, score(5), later, None, None))
        self.assertEqual(g.output, GOOD, "the graded draft from the first round, not the ungraded second one")
        self.assertIsNotNone(g.score)
        self.assertLess(core._average(g.score), core.PASS_AVERAGE)

    def test_stops_after_two_retries_and_keeps_the_best(self):
        a, b, c = ({**GOOD, "spoken": f"Version {n}."} for n in "abc")
        g = self.produce(self.ai(a, score(8, 6), b, score(9, 7), c, score(8, 5)))
        self.assertEqual(len(self.model.calls), 6, "3 drafts and 3 grades, no more")
        self.assertEqual(g.output, b, "the best-scoring version")
        self.assertEqual(g.attempts, 3)
        self.assertEqual(self.model.calls[2]["user"]["fix_instructions"], ["Make the proof concrete."])

    def test_guard_block_is_sent_back_as_a_fix(self):
        cure = {**GOOD, "spoken": "This will cure your worry."}
        g = self.produce(self.ai(cure, GOOD, score(9)))
        self.assertEqual(g.output, GOOD)
        self.assertIn("cure", self.model.calls[1]["user"]["fix_instructions"][0].lower())

    def test_sensitive_topic_needs_the_crisis_line(self):
        line = crisis.short_line()
        ok = {**GOOD, "caption": "Comment CALM. " + line}
        ai = self.ai(GOOD, ok, score(9))
        # A sensitive script needs the crisis line in its caption and its end card (here the same text).
        g = ai.produce("script-engine", "script-grader", {"topic": "grief"}, "test", kind="script",
                       guard_fields=lambda o: {**fields(o), "end_card": o["caption"]}, brand=BRAND, sensitive=True)
        self.assertEqual(g.output, ok)
        self.assertEqual(core.crisis_inputs("en", True), {"crisis_line": line})
        self.assertEqual(core.crisis_inputs("en", False), {})

    def test_every_draft_blocked_is_an_error(self):
        cure = {**GOOD, "spoken": "Guaranteed cure."}
        with self.assertRaises(core.GrowthAIError):
            self.produce(self.ai(cure, cure, cure))


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class CallLogDbTests(unittest.TestCase):
    def test_log_and_account_deletion(self):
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
        q("insert into auth.users (id, email) values (%s,%s)", cid, f"gc-{cid[:8]}@clinic.test")
        q("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
               verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1','Dr X','L2',
               'verified','v5',now())""", cid)
        store.log_ai_call({"clinician_id": cid, "skill": "script-engine", "skill_version": "1.0", "model": "m",
                           "ok": True, "input_tokens": 10, "output_tokens": 5, "latency_ms": 12})
        row = q("select skill, input_tokens, ok from growth_ai_calls where clinician_id=%s", cid)[0]
        self.assertEqual((row["skill"], row["input_tokens"], row["ok"]), ("script-engine", 10, True))
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_ai_calls where clinician_id=%s", cid), [])


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "psycopg")), "app deps missing")
class NotPublicTests(unittest.TestCase):
    def test_prompt_files_are_not_reachable_from_a_url(self):
        os.environ.setdefault("DEV_MODE", "1")
        from fastapi.testclient import TestClient

        from app import main
        client = TestClient(main.app)
        for path in ("/app/growth/rules/skills/script-engine.md", "/yc-app/../app/growth/rules/skills/script-engine.md",
                     "/rules/skills/script-engine.md", "/growth/rules/ethics-guard.md"):
            r = client.get(path)
            self.assertNotIn("System prompt", r.text, path)


if __name__ == "__main__":
    unittest.main()


class OwnKeyTests(Base):
    """BYOK Scale (owner, 26 Dec 2026): a counsellor's own Gemini key does all their Growth AI work, never ours."""

    def own_ai(self, own, error=None):
        self.platform = FakeModel()               # must never be called for this counsellor
        self.errors = []

        def own_error(cid, exc):
            self.errors.append((cid, type(exc).__name__))
            return core.GrowthOwnKeyError("invalid_key", "Google did not accept your key.")
        return core.GrowthAI(self.platform, log=self.log.append,
                             own_model=lambda cid: own if cid == "byok" else None, own_error=error or own_error)

    def test_their_own_model_writes_and_ours_is_not_used(self):
        own = FakeModel(GOOD)
        own.model = "gemini-own"
        out = self.own_ai(own).generate("script-engine", {}, "test", brand=BRAND, cid="byok")
        self.assertEqual(out["keyword"], "CALM")
        self.assertEqual((len(own.calls), self.platform.calls), (1, []))
        self.assertEqual(self.log[-1]["model"], "own:gemini-own", "logged as their key, so it costs us nothing")

    def test_others_still_use_ours(self):
        own = FakeModel()
        ai = self.own_ai(own)
        self.platform.answers.append(GOOD)
        ai.generate("script-engine", {}, "test", brand=BRAND, cid="someone-else")
        self.assertEqual((len(self.platform.calls), own.calls), (1, []))

    def test_a_failing_own_key_stops_with_its_reason_and_never_falls_back(self):
        class Broken(FakeModel):
            def run_structured(self, *a, **kw):
                raise RuntimeError("401 from Google")
        ai = self.own_ai(Broken())
        with self.assertRaises(core.GrowthOwnKeyError) as ctx:
            ai.produce("script-engine", "script-grader", {}, "test", kind="script",
                       guard_fields=lambda o: {"spoken": o["spoken"]}, brand=BRAND, cid="byok")
        self.assertEqual(ctx.exception.code, "invalid_key")
        self.assertIn("Google", ctx.exception.message)
        self.assertEqual(self.platform.calls, [], "never our key instead")
        self.assertEqual(self.errors, [("byok", "RuntimeError")])

    def test_a_missing_own_key_is_asked_for_before_any_call(self):
        def needs_key(cid):
            raise core.GrowthOwnKeyError("not_configured", "Add your Gemini key first.")
        ai = core.GrowthAI(FakeModel(GOOD), own_model=needs_key)
        with self.assertRaises(core.GrowthOwnKeyError):
            ai.generate("script-engine", {}, "test", brand=BRAND, cid="byok")
        self.assertEqual(ai.model.calls, [])

    def test_own_key_calls_cost_us_nothing_in_the_usage_figures(self):
        from app.growth import usage
        self.assertEqual(usage.cost_inr("own:gemini-3.8-flash", 10_000, 10_000), 0)
        self.assertGreater(usage.cost_inr("gemini-3.8-flash", 10_000, 10_000), 0)
