"""Updated terms (e.g. the pricing clause): the app asks once, the server records the version and time."""
import importlib.util
import os
import unittest
import uuid

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "psycopg"))
if HAVE_DEPS:
    os.environ["DEV_MODE"] = "1"
    from fastapi.testclient import TestClient
    from app import main
URL = os.environ.get("TEST_DATABASE_URL", "")


@unittest.skipUnless(HAVE_DEPS, "fastapi/httpx/psycopg not installed")
class ConsentRouteTests(unittest.TestCase):
    def test_version_is_checked(self):
        c = TestClient(main.app)
        h = {"Authorization": "Bearer dev-L2"}
        self.assertEqual(c.post("/v1/me/consent", json={"consent_version": "2026-12-v6"}, headers=h).status_code, 200)
        self.assertEqual(c.post("/v1/me/consent", json={"consent_version": "bad version!"}, headers=h).status_code, 422)
        self.assertIn(c.post("/v1/me/consent", json={"consent_version": "v6"}).status_code, (401, 403, 422),
                      "no sign-in, no change")


@unittest.skipUnless(HAVE_DEPS and URL, "set TEST_DATABASE_URL")
class ConsentDbTests(unittest.TestCase):
    def test_recorded_with_time(self):
        import psycopg
        from app import db
        db._DSN = URL
        cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"c-{cid[:6]}@test"))
            c.execute("""insert into clinicians (id, role, registration_body, level, verification_status,
                           consent_version) values (%s,'psychologist','RCI','L2','verified','2026-11-v5')""", (cid,))
        self.assertTrue(db.record_consent(cid, "2026-12-v6"))
        row = db.get_clinician(cid)
        self.assertEqual(row["consent_version"], "2026-12-v6")
        self.assertIsNotNone(row["consent_at"])
        self.assertFalse(db.record_consent(str(uuid.uuid4()), "2026-12-v6"))


if __name__ == "__main__":
    unittest.main()
