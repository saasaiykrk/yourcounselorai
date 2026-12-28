"""Counsellors outside India (owner, 28 Dec 2026): a licence from outside India, the country's crisis numbers on the
clinical card, and the counsellor's own numbers. Parts need the app's dependencies, one part a real Postgres
(TEST_DATABASE_URL, migration 040); those are skipped without them."""
import importlib.util
import os
import unittest
import uuid
from unittest import mock

from app import crisis_card

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "psycopg"))
URL = os.environ.get("TEST_DATABASE_URL", "")

if HAVE_DEPS:
    os.environ["DEV_MODE"] = "1"
    from fastapi.testclient import TestClient

    from app import db, main

ME = {"Authorization": "Bearer dev-L2"}
ABROAD = {"full_name": "Dr Sample Clinician", "gender": "female", "age": 34, "role": "psychologist",
          "registration_body": "OTHER", "registration_authority": "  Dubai Health Authority (DHA) ",
          "registration_number": "DHA-12345", "consent_version": "beta-draft-1", "country": "AE"}


class CrisisCardTests(unittest.TestCase):
    def test_india_and_no_country_use_the_clinical_register_in_the_app(self):
        for country in ("IN", None):
            self.assertEqual(crisis_card.country_lines(country)["source"], "india")
            self.assertEqual(crisis_card.country_lines(country)["lines"], [])

    def test_a_listed_country_gets_its_own_lines_emergency_first(self):
        ae = crisis_card.country_lines("AE")
        self.assertEqual((ae["source"], ae["country_name"]), ("listed", "United Arab Emirates"))
        self.assertEqual(ae["lines"], [{"service": "Emergency", "number": "999"},
                                       {"service": "National mental support line", "number": "800 4673"}])
        self.assertEqual([l["number"] for l in crisis_card.country_lines("US")["lines"]], ["911", "988"])
        self.assertEqual(crisis_card.country_lines("KW")["lines"], [{"service": "Emergency", "number": "112"}],
                         "emergency number only where no crisis line is confirmed")

    def test_a_country_not_listed_gets_no_numbers_and_never_indias(self):
        jp = crisis_card.country_lines("JP")
        self.assertEqual((jp["source"], jp["lines"]), ("unlisted", []))
        self.assertNotIn("14416", str(jp))

    def test_own_numbers_are_checked(self):
        ok = crisis_card.clean_own([{"service": "  Dubai  Community Health ", "number": "+971 4 519 2519"}])
        self.assertEqual(ok, [{"service": "Dubai Community Health", "number": "+971 4 519 2519"}])
        self.assertEqual(crisis_card.clean_own([]), [])
        for bad in ([{"service": "X", "number": "999"}], [{"service": "Line", "number": "call me"}],
                    [{"service": "Line", "number": "12"}], [{"service": "Line", "number": "1" * 16}],
                    [{"service": "Line", "number": "999"}] * 4, "999", [["Line", "999"]]):
            with self.assertRaises(crisis_card.OwnLinesError, msg=bad):
                crisis_card.clean_own(bad)

    def test_an_error_never_repeats_what_was_typed(self):
        with self.assertRaises(crisis_card.OwnLinesError) as e:
            crisis_card.clean_own([{"service": "Line", "number": "98765abc"}])
        self.assertNotIn("98765", str(e.exception))


