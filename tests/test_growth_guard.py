"""Growth Studio's Ethics Guard (app/growth/guard.py, app/growth/crisis.py, app/growth/rules/): every rule in
growth-studio-kit/phase-1/P1-12's acceptance checks, crisis numbers only from the register (CLAUDE.md rule 8), no
identifier values returned (rule 5), the check endpoints, and the audit log in Postgres (TEST_DATABASE_URL)."""
import base64
import importlib.util
import json
import os
import pathlib
import re
import unittest
import uuid

from app.growth import crisis, guard
from app.growth.store import MemoryStore

ROOT = pathlib.Path(__file__).resolve().parents[1]
BRAND = {"display_name": "Meera Shah", "qualification": "M.A. Clinical Psychology", "city": "Pune",
         "whatsapp": "+919876543210", "instagram_handle": "meera.shah"}


def rules_of(result):
    return {f.rule for f in result.blocks}, {f.rule for f in result.warnings}


class CrisisRegisterTests(unittest.TestCase):
    def test_numbers_come_from_the_register(self):
        n = crisis.numbers()
        self.assertEqual(n["telemanas"][0], "14416")
        self.assertEqual(n["emergency"], ["112"])
        self.assertEqual(n["child"], ["1098"])
        self.assertNotIn("1800-599-0019", crisis.all_numbers(), "struck-through rows (KIRAN) are not listed")

    def test_lines_are_built_from_the_register(self):
        self.assertEqual(crisis.short_line("en"), "In crisis? Call Tele-MANAS 14416 (free, 24x7) or 112.")
        self.assertIn("14416", crisis.short_line("hi"))
        self.assertIn("14416", crisis.short_line("hinglish"))
        d = crisis.disclaimer("Meera Shah")
        self.assertTrue(d.startswith("Prepared with AI assistance and reviewed by Meera Shah."))
        self.assertIn(crisis.short_line(), d)
        self.assertEqual(crisis.footer(), "Not for emergencies. " + crisis.short_line())

    def test_growth_skill_files_carry_no_number_outside_the_register(self):
        # CLAUDE.md rule 8: crisis numbers come only from crisis-resources.md. The rule files that carry crisis text
        # are checked number by number; the prompts (which hold examples such as "3.4M -> 3400000") on every line
        # that mentions a helpline, crisis, emergency or a call.
        crisis_words = re.compile(r"helpline|crisis|emergency|tele-?manas|call|dial|हेल्पलाइन|संकट|कॉल", re.I)
        strict = {"ethics-guard.md", "guard-lists.json", "platform-rules.md"}
        for path in (ROOT / "app" / "growth" / "rules").rglob("*"):
            if not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if path.name not in strict and not crisis_words.search(line):
                    continue
                for num in re.findall(r"(?<![\d.\-])\d[\d-]{2,14}\d(?![\d-]|\.\d)", line):
                    digits = num.replace("-", "")
                    if re.fullmatch(r"\d{1,3}-\d{1,3}", num):       # a range such as 0-100, never a helpline
                        continue
                    if len(digits) >= 3 and not re.fullmatch(r"(19|20)\d\d|[1-9]\d{0,3}", digits):
                        self.assertIn(num, crisis.all_numbers(), f"{path.name}: {num}")

    def test_the_number_check_still_catches_a_helpline(self):
        line = "In crisis? Call the helpline 1800-599-0019."
        found = re.findall(r"(?<![\d.\-])\d[\d-]{2,14}\d(?![\d-]|\.\d)", line)
        self.assertEqual(found, ["1800-599-0019"])
        self.assertNotIn(found[0], crisis.all_numbers())


