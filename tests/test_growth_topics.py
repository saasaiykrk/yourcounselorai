"""Growth Studio step 4, topic banks (app/growth/topics.py): the shipped banks load and follow the rules, imports reject
bad rows, "Today's 5" follows the P1-03 rotation rules, counsellors confirm a topic's 4 points before use (twice for a
sensitive topic), admins can hide a topic, and the Postgres store (TEST_DATABASE_URL)."""
import base64
import importlib.util
import os
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone

from app.growth import topics as T
from app.growth.store import MemoryStore

NOW = datetime(2026, 12, 13, 9, 0, tzinfo=timezone.utc)
ROW = {"id": "TST-001", "specialty_id": "relationship", "pillar": "Communication", "title": "Listening",
       "audience": "Couples", "pain": "Arguments go in circles", "point_1": "Lower your voice",
       "point_2": "Start with I feel", "point_3": "Reflect back", "point_4": "Use a listening checklist",
       "tool_type": "checklist", "keyword_suggestion": "LISTEN", "sensitive": "no",
       "hook_families": "storytelling;retention;shocking", "languages": "en;hi", "status": "draft", "version": "1"}


class BankTests(unittest.TestCase):
    def test_the_shipped_banks_load(self):
        bank = T.bank()
        self.assertEqual(len(bank), 1200)
        self.assertEqual(len({t.specialty_id for t in bank.values()}), 8)
        for t in bank.values():
            self.assertEqual(len(t.points), 4, t.id)
            if t.sensitive:
                self.assertTrue(set(t.hook_families) <= {"storytelling", "retention", "hppc"}, t.id)

    def test_import_rejects_bad_rows(self):
        with self.assertRaises(T.TopicBankError) as e:
            T.parse_rows([{**ROW, "point_3": ""}])
        self.assertIn("points", e.exception.problems[0])
        with self.assertRaises(T.TopicBankError) as e:
            T.parse_rows([ROW, {**ROW, "id": "TST-002"}])
        self.assertIn("keyword LISTEN already used", e.exception.problems[0])
        for bad in ({"keyword_suggestion": "listen"}, {"tool_type": "poster"}, {"specialty_id": "astrology"},
                    {"id": "T-1"}, {"hook_families": "dancing"}):
            with self.assertRaises(T.TopicBankError, msg=bad):
                T.parse_rows([{**ROW, **bad}])

    def test_sensitive_topics_keep_only_gentle_hooks(self):
        t = T.parse_rows([{**ROW, "sensitive": "yes"}])[0]
        self.assertEqual(t.hook_families, ("storytelling", "retention"))
        with self.assertRaises(T.TopicBankError):
            T.parse_rows([{**ROW, "sensitive": "yes", "hook_families": "shocking;challenge"}])

    def test_search(self):
        pool = list(T.bank().values())
        hits = T.search(pool, q="money", specialty="relationship")
        self.assertTrue(hits)
        self.assertTrue(all(t.specialty_id == "relationship" for t in hits))
        self.assertTrue(all(t.sensitive for t in T.search(pool, sensitive=True)))


def five(**kw):
    args = {"cid": "c1", "specialties": ["relationship", "counselling"], "languages": ["en"], "uses": [],
            "today": date(2026, 12, 13), "now": NOW, **kw}
    return T.todays_five(list(T.bank().values()), **args)


