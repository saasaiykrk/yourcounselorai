"""The AI safety gate (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md). Standard library only, plus the same
rules against a real Postgres when TEST_DATABASE_URL is set."""
import importlib.util
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager

from app import ai_gate
from app.ai_gate import Gate, GateRefused, MemoryStore

T0 = datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc)      # 11:30 AM India time


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t

    def tick(self, **kw):
        self.t += timedelta(**kw)


def make(store=None, spend=0.0):
    clock, alerts, tickets = Clock(), [], []
    spent = {"v": spend}
    g = Gate(store or MemoryStore(), spend_today=lambda: spent["v"], on_alert=alerts.append,
             open_ticket=lambda cid, f, e: tickets.append((cid, f, e)), clock=clock)
    return g, clock, alerts, tickets, spent


def run(g, cid, failed=False, feature="scripts", ip="10.0.0.1", own=False, refused=False, error="generation_failed"):
    t = g.begin(feature, cid, ip, own=own)
    return g.finish(t, failed, error if failed else None, refused=refused)


class FailuresTests(unittest.TestCase):
    def test_two_failures_stop_the_counsellor_until_midnight_with_a_ticket_and_an_alert(self):
        g, clock, alerts, tickets, _ = make()
        self.assertIsNone(run(g, "c1", failed=True), "the first failure shows the usual error")
        stop = run(g, "c1", failed=True)
        self.assertEqual((stop.status, stop.code, stop.message), (502, "ai_stopped_today", ai_gate.REPORTED))
        self.assertIn("We've reported this issue", stop.message)
        self.assertEqual(tickets, [("c1", "scripts", "generation_failed")])
        self.assertEqual(alerts[-1]["kind"], "counsellor_stopped")
        with self.assertRaises(GateRefused) as e:
            g.begin("guides", "c1", "10.0.0.1")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_stopped", ai_gate.STOPPED_TODAY))
        run(g, "c2")                                          # someone else carries on
        clock.t = ai_gate.ist_midnight(clock.t) + timedelta(minutes=1)
        self.assertIsNone(run(g, "c1"), "a new day (India time): working again")

    def test_successes_never_stop_anyone_and_refusals_are_not_failures(self):
        g, *_ = make()
        for _ in range(4):
            run(g, "c1")
            run(g, "c1", failed=False, refused=True)          # e.g. no credits, client details
        self.assertIsNone(run(g, "c1", failed=True))
        self.assertIsNotNone(run(g, "c1", failed=True))

    def test_own_key_failures_cost_us_nothing_and_never_count(self):
        g, *_ = make()
        for _ in range(5):
            self.assertIsNone(run(g, "c1", failed=True, own=True))
        run(g, "c1")

    def test_an_admin_switches_a_stopped_counsellor_back_on(self):
        g, *_ = make()
        run(g, "c1", failed=True)
        run(g, "c1", failed=True)
        self.assertEqual([b["reason"] for b in g.status()["stopped"]], ["failures"])
        g.unblock("c1", "admin")
        self.assertEqual(g.status()["stopped"], [])
        self.assertIsNone(run(g, "c1", failed=True), "a fresh start: the old failures don't count again")


class MisuseTests(unittest.TestCase):
    def test_one_request_at_a_time(self):
        g, clock, *_ = make()
        t = g.begin("scripts", "c1", "10.0.0.1")
        with self.assertRaises(GateRefused) as e:
            g.begin("guides", "c1", "10.0.0.1")
        self.assertEqual((e.exception.status, e.exception.code), (409, "busy"))
        g.finish(t, False)
        run(g, "c1")
        g.begin("scripts", "c1")                              # never finished (server restart)
        clock.tick(minutes=4)
        run(g, "c1")

    def test_ten_in_ten_minutes_then_three_hits_switch_the_account_off_until_an_admin(self):
        g, clock, alerts, *_ = make()
        for _ in range(10):
            run(g, "c1")
        for hit in range(2):
            with self.assertRaises(GateRefused) as e:
                g.begin("scripts", "c1", "10.0.0.1")
            self.assertEqual(e.exception.code, "too_fast")
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "c1", "10.0.0.1")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_stopped", ai_gate.MISUSE_OFF))
        self.assertEqual(alerts[-1]["kind"], "misuse")
        clock.tick(days=2)
        with self.assertRaises(GateRefused):
            g.begin("scripts", "c1", "10.0.0.2")             # until an admin switches it back on
        g.unblock("c1", "admin")
        run(g, "c1")

    def test_many_accounts_on_one_network_are_limited_together(self):
        g, *_ = make()
        for i in range(30):
            run(g, f"acct{i}", ip="203.0.113.9")
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "acct-new", "203.0.113.9")
        self.assertEqual(e.exception.code, "too_fast")
        run(g, "acct-new", ip="198.51.100.4")                  # another network is fine

    def test_a_thousand_genuine_counsellors_working_at_once_are_never_stopped(self):
        g, clock, alerts, *_ = make()
        for round_ in range(3):
            for i in range(1000):
                self.assertIsNone(run(g, f"c{i}", ip=f"10.{i // 250}.{i % 250}.{round_ + 1}"))
            clock.tick(minutes=4)
        self.assertEqual(alerts, [])
        self.assertIsNone(g.store.active_pause(clock()))