class GuardTests(unittest.TestCase):
    def test_every_review_reply_phrase_is_caught(self):
        for phrase in guard.rules()["review_reply_block"]["phrases"]:
            r = guard.check("review_reply", {"text": f"Thank you. {phrase.capitalize()} matter to us."}, brand=BRAND)
            self.assertIn("2.review_relationship", rules_of(r)[0], phrase)

    def test_a_safe_review_reply_passes(self):
        r = guard.check("review_reply", {"text": "Thank you for the feedback. We take every piece of feedback "
                                                 "seriously; please contact the practice for any concern."}, brand=BRAND)
        self.assertFalse(r.block, r.to_json())

    def test_cure_and_guarantee_claims_are_blocked_in_every_language(self):
        for text in ("This will cure your anxiety.", "Guaranteed calm in a week.", "100% results.",
                     "In 7 days you will feel new.", "Best psychologist in Pune.", "यह पक्का इलाज है।",
                     "Ye pakka ilaaj hai.", "हमेशा के लिए ठीक हो जाएँ"):
            self.assertIn("3.claim", rules_of(guard.check("script", {"spoken": text}, brand=BRAND))[0], text)

    def test_whole_words_only(self):
        r = guard.check("script", {"spoken": "Feeling insecure is common. Accuracy matters."}, brand=BRAND)
        self.assertNotIn("3.claim", rules_of(r)[0])

    def test_testimonials_diagnosis_and_safe_messaging(self):
        cases = {"My client said this changed her life.": "2.testimonial",
                 "You have ADHD if you lose your keys.": "3.diagnose_viewer",
                 "He committed suicide last year.": "4.safe_messaging",
                 "Leave us a review on Google!": "2.ask_review"}
        for text, rule in cases.items():
            self.assertIn(rule, rules_of(guard.check("script", {"spoken": text}, brand=BRAND))[0], text)

    def test_warnings_can_be_fixed(self):
        self.assertIn("3.unsourced_stat", rules_of(guard.check("script", {"spoken": "70% of couples fight about money."}))[1])
        self.assertNotIn("3.unsourced_stat",
                         rules_of(guard.check("script", {"spoken": "70% of couples fight about money, according to a "
                                                                   "2023 survey."}))[1])
        self.assertIn("5.dual_relationship", rules_of(guard.check("script", {"spoken": "DM me your problem."}))[1])

    def test_google_rules(self):
        post = guard.check("gmb_post", {"text": "New workshop this Saturday. Call 98765 12345 to join."}, brand=BRAND)
        self.assertIn("platform.gmb_phone", rules_of(post)[0])
        desc = guard.check("gmb_description", {"text": "Couples counselling in Pune. See https://example.in"},
                           brand=BRAND)
        self.assertIn("platform.gmb_url", rules_of(desc)[0])
        self.assertIn("platform.length", rules_of(guard.check("gmb_description", {"text": "a" * 751}))[0])
        self.assertIn("platform.length", rules_of(guard.check("bio", {"text": "a" * 151}))[0])
        self.assertFalse(guard.check("bio", {"text": "a" * 150}).block)

    def test_sensitive_topic_needs_the_crisis_line_and_a_gentle_hook(self):
        fields = {"spoken": "Grief after a loss can feel endless.", "caption": "Comment HOPE.", "end_card": "Comment HOPE"}
        r = guard.check("script", fields, sensitive=True, hook_family="shocking", brand=BRAND)
        blocks = [(f.rule, f.field) for f in r.blocks]
        self.assertIn(("4.crisis_line", "caption"), blocks)
        self.assertIn(("4.crisis_line", "end_card"), blocks)
        self.assertIn(("4.hook_family", "hook"), blocks)
        line = crisis.short_line()
        ok = guard.check("script", {**fields, "caption": "Comment HOPE. " + line, "end_card": line},
                         sensitive=True, hook_family="storytelling", brand=BRAND)
        self.assertFalse(ok.block, ok.to_json())

    def test_a_helpline_number_not_in_the_register_is_blocked(self):
        r = guard.check("script", {"caption": "In crisis? Call the helpline 1800-599-0019."}, brand=BRAND)
        self.assertIn("4.crisis_number", rules_of(r)[0])
        ok = guard.check("script", {"caption": "Questions? Call me on +919876543210. " + crisis.short_line()},
                         brand=BRAND)
        self.assertNotIn("4.crisis_number", rules_of(ok)[0], "the counsellor's own number and the register's are fine")

    def test_handout_disclaimer_is_mandatory_and_exact(self):
        base = {"next_step_panel": "Book a free call."}
        self.assertIn("6.disclaimer", rules_of(guard.check("handout", base, brand=BRAND))[0])
        changed = crisis.disclaimer("Meera Shah").replace("not therapy", "therapy")
        self.assertIn("6.disclaimer", rules_of(guard.check("handout", {**base, "disclaimer": changed}, brand=BRAND))[0])
        ok = guard.check("handout", {**base, "disclaimer": crisis.disclaimer("Meera Shah")}, brand=BRAND)
        self.assertFalse(ok.block, ok.to_json())

    def test_client_identifiers_block_without_their_values(self):
        r = guard.check("script", {"spoken": "Mrs. Kavita Rao called me from 98123 45678 at kavita@mail.com."},
                        brand=BRAND)
        finding = next(f for f in r.blocks if f.rule == "1.identifiers")
        dumped = json.dumps(r.to_json())
        for value in ("Kavita", "98123", "kavita@mail.com"):
            self.assertNotIn(value, dumped, "identifier values are never returned")
        self.assertIn("phone", finding.message)

    def test_the_counsellors_own_details_are_not_identifiers(self):
        r = guard.check("script", {"caption": "Meera Shah, M.A. Clinical Psychology, Pune. WhatsApp +919876543210, "
                                              "@meera.shah"}, brand=BRAND)
        self.assertNotIn("1.identifiers", rules_of(r)[0], r.to_json())

    def test_every_list_entry_matches_itself(self):
        r = guard.rules()
        for rule in r["_block"] + r["_warn"] + [r["_review"]]:
            for phrase, rx in zip(rule.get("phrases", []), rule["_res"]):
                self.assertTrue(rx.search(f"x {phrase} x"), phrase)

    def test_unknown_kind_is_an_error(self):
        with self.assertRaises(ValueError):
            guard.check("tweet", {"text": "hi"})


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
FULL = {"display_name": "Meera Shah", "qualification": "M.A. Clinical Psychology", "specialties": ["relationship"],
        "languages": ["en"], "city": "Pune", "colour_primary": "#6A11BA", "colour_accent": "#E83C7D",
        "whatsapp": "+919876543210", "offer": "Free 15-minute discovery call", "tone": "warm"}


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class CheckApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import api
        self.store = MemoryStore()
        self.store.set_enabled(True, "admin")
        app = FastAPI()
        api.install(app, self.store, lambda: {"id": "c1"}, lambda: {"id": "admin"}, lambda s: s if s.startswith("+") else None)
        self.client = TestClient(app)

    def complete_kit(self):
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})

    def test_needs_a_complete_brand_kit(self):
        r = self.client.post("/v1/growth/check", json={"kind": "script", "fields": {"spoken": "hi"}})
        self.assertEqual(r.status_code, 409)

    def test_check_returns_blocks_and_logs_rule_ids_only(self):
        self.complete_kit()
        r = self.client.post("/v1/growth/check", json={"kind": "script", "fields": {
            "spoken": "This will cure you. 70% of people agree.", "caption": "Comment CALM"}})
        body = r.json()
        self.assertTrue(body["block"])
        self.assertEqual({b["rule"] for b in body["blocks"]}, {"3.claim"})
        self.assertEqual({w["rule"] for w in body["warnings"]}, {"3.unsourced_stat"})
        self.assertEqual(sorted((e["rule"], e["action"]) for e in self.store.guard_log),
                         [("3.claim", "blocked"), ("3.unsourced_stat", "warned")])
        self.assertNotIn("cure you", json.dumps(self.store.guard_log))

    def test_only_warnings_can_be_dismissed(self):
        self.complete_kit()
        self.assertEqual(self.client.post("/v1/growth/check/dismiss",
                                          json={"kind": "script", "rules": ["3.claim"]}).status_code, 422)
        self.assertEqual(self.client.post("/v1/growth/check/dismiss",
                                          json={"kind": "script", "rules": ["3.unsourced_stat"]}).json(), {"ok": True})
        self.assertEqual(self.store.guard_log[-1]["action"], "dismissed")

    def test_bad_requests(self):
        self.complete_kit()
        self.assertEqual(self.client.post("/v1/growth/check", json={"kind": "tweet", "fields": {}}).status_code, 422)
        self.assertEqual(self.client.post("/v1/growth/check", json={
            "kind": "script", "fields": {"spoken": "a" * 30001}}).status_code, 422)


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class GuardLogDbTests(unittest.TestCase):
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
        q("insert into auth.users (id, email) values (%s,%s)", cid, f"gg-{cid[:8]}@clinic.test")
        q("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
               verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1','Dr X','L2',
               'verified','v5',now())""", cid)
        store.log_guard(cid, "script", [("3.claim", "blocked"), ("3.unsourced_stat", "warned")], "0.1.0")
        rows = q("select rule, action, rules_version from growth_guard_log where clinician_id=%s order by rule", cid)
        self.assertEqual([(r["rule"], r["action"]) for r in rows], [("3.claim", "blocked"), ("3.unsourced_stat", "warned")])
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_guard_log where clinician_id=%s", cid), [])


if __name__ == "__main__":
    unittest.main()
