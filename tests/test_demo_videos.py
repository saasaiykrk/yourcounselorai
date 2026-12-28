"""Demo videos (owner, 28 Dec 2026): the admin's links, who sees which video, /v1/me and the Postgres store.
Parts need the app's dependencies or a real Postgres (TEST_DATABASE_URL, migration 040); those are skipped without."""
import importlib.util
import os
import unittest
import uuid

from app import demo_videos

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("fastapi", "httpx"))
URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None

EN = "https://youtu.be/english-demo"
HI = "https://youtu.be/hindi-demo"
INTL = "https://youtu.be/international-demo"
ALL = {"india_en": {"url": EN, "minutes": 8}, "india_hi": {"url": HI, "minutes": "10"}, "intl": {"url": INTL}}


class CleanTests(unittest.TestCase):
    def test_links_and_minutes_are_kept_and_an_empty_link_removes_a_video(self):
        v = demo_videos.clean({**ALL, "intl": {"url": "  "}})
        self.assertEqual(v, {"india_en": {"url": EN, "minutes": 8}, "india_hi": {"url": HI, "minutes": 10}})

    def test_only_full_https_links_known_videos_and_sensible_minutes(self):
        for bad in ({"india_en": {"url": "http://youtu.be/x"}}, {"india_en": {"url": "youtu.be/x"}},
                    {"india_en": {"url": "https://a b.com/x"}}, {"india_en": {"url": "https://x.com/" + "a" * 600}},
                    {"other": {"url": EN}}, {"india_en": {"url": EN, "minutes": 0}},
                    {"india_en": {"url": EN, "minutes": "eight"}}):
            with self.assertRaises(demo_videos.VideoError, msg=bad):
                demo_videos.clean(bad)

    def test_india_sees_english_and_hindi_and_everyone_else_the_international_video(self):
        v = demo_videos.clean(ALL)
        self.assertEqual([x["label"] for x in demo_videos.for_country(v, "IN")], ["English", "Hindi"])
        self.assertEqual([x["url"] for x in demo_videos.for_country(v, None)], [EN, HI])
        for country in ("AE", "us"):
            self.assertEqual(demo_videos.for_country(v, country),
                             [{"key": "intl", "label": "English", "url": INTL, "minutes": None}])

    def test_nothing_until_the_admin_adds_a_link(self):
        self.assertEqual(demo_videos.for_country({}, "IN"), [])
        self.assertEqual(demo_videos.for_country(demo_videos.clean({"india_en": {"url": EN}}), "AE"), [])


@unittest.skipUnless(HAVE_DEPS, "needs fastapi")
class AdminApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient

        from app.growth import api
        from app.growth.store import MemoryStore

        self.store = MemoryStore()
        app = FastAPI()

        def admin(x_who: str = "c1"):
            if x_who != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin"}

        api.install(app, self.store, lambda: {"id": "c1"}, admin, lambda p: p)
        self.client = TestClient(app)

    def test_only_admins_set_the_links_and_bad_links_are_refused(self):
        self.assertEqual(self.client.put("/v1/admin/demo-videos", json={"videos": ALL}).status_code, 403)
        r = self.client.put("/v1/admin/demo-videos", params={"x_who": "admin"},
                            json={"videos": {"india_en": {"url": "http://x"}}})
        self.assertEqual(r.status_code, 422)
        self.assertIn("https", r.json()["detail"])
        r = self.client.put("/v1/admin/demo-videos", params={"x_who": "admin"}, json={"videos": ALL})
        self.assertEqual(r.status_code, 200, r.text)
        got = self.client.get("/v1/admin/demo-videos", params={"x_who": "admin"}).json()
        self.assertEqual(got["videos"]["india_hi"], {"url": HI, "minutes": 10})
        self.assertEqual(set(got["keys"]), {"india_en", "india_hi", "intl"})


@unittest.skipUnless(HAVE_DEPS and importlib.util.find_spec("psycopg"), "needs the app's dependencies")
class MeTests(unittest.TestCase):
    def test_me_carries_the_videos_for_the_counsellors_country(self):
        os.environ["DEV_MODE"] = "1"
        from fastapi.testclient import TestClient

        from app import main
        saved = main.GROWTH.demo_videos()
        try:
            main.GROWTH.set_demo_videos(demo_videos.clean(ALL), "admin")
            me = TestClient(main.app).get("/v1/me", headers={"Authorization": "Bearer dev-L2"}).json()
            self.assertEqual([v["key"] for v in me["demo_videos"]], ["india_en", "india_hi"])
        finally:
            main.GROWTH.set_demo_videos(saved, "admin")


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class DbStoreTests(unittest.TestCase):
    def test_links_are_saved_and_the_change_is_audited_without_the_links(self):
        import psycopg
        from psycopg.rows import dict_row

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        store = DbStore(db._conn)
        cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (cid, f"d-{cid[:8]}@clinic.test"))
            c.execute("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
                           verification_status, consent_version, consent_at, is_admin)
                         values (%s,'psychologist','RCI','A1','Dr Sample Admin','L2','verified','v5',now(), true)""",
                      (cid,))
        saved = store.demo_videos()
        try:
            store.set_demo_videos(demo_videos.clean(ALL), cid)
            self.assertEqual(store.demo_videos()["india_en"], {"url": EN, "minutes": 8})
            with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
                row = c.execute("""select detail from admin_audit where actor_id=%s and action='demo_videos'
                                   order by created_at desc limit 1""", (cid,)).fetchone()
            self.assertEqual(row["detail"], {"videos": ["india_en", "india_hi", "intl"]})
        finally:
            store.set_demo_videos(saved, cid)


if __name__ == "__main__":
    unittest.main()