class PauseTests(unittest.TestCase):
    def test_failures_from_five_counsellors_pause_writing_for_everyone_for_fifteen_minutes(self):
        g, clock, alerts, *_ = make()
        for i in range(5):
            run(g, f"c{i}", failed=True)
        self.assertEqual(alerts[-1]["kind"], "paused")
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "other", "10.9.9.9")
        self.assertEqual(e.exception.code, "ai_paused")
        self.assertIn("India time", e.exception.message)
        self.assertEqual(g.status()["features"][0]["state"], "Paused")
        clock.tick(minutes=16)
        run(g, "other")

    def test_one_or_a_few_counsellors_failing_never_pause_everyone(self):
        g, clock, alerts, *_ = make()
        for _ in range(2):
            run(g, "c1", failed=True)
        for i in range(2, 5):
            run(g, f"c{i}", failed=True)
        self.assertNotIn("paused", [a["kind"] for a in alerts])

    def test_a_low_failure_rate_never_pauses(self):
        g, clock, alerts, *_ = make()
        for i in range(30):
            run(g, f"ok{i}", ip=f"10.1.0.{i}")
        for i in range(6):
            run(g, f"bad{i}", failed=True, ip=f"10.2.0.{i}")
        self.assertNotIn("paused", [a["kind"] for a in alerts], "6 of 36 failing is not an outage")

    def test_resume_now(self):
        g, *_ = make()
        for i in range(5):
            run(g, f"c{i}", failed=True)
        g.resume("admin")
        run(g, "other")
        self.assertIsNone(g.store.active_pause(g.clock()))

    def test_consult_and_videos_are_not_paused_by_writing_failures(self):
        g, *_ = make()
        for i in range(5):
            run(g, f"c{i}", failed=True)
        g.require_on("consult")
        g.require_on("videos")


class SpendTests(unittest.TestCase):
    def test_the_daily_ceiling_pauses_writing_until_midnight_but_not_own_keys(self):
        g, clock, alerts, _, spent = make(spend=1999)
        run(g, "c1")
        spent["v"] = 2000
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "c2", "10.0.0.2")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_paused", ai_gate.PAUSED_TODAY))
        self.assertEqual(alerts[-1]["kind"], "spend")
        run(g, "byok", own=True)
        g.require_on("consult")
        spent["v"] = 0
        clock.t = ai_gate.ist_midnight(clock.t) + timedelta(minutes=1)
        run(g, "c2")

    def test_zero_means_no_ceiling(self):
        g, _, _, _, spent = make(spend=10**9)
        g.set_limits({"daily_spend_inr": 0}, "admin")
        run(g, "c1")


class SwitchAndLimitTests(unittest.TestCase):
    def test_switches(self):
        g, *_ = make()
        g.set_feature("guides", False, "admin")
        with self.assertRaises(GateRefused) as e:
            g.begin("guides", "c1", "10.0.0.1")
        self.assertEqual((e.exception.status, e.exception.code), (503, "feature_off"))
        run(g, "c1", feature="scripts")
        g.set_feature("consult", False, "admin")
        with self.assertRaises(GateRefused):
            g.require_on("consult")
        self.assertEqual({f["id"]: f["state"] for f in g.status()["features"]},
                         {"scripts": "Working", "guides": "Off", "videos": "Working", "consult": "Off"})

    def test_limits_are_checked_and_editable(self):
        g, *_ = make()
        self.assertEqual(g.settings()["limits"], ai_gate.DEFAULT_LIMITS)
        g.set_limits({"failures_per_day": 3}, "admin")
        run(g, "c1", failed=True)
        run(g, "c1", failed=True)
        self.assertIsNotNone(run(g, "c1", failed=True), "now the third")
        for bad in ({"failures_per_day": 0}, {"burst_count": "ten"}, {"nope": 1}, {"global_percent": 101}):
            with self.assertRaises(ValueError):
                g.set_limits(bad, "admin")