class TodaysFiveTests(unittest.TestCase):
    def test_five_from_my_specialties_with_an_easy_win(self):
        picks = five()
        self.assertEqual(len(picks), 5)
        self.assertTrue(all(p["specialty_id"] in ("relationship", "counselling") for p in picks))
        self.assertTrue(any(p["why"] == "easy_win" and p["tool_type"] in T.EASY_TOOLS for p in picks))
        self.assertGreaterEqual(len({p["pillar"] for p in picks}), 4, "pillars are spread")

    def test_same_all_day_different_tomorrow(self):
        self.assertEqual([p["id"] for p in five()], [p["id"] for p in five()])
        self.assertNotEqual([p["id"] for p in five()], [p["id"] for p in five(today=date(2026, 12, 14))])

    def test_topics_used_in_the_last_90_days_are_left_out(self):
        first = five()
        uses = [T.Use(p["id"], p["suggested_hook_family"], NOW - timedelta(days=10)) for p in first]
        again = five(uses=uses)
        self.assertFalse({p["id"] for p in first} & {p["id"] for p in again})
        old = [T.Use(p["id"], None, NOW - timedelta(days=91)) for p in first]
        self.assertEqual(len(five(uses=old)), 5)

    def test_hook_family_avoids_the_last_reel_and_repeats(self):
        last = T.Use("REL-001", "retention", NOW - timedelta(days=1))
        picks = five(uses=[last])
        self.assertNotIn("retention", [p["suggested_hook_family"] for p in picks if len(p["hook_families"]) > 1])
        hooks = [p["suggested_hook_family"] for p in picks]
        self.assertTrue(all(a != b for a, b in zip(hooks, hooks[1:])))

    def test_trending_and_same_city_rules(self):
        trending = {"CNS-010"}
        picks = five(trending=trending, city_recent={"CNS-010"})
        first = picks[0]
        self.assertEqual((first["id"], first["why"]), ("CNS-010", "trending"))
        self.assertTrue(first["ask_personal_line"])

    def test_sensitive_suggestions_never_get_a_shocking_hook(self):
        picks = T.todays_five([t for t in T.bank().values() if t.sensitive], cid="c9", specialties=["addiction"],
                              languages=["en"], uses=[], today=date(2026, 12, 13), now=NOW)
        self.assertTrue(picks)
        self.assertTrue(all(p["suggested_hook_family"] in ("storytelling", "retention", "hppc") for p in picks))


