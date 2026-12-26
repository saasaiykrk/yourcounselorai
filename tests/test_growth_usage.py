"""Admin → Growth Studio usage: totals, daily chart, per counsellor, failures; estimated cost; admins only;
no content. The database query is checked against a real Postgres when TEST_DATABASE_URL is set."""
import importlib.util
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from app.growth import usage
from app.growth.store import MemoryStore

NOW = datetime(2026, 12, 15, 6, 0, tzinfo=timezone.utc)          # 11:30 IST


def call(cid, ok=True, i=10_000, o=4_000, days=0, model="gemini-3.8-flash", skill="script-engine"):
    return {"clinician_id": cid, "skill": skill, "model": model, "ok": ok, "input_tokens": i, "output_tokens": o,
            "created_at": NOW - timedelta(days=days)}


class SummaryTests(unittest.TestCase):
    def test_cost_is_estimated_from_tokens_and_prices(self):
        self.assertAlmostEqual(usage.cost_inr("gemini-3.8-flash", 1_000_000, 1_000_000), (0.75 + 3.75) * 88)
        self.assertAlmostEqual(usage.cost_inr("unknown", 1_000_000, 0), 4.0 * 88, msg="unknown models priced high")

    def test_totals_daily_counsellors_and_failures(self):
        calls = [call("a"), call("a", ok=False, i=0, o=0), call("b", days=3), call("b", days=40)]
        scripts = [{"clinician_id": "a", "created_at": NOW}, {"clinician_id": "b", "created_at": NOW - timedelta(days=3)}]
        guides = [{"clinician_id": "a", "created_at": NOW}]
        out = usage.summary(calls, scripts, guides, {"a": {"name": "Dr A", "email": "a@x"}}, days=30, now=NOW)
        t = out["totals"]
        self.assertEqual((t["today"]["scripts"], t["today"]["guides"], t["today"]["ai_calls"], t["today"]["failed"]),
                         (1, 1, 2, 1))
        self.assertEqual((t["week"]["ai_calls"], t["month"]["ai_calls"]), (3, 3), "a 40-day-old call is outside")
        self.assertAlmostEqual(t["week"]["cost_inr"], round(2 * usage.cost_inr("gemini-3.8-flash", 10_000, 4_000), 2))
        self.assertEqual(len(out["daily"]), 30)
        self.assertEqual(out["daily"][-1]["day"], "2026-12-15")
        self.assertEqual(out["daily"][-1]["scripts"], 1)
        a = next(r for r in out["counsellors"] if r["clinician_id"] == "a")
        self.assertEqual((a["name"], a["scripts"], a["guides"], a["ai_calls"], a["failed"]), ("Dr A", 1, 1, 2, 1))
        self.assertEqual([f["name"] for f in out["failures"]], ["Dr A"])
        self.assertEqual(len(out["recent"]), 4)
        self.assertEqual(out["recent"][0]["name"], "Dr A")
        self.assertNotIn("script", {k for f in out["failures"] for k in f} - {"skill"}, "no content")

    def test_credit_holders_show_even_without_use(self):
        people = {"c": {"name": "Dr C", "email": "c@x", "credits_left": 48, "credits_expire": "2027-12-01T00:00:00+00:00"},
                  "d": {"name": "Dr D", "free_today_used": True}, "e": {"name": "Dr E"}}
        out = usage.summary([], [], [], people, now=NOW)
        rows = {r["clinician_id"]: r for r in out["counsellors"]}
        self.assertEqual(set(rows), {"c", "d"}, "no credits and no use: not listed")
        self.assertEqual((rows["c"]["credits_left"], rows["c"]["free_today_used"]), (48, False))
        self.assertTrue(rows["d"]["free_today_used"])


TEXT_KEYS = {"script", "handout", "title", "caption", "hooks", "beats", "points", "text", "source_key", "outputs"}


def own_and_ai(store):
    ai = store.create_script("c1", {"topic_id": "ANX-001", "topic_version": 1, "hook_family": "question",
                                    "language": "hi", "keyword": "CALM", "script": {"title": "A private title"}})
    own = store.create_script("c2", {"topic_id": "OWN-000", "topic_version": 0, "hook_family": "own",
                                     "language": "en", "keyword": "MINE", "script": {"title": "My words"}})
    store.save_handout("c1", {"script_id": ai["id"], "keyword": "CALM", "language": "hi",
                              "handout": {"title": "Guide text"}, "pages": 2})
    return ai, own