class ChargedTests(unittest.TestCase):
    """The gate around Growth credits (app/growth/credits.charged): credits back on failure, the gate's message instead
    of the error once the counsellor is stopped."""

    def test_through_charged(self):
        try:
            from fastapi import HTTPException
        except ImportError:
            self.skipTest("fastapi not installed")
        from app.ai_gate_api import Gated
        from app.growth.credits import charged

        class Credits:
            def __init__(self):
                self.settled = []

            def authorize(self, c, key, kind="script"):
                return object()

            def settle(self, c, funding, delivered):
                self.settled.append(delivered)

        g, *_ = make()
        inner = Credits()
        credits = Gated(inner, g)
        c = {"id": "c1"}

        def attempt(exc=None):
            with charged(credits, c):
                if exc:
                    raise exc

        attempt()
        with self.assertRaises(HTTPException) as e:
            attempt(HTTPException(502, {"error": "generation_failed", "message": "x"}))
        self.assertEqual(e.exception.detail["message"], "x")
        with self.assertRaises(HTTPException) as e:
            attempt(RuntimeError("boom"))                     # e.g. the save failing (27 Dec 2026)
        self.assertEqual((e.exception.status_code, e.exception.detail["message"]), (502, ai_gate.REPORTED))
        with self.assertRaises(HTTPException) as e:
            attempt()
        self.assertEqual(e.exception.detail["error"], "ai_stopped")
        self.assertEqual(inner.settled, [True, False, False, False], "credits back every time it failed or stopped")

        class Broken(MemoryStore):
            def settings(self):
                raise RuntimeError("relation ai_gate_settings does not exist")

        inner2 = Credits()
        broken = Gated(inner2, Gate(Broken()))
        with charged(broken, c):
            pass
        self.assertEqual(inner2.settled, [True], "before migration 038: no limits, and the credits aren't left held")


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class DbGateTests(unittest.TestCase):
    def setUp(self):
        import psycopg

        from app import db
        db._DSN = URL
        self.conn = db._conn
        self.ids = [str(uuid.uuid4()) for _ in range(6)]
        with psycopg.connect(URL, autocommit=True) as c:
            for tbl in ("ai_attempts", "ai_blocks", "ai_pauses", "ai_inflight", "admin_alerts", "ai_gate_settings"):
                c.execute(f"delete from {tbl}")
            for i in self.ids:
                c.execute("insert into auth.users (id, email) values (%s,%s)", (i, f"gate-{i[:8]}@clinic.test"))
                c.execute("""insert into clinicians (id, role, registration_body, full_name, level, verification_status,
                               consent_version) values (%s,'psychologist','RCI','Dr Gate','L2','verified','v1')""", (i,))

    def tearDown(self):
        from app import db
        for i in self.ids:
            db.delete_account(i)

    def test_the_same_rules_in_postgres(self):
        g, clock, alerts, tickets, _ = make(ai_gate.DbStore(self.conn))
        clock.t = datetime.now(timezone.utc)
        a, b = self.ids[0], self.ids[1]
        t = g.begin("scripts", a, "10.0.0.1")
        with self.assertRaises(GateRefused):
            g.begin("scripts", a, "10.0.0.1")
        self.assertIsNone(g.finish(t, True, "generation_failed"))
        self.assertIsNotNone(run(g, a, failed=True))
        with self.assertRaises(GateRefused):
            g.begin("scripts", a)
        self.assertEqual(g.status()["stopped"][0]["email"], f"gate-{a[:8]}@clinic.test")
        g.unblock(a, None)
        run(g, a)
        for i in self.ids[1:6]:
            run(g, i, failed=True)
        self.assertEqual(alerts[-1]["kind"], "paused")
        with self.assertRaises(GateRefused):
            g.begin("guides", b)
        self.assertEqual(len(g.store.open_alerts()), len(alerts))
        g.resume(None)
        g.unblock(b, None)
        run(g, b)
        g.set_feature("videos", False, self.ids[5])
        self.assertEqual(ai_gate.Gate(ai_gate.DbStore(self.conn)).settings()["features"]["videos"], False)
        g.store.dismiss_alert(g.store.open_alerts()[0]["id"], None)
        self.assertEqual(len(g.store.open_alerts()), len(alerts) - 1)


if __name__ == "__main__":
    unittest.main()