FULL = {"display_name": "Meera Shah", "qualification": "M.A. Clinical Psychology", "specialties": ["addiction"],
        "languages": ["en"], "city": "Pune", "colour_primary": "#6A11BA", "colour_accent": "#E83C7D",
        "whatsapp": "+919876543210", "offer": "Free 15-minute discovery call", "tone": "warm"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class TopicApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI, HTTPException
        from fastapi.testclient import TestClient

        from app.growth import api
        self.store = MemoryStore()
        self.store.set_enabled(True, "a")
        app = FastAPI()

        def admin(x_who: str = "c1"):
            if x_who != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin"}
        api.install(app, self.store, lambda: {"id": "c1"}, admin, lambda s: s)
        self.client = TestClient(app)
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})

    def test_search_defaults_to_my_specialties(self):
        r = self.client.get("/v1/growth/topics", params={"limit": 5}).json()
        self.assertEqual(r["total"], 150)
        self.assertTrue(all(t["specialty_id"] == "addiction" and not t["confirmed"] for t in r["topics"]))
        other = self.client.get("/v1/growth/topics", params={"specialty": "career", "q": "interview"}).json()
        self.assertTrue(other["total"] >= 1)

    def test_today_gives_five(self):
        r = self.client.get("/v1/growth/topics/today").json()
        self.assertEqual(len(r["topics"]), 5)

    def test_a_sensitive_topic_needs_the_second_confirmation(self):
        sensitive = self.client.get("/v1/growth/topics", params={"sensitive": "true", "limit": 1}).json()["topics"][0]
        url = f"/v1/growth/topics/{sensitive['id']}/confirm"
        r = self.client.post(url, json={})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "sensitive_ack_needed"))
        self.assertTrue(self.client.post(url, json={"sensitive_ack": True}).json()["confirmed"])
        self.assertTrue(self.client.get(f"/v1/growth/topics/{sensitive['id']}").json()["confirmed"])

    def test_a_counsellor_can_reword_the_4_points(self):
        t = self.client.get("/v1/growth/topics", params={"sensitive": "false", "limit": 1}).json()["topics"][0]
        url = f"/v1/growth/topics/{t['id']}/confirm"
        mine = ["Notice the first craving", "Name what set it off", "Wait ten minutes", "Call someone you trust"]
        r = self.client.post(url, json={"points": mine})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["points"], r.json()["points_edited"]), (mine, True))
        got = self.client.get(f"/v1/growth/topics/{t['id']}").json()
        self.assertEqual((got["points"], got["original_points"], got["points_edited"]), (mine, t["points"], True))
        # Back to the bank's points: confirming without points, or with the same ones.
        self.client.post(url, json={"points": t["points"]})
        self.assertFalse(self.client.get(f"/v1/growth/topics/{t['id']}").json()["points_edited"])
        for bad in (mine[:3], mine + ["Fifth"], ["", *mine[1:]], ["x" * 49, *mine[1:]]):
            self.assertEqual(self.client.post(url, json={"points": bad}).status_code, 422, bad)
        r = self.client.post(url, json={"points": ["Call Ravi on 9876543210", *mine[1:]]})
        self.assertEqual(r.json()["detail"]["error"], "identifiers_detected", "never client details")
        r = self.client.post(url, json={"points": ["This will cure your addiction", *mine[1:]]})
        self.assertEqual(r.json()["detail"]["error"], "points_refused")

    def test_admin_can_hide_a_topic_for_everyone(self):
        topic = self.client.get("/v1/growth/topics", params={"limit": 1}).json()["topics"][0]["id"]
        self.assertEqual(self.client.put(f"/v1/admin/growth/topics/{topic}/hidden", json={"hidden": True}).status_code,
                         403, "admins only")
        self.client.put(f"/v1/admin/growth/topics/{topic}/hidden", params={"x_who": "admin"}, json={"hidden": True})
        self.assertEqual(self.client.get(f"/v1/growth/topics/{topic}").status_code, 404)
        self.assertEqual(self.client.get("/v1/growth/topics").json()["total"], 149)
        counts = self.client.get("/v1/admin/growth/topics", params={"x_who": "admin"}).json()
        self.assertEqual((counts["specialties"]["addiction"]["hidden"], counts["hidden"]), (1, [topic]))


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class TopicDbTests(unittest.TestCase):
    def test_store_and_account_deletion(self):
        import psycopg
        from psycopg.rows import dict_row

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        store = DbStore(db._conn)

        def q(sql, *a):
            with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
                cur = c.execute(sql, a)
                return cur.fetchall() if cur.description else None

        def clinician():
            cid = str(uuid.uuid4())
            q("insert into auth.users (id, email) values (%s,%s)", cid, f"gt-{cid[:8]}@clinic.test")
            q("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
                   verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1','Dr X',
                   'L2','verified','v5',now())""", cid)
            return cid
        me, other = clinician(), clinician()
        store.confirm_topic(me, "ADD-003", 1, True)
        self.assertEqual(store.confirmations(me), {"ADD-003": 1})
        store.confirm_topic(me, "ADD-004", 1, False, ["One", "Two", "Three", "Four"])
        self.assertEqual(store.my_points(me), {"ADD-004": ["One", "Two", "Three", "Four"]})
        self.assertEqual(store.my_points(other), {})
        store.record_use(me, "REL-001", "retention", "Pune")
        store.record_use(other, "REL-002", "hppc", "pune")
        self.assertEqual([u["topic_id"] for u in store.uses(me)], ["REL-001"])
        self.assertEqual(store.city_recent("PUNE", me), {"REL-002"})
        store.set_topic_hidden("REL-009", True, me)
        self.assertIn("REL-009", store.hidden_topics())
        store.set_topic_hidden("REL-009", False, me)
        self.assertNotIn("REL-009", store.hidden_topics())
        self.assertEqual(db.delete_account(me), "deleted")
        for table in ("growth_topic_confirmations", "growth_topic_usage"):
            self.assertEqual(q(f"select 1 from {table} where clinician_id=%s", me), [], table)


if __name__ == "__main__":
    unittest.main()