class ActivityTests(unittest.TestCase):
    """Owner, 26 Dec 2026: the admin sees every script, guide and video edit: who, AI or own, date and time; no text."""

    def test_every_script_and_guide_with_who_and_when_but_no_text(self):
        store = MemoryStore()
        ai, own = own_and_ai(store)
        out = usage.activity(*store.activity_rows(7), days=7)
        self.assertEqual(out["counts"], {"script": 2, "guide": 1, "video": 0, "own_scripts": 1})
        by = {(r["kind"], r["id"]): r for r in out["rows"]}
        self.assertFalse(by[("script", ai["id"])]["own"])
        self.assertTrue(by[("script", ai["id"])]["guide"], "a PDF was made from it")
        self.assertTrue(by[("script", own["id"])]["own"])
        self.assertFalse(by[("script", own["id"])]["guide"])
        self.assertEqual(by[("script", ai["id"])]["language"], "hi")
        self.assertTrue(all(r["at"] for r in out["rows"]), "every row has its date and time")
        self.assertEqual(out["rows"], sorted(out["rows"], key=lambda r: r["at"], reverse=True), "newest first")
        for r in out["rows"]:
            self.assertFalse(TEXT_KEYS & set(r), f"no content in the admin list: {r}")
        self.assertNotIn("A private title", repr(out))
        self.assertNotIn("Guide text", repr(out))

    def test_old_rows_are_left_out(self):
        store = MemoryStore()
        ai, _ = own_and_ai(store)
        store._scripts[ai["id"]]["created_at"] -= timedelta(days=10)
        ids = {r["id"] for r in usage.activity(*store.activity_rows(7), days=7)["rows"] if r["kind"] == "script"}
        self.assertNotIn(ai["id"], ids)


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class RouteTests(unittest.TestCase):
    def test_activity_is_admins_only(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient

        from app.growth import api
        store = MemoryStore()
        own_and_ai(store)
        app = FastAPI()

        def admin(x_who: str = "c1"):
            if x_who != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin"}
        api.install(app, store, lambda: {"id": "c1"}, admin, lambda s: s)
        client = TestClient(app)
        self.assertEqual(client.get("/v1/admin/growth/activity").status_code, 403)
        r = client.get("/v1/admin/growth/activity", params={"x_who": "admin", "days": 500}).json()
        self.assertEqual((r["days"], r["counts"]["script"]), (90, 2), "at most 90 days")

    def test_admins_only_and_shape(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient

        from app.growth import api
        store = MemoryStore()
        store.log_ai_call({"clinician_id": "c1", "skill": "script-engine", "skill_version": "1", "model":
                           "gemini-3.8-flash", "ok": True, "input_tokens": 100, "output_tokens": 50})
        app = FastAPI()

        def admin(x_who: str = "c1"):
            if x_who != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin"}
        api.install(app, store, lambda: {"id": "c1"}, admin, lambda s: s)
        client = TestClient(app)
        self.assertEqual(client.get("/v1/admin/growth/usage").status_code, 403)
        r = client.get("/v1/admin/growth/usage", params={"x_who": "admin"}).json()
        self.assertEqual(r["totals"]["today"]["ai_calls"], 1)
        self.assertEqual(set(r), {"totals", "daily", "counsellors", "failures", "recent", "prices"})


URL = os.environ.get("TEST_DATABASE_URL", "")


@unittest.skipUnless(URL and importlib.util.find_spec("psycopg"), "TEST_DATABASE_URL not set")
class DbTests(unittest.TestCase):
    def test_usage_rows_from_the_database(self):
        import psycopg

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"u-{cid[:6]}@test"))
            c.execute("""insert into clinicians (id, role, registration_body, level, verification_status,
                           consent_version, full_name) values (%s,'psychologist','RCI','L2','verified','v1','Dr U')""",
                      (cid,))
            c.execute("""insert into entitlements (clinician_id, plan, credits_total, credits_used, expires_at)
                         values (%s,'growth_pack',50,2, now() + interval '300 days')""", (cid,))
            c.execute("""insert into growth_daily_use (clinician_id, day, request_key)
                         values (%s, (now() at time zone 'Asia/Kolkata')::date, 'k1')""", (cid,))
        store = DbStore(db._conn)
        store.log_ai_call({"clinician_id": cid, "skill": "guide-engine", "skill_version": "3", "model":
                           "gemini-3.8-flash", "ok": True, "input_tokens": 1000, "output_tokens": 500})
        calls, scripts, guides, people = store.usage_rows(30)
        self.assertTrue(any(str(c["clinician_id"]) == cid for c in calls))
        self.assertEqual(people[cid]["name"], "Dr U")
        out = usage.summary(calls, scripts, guides, people)
        me = next(r for r in out["counsellors"] if r["clinician_id"] == cid)
        self.assertEqual((me["ai_calls"], me["credits_left"], me["free_today_used"]), (1, 48, True))
        self.assertIsNotNone(me["credits_expire"])

    def test_activity_rows_from_the_database(self):
        import json

        import psycopg

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"a-{cid[:6]}@test"))
            c.execute("""insert into clinicians (id, role, registration_body, level, verification_status,
                           consent_version, full_name) values (%s,'psychologist','RCI','L2','verified','v1','Dr Act')""",
                      (cid,))
            sid = c.execute("""insert into growth_scripts (clinician_id, topic_id, topic_version, hook_family, language,
                                 keyword, script, skill_version, rules_version)
                               values (%s,'OWN-000',0,'own','hi','MINE',%s,'1','1') returning id""",
                            (cid, json.dumps({"title": "Secret words"}))).fetchone()[0]
            c.execute("""insert into growth_handouts (clinician_id, script_id, keyword, language, handout, pages,
                           skill_version, rules_version) values (%s,%s,'MINE','hi',%s,2,'1','1')""",
                      (cid, sid, json.dumps({"title": "Guide words"})))
            c.execute("insert into reel_jobs (clinician_id, status, source_key) values (%s,'done','u/x.mp4')", (cid,))
            c.execute("insert into reel_jobs (clinician_id, source_key) values (%s,'u/y.mp4')", (cid,))
        rows, people = DbStore(db._conn).activity_rows(7)
        mine = [r for r in rows if str(r["clinician_id"]) == cid]
        self.assertEqual(sorted(r["kind"] for r in mine), ["guide", "script", "video"], "an unfinished upload is not a video")
        script = next(r for r in mine if r["kind"] == "script")
        self.assertEqual((script["own"], script["guide"], script["language"]), (True, True, "hi"))
        self.assertEqual(people[cid]["name"], "Dr Act")
        out = usage.activity(rows, people, days=7)
        self.assertNotIn("Secret words", repr(out))
        self.assertNotIn("u/x.mp4", repr(out))
        self.assertTrue(all(not (TEXT_KEYS & set(r)) for r in out["rows"]))


if __name__ == "__main__":
    unittest.main()