@unittest.skipUnless(HAVE_DEPS, "fastapi/httpx/psycopg not installed")
class AbroadApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.saved = dict(main._DEV_CLINICIAN)

    def tearDown(self):
        main._DEV_CLINICIAN.clear()
        main._DEV_CLINICIAN.update(self.saved)

    def post(self, body):
        with mock.patch.object(main.db, "upsert_clinician_profile") as save, \
                mock.patch.object(main.db, "get_clinician", return_value={"verification_status": "pending"}):
            r = self.client.post("/v1/profile", headers=ME, json=body)
        return r, save

    def test_a_licence_from_outside_india_needs_the_body_and_the_number(self):
        r, save = self.post(ABROAD)
        self.assertEqual(r.status_code, 200, r.text)
        saved = save.call_args.args[1]
        self.assertEqual((saved["registration_body"], saved["registration_authority"], saved["registration_number"]),
                         ("OTHER", "Dubai Health Authority (DHA)", "DHA-12345"))
        for missing in ("registration_authority", "registration_number"):
            r, save = self.post({k: v for k, v in ABROAD.items() if k != missing})
            self.assertEqual(r.status_code, 422, missing)
            save.assert_not_called()

    def test_an_indian_registration_keeps_no_licensing_body(self):
        r, save = self.post({**ABROAD, "registration_body": "RCI", "country": "IN"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(save.call_args.args[1]["registration_authority"])

    def test_a_new_licensing_body_sends_it_back_for_verification(self):
        main._DEV_CLINICIAN.update(full_name="Dr Old", gender="female", age_at_registration=34, role="psychologist",
                                   registration_body="OTHER", registration_number="DHA-12345",
                                   registration_authority="Dubai Health Authority (DHA)", country="AE")
        body = {k: v for k, v in ABROAD.items() if k != "consent_version"}
        r = self.client.patch("/v1/profile", headers=ME, json={**body, "registration_authority": "DOH Abu Dhabi"})
        self.assertEqual(r.json(), {"verification_status": "pending", "reverify": True})
        self.assertIsNone(main._DEV_CLINICIAN["level"], "the level comes only from an admin's check (rule 7)")

    def test_me_carries_the_card_for_the_counsellors_country(self):
        main._DEV_CLINICIAN.update(country="AE", own_crisis_lines=[])
        card = self.client.get("/v1/me", headers=ME).json()["crisis"]
        self.assertEqual((card["source"], card["lines"][0], card["own"]),
                         ("listed", {"service": "Emergency", "number": "999"}, []))

    def test_own_numbers_are_saved_and_shown(self):
        main._DEV_CLINICIAN.update(country="AE", own_crisis_lines=[])
        r = self.client.put("/v1/me/crisis-lines", headers=ME,
                            json={"lines": [{"service": "Local clinic line", "number": "04 123 4567"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get("/v1/me", headers=ME).json()["crisis"]["own"],
                         [{"service": "Local clinic line", "number": "04 123 4567"}])
        bad = self.client.put("/v1/me/crisis-lines", headers=ME, json={"lines": [{"service": "x", "number": "1"}]})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(self.client.put("/v1/me/crisis-lines", headers=ME, json={"lines": []}).status_code, 200)


@unittest.skipUnless(HAVE_DEPS and URL, "TEST_DATABASE_URL not set")
class AbroadDbTests(unittest.TestCase):
    def setUp(self):
        db._DSN = URL
        import psycopg
        self.cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (self.cid, f"a-{self.cid[:8]}@test"))

    def test_licence_and_own_numbers_round_trip(self):
        p = {**ABROAD, "registration_authority": "Dubai Health Authority (DHA)", "mobile": "+971501234567"}
        db.upsert_clinician_profile(self.cid, p)
        row = db.get_clinician(self.cid)
        self.assertEqual((row["registration_body"], row["registration_authority"], row["country"], row["level"]),
                         ("OTHER", "Dubai Health Authority (DHA)", "AE", None))
        self.assertTrue(db.set_own_crisis_lines(self.cid, [{"service": "Local line", "number": "04 123 4567"}]))
        self.assertEqual(db.get_clinician(self.cid)["own_crisis_lines"],
                         [{"service": "Local line", "number": "04 123 4567"}])
        edit = {**p, "registration_authority": "DOH Abu Dhabi"}
        self.assertEqual(db.update_clinician_profile(self.cid, edit)["reverify"], True)
        self.assertFalse(db.set_own_crisis_lines(str(uuid.uuid4()), []), "no registration, nothing saved")


if __name__ == "__main__":
    unittest.main()
