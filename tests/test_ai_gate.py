"""The AI safety gate (owner, 27 Dec 2026; app/ai_gate.py, docs/AI-LIMITS.md). Standard library only, plus the same
rules against a real Postgres when TEST_DATABASE_URL is set."""
import importlib.util
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone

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


class Videos:
    """How video edits went (in the server: reel_jobs)."""

    def __init__(self):
        self.jobs = []          # (cid, status, at, minutes)

    def add(self, cid, status, at, minutes=1.0):
        self.jobs.append((cid, status, at, minutes))

    def minutes_today(self, since):
        return sum(m for _, _, at, m in self.jobs if at >= since)

    def failed_counts(self, since):
        out = {}
        for cid, st, at, _ in self.jobs:
            if st == "failed" and at >= since:
                out[cid] = out.get(cid, 0) + 1
        return out

    def failed_since(self, cid, since):
        return sum(1 for c, st, at, _ in self.jobs if c == cid and st == "failed" and at >= since)

    def window(self, since):
        rows = [j for j in self.jobs if j[2] >= since and j[1] in ("done", "failed")]
        failed = [j for j in rows if j[1] == "failed"]
        return len(failed), len(rows), len({j[0] for j in failed})

    def today(self, since):
        rows = [j for j in self.jobs if j[2] >= since]
        return {"ok": sum(1 for j in rows if j[1] == "done"), "failed": sum(1 for j in rows if j[1] == "failed"),
                "limited": 0}


def make(store=None, spend=0.0, videos=None):
    clock, alerts, tickets, reminded = Clock(), [], [], []
    spent = {"v": spend}

    def open_ticket(cid, f, e):
        tickets.append((cid, f, e))
        return f"ticket-{len(tickets)}"

    g = Gate(store or MemoryStore(), spend_today=lambda: spent["v"], videos=videos, on_alert=alerts.append,
             open_ticket=open_ticket, on_remind=reminded.append, clock=clock)
    return g, clock, alerts, tickets, spent, reminded


def run(g, cid, failed=False, feature="scripts", ip="10.0.0.1", own=False, refused=False, error="generation_failed"):
    t = g.begin(feature, cid, ip, own=own)
    return g.finish(t, failed, error if failed else None, refused=refused)


class MessageTests(unittest.TestCase):
    def test_no_message_tells_counsellors_to_come_back_tomorrow(self):
        for name in dir(ai_gate):
            v = getattr(ai_gate, name)
            if isinstance(v, str) and name.isupper():
                self.assertNotIn("tomorrow", v.lower(), name)
        self.assertIn("technical issue on our servers", ai_gate.TECH_ISSUE)
        self.assertIn("team is already working on it", ai_gate.TECH_ISSUE)


class FailuresTests(unittest.TestCase):
    def test_two_failures_stop_the_counsellor_until_their_ticket_is_resolved(self):
        g, clock, alerts, tickets, *_ = make()
        self.assertIsNone(run(g, "c1", failed=True), "the first failure shows the usual error")
        stop = run(g, "c1", failed=True)
        self.assertEqual((stop.status, stop.code, stop.message), (503, "ai_stopped", ai_gate.TECH_ISSUE))
        self.assertEqual(tickets, [("c1", "scripts", "generation_failed")])
        self.assertEqual(alerts[-1]["kind"], "counsellor_stopped")
        with self.assertRaises(GateRefused) as e:
            g.begin("consult", "c1", "10.0.0.1")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_stopped", ai_gate.TECH_ISSUE))
        run(g, "c2")                                          # someone else carries on
        clock.t = ai_gate.ist_midnight(clock.t) + timedelta(hours=1)
        with self.assertRaises(GateRefused):
            g.begin("scripts", "c1", "10.0.0.1")            # a new day doesn't lift it: the ticket does
        self.assertEqual(g.unblock_ticket("ticket-1", "agent"), "c1")
        self.assertIsNone(run(g, "c1"))
        self.assertIsNone(run(g, "c1", failed=True), "a fresh start: the old failures don't count again")

    def test_successes_never_stop_anyone_and_refusals_are_not_failures(self):
        g, *_ = make()
        for _ in range(4):
            run(g, "c1")
            run(g, "c1", refused=True)                        # e.g. no credits, client details
        self.assertIsNone(run(g, "c1", failed=True))
        self.assertIsNotNone(run(g, "c1", failed=True))

    def test_consult_failures_count_with_scripts(self):
        g, *_ = make()
        self.assertIsNone(run(g, "c1", failed=True, feature="consult"))
        self.assertIsNotNone(run(g, "c1", failed=True, feature="guides"))

    def test_own_key_failures_cost_us_nothing_and_never_count(self):
        g, *_ = make()
        for _ in range(5):
            self.assertIsNone(run(g, "c1", failed=True, own=True))
        run(g, "c1")

    def test_switch_back_on_returns_the_linked_tickets(self):
        g, *_ = make()
        run(g, "c1", failed=True)
        run(g, "c1", failed=True)
        self.assertEqual([(b["scope"], b["ticket_id"]) for b in g.status()["stopped"]], [("ai", "ticket-1")])
        self.assertEqual(g.unblock("c1", "admin"), ["ticket-1"])
        self.assertEqual(g.status()["stopped"], [])

    def test_a_long_stop_reminds_support_once(self):
        g, clock, _, _, _, reminded = make()
        run(g, "c1", failed=True)
        run(g, "c1", failed=True)
        g.store.blocks_[0]["since"] = clock() - timedelta(hours=5)
        g.sweep(force=True)
        g.sweep(force=True)
        self.assertEqual([b["ticket_id"] for b in reminded], ["ticket-1"])


class MisuseTests(unittest.TestCase):
    def test_one_request_at_a_time_per_lane(self):
        g, clock, *_ = make()
        t = g.begin("scripts", "c1", "10.0.0.1")
        with self.assertRaises(GateRefused) as e:
            g.begin("guides", "c1", "10.0.0.1")
        self.assertEqual((e.exception.status, e.exception.code), (409, "busy"))
        t2 = g.begin("consult", "c1", "10.0.0.1")           # Consult has its own lane
        g.finish(t, False)
        g.finish(t2, False)
        run(g, "c1")
        g.begin("scripts", "c1")                              # never finished (server restart)
        clock.tick(minutes=4)
        run(g, "c1")

    def test_ten_in_ten_minutes_then_three_hits_switch_the_account_off_until_an_admin(self):
        g, clock, alerts, *_ = make()
        for _ in range(10):
            run(g, "c1")
        for _ in range(2):
            with self.assertRaises(GateRefused) as e:
                g.begin("scripts", "c1", "10.0.0.1")
            self.assertEqual(e.exception.code, "too_fast")
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "c1", "10.0.0.1")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_stopped", ai_gate.MISUSE_OFF))
        self.assertEqual(alerts[-1]["kind"], "misuse")
        clock.tick(days=2)
        for f in ("scripts", "videos"):
            with self.assertRaises(GateRefused):
                g.begin(f, "c1", "10.0.0.2")                 # all its AI, until an admin switches it back on
        g.unblock("c1", "admin")
        run(g, "c1")

    def test_a_long_guided_consultation_is_never_limited(self):
        g, *_ = make()
        for _ in range(40):                                   # many quick answers, one at a time
            run(g, "c1", feature="consult")
        run(g, "c1")

    def test_many_accounts_on_one_network_are_limited_together(self):
        g, *_ = make()
        for i in range(30):
            run(g, f"acct{i}", ip="203.0.113.9")
        with self.assertRaises(GateRefused) as e:
            g.begin("scripts", "acct-new", "203.0.113.9")
        self.assertEqual(e.exception.code, "too_fast")
        run(g, "acct-new", ip="198.51.100.4")

    def test_a_thousand_genuine_counsellors_working_at_once_are_never_stopped(self):
        g, clock, alerts, *_ = make()
        for round_ in range(3):
            for i in range(1000):
                self.assertIsNone(run(g, f"c{i}", ip=f"10.{i // 250}.{i % 250}.{round_ + 1}"))
            clock.tick(minutes=4)
        self.assertEqual(alerts, [])
        self.assertEqual(g.status()["health"], [])


class PauseTests(unittest.TestCase):
    def test_failures_from_five_counsellors_pause_until_an_admin_resumes(self):
        g, clock, alerts, *_ = make()
        for i in range(5):
            run(g, f"c{i}", failed=True)
        self.assertEqual(alerts[-1]["kind"], "paused")
        with self.assertRaises(GateRefused) as e:
            g.begin("consult", "other", "10.9.9.9")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_paused", ai_gate.TECH_ISSUE))
        s = g.status()
        self.assertEqual(s["features"][0]["state"], "Paused")
        self.assertEqual(s["health"][0]["action"], {"label": "Resume now", "do": "resume", "scope": "ai"})
        clock.tick(hours=3)
        with self.assertRaises(GateRefused):
            g.begin("scripts", "other", "10.9.9.9")         # no self-restart while it may still be failing
        g.resume("admin", "ai")
        run(g, "other")
        g.require_on("videos")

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


class SpendTests(unittest.TestCase):
    def test_the_daily_ceiling_pauses_ai_but_not_own_keys_until_allowed(self):
        g, clock, alerts, _, spent, _ = make(spend=1500)
        run(g, "c1")
        self.assertEqual([h["level"] for h in g.status()["health"]], [], "75%: nothing yet")
        spent["v"] = 1700
        self.assertEqual([(h["level"], h["kind"]) for h in g.status()["health"]], [("amber", "spend")])
        spent["v"] = 2000
        with self.assertRaises(GateRefused) as e:
            g.begin("consult", "c2", "10.0.0.2")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_paused", ai_gate.TECH_ISSUE))
        self.assertEqual(alerts[-1]["kind"], "spend")
        h = g.status()["health"][0]
        self.assertEqual((h["level"], h["action"]["do"], h["action"]["what"]), ("red", "override", "spend"))
        run(g, "byok", own=True)
        g.allow_today("spend", "admin")
        run(g, "c2")
        clock.t = ai_gate.ist_midnight(clock.t) + timedelta(minutes=1)
        with self.assertRaises(GateRefused):
            g.begin("scripts", "c3", "10.0.0.3")            # "for today" ends at midnight
        spent["v"] = 0
        run(g, "c3")

    def test_zero_means_no_ceiling(self):
        g, *_ = make(spend=10**9)
        g.set_limits({"daily_spend_inr": 0}, "admin")
        run(g, "c1")


class VideoTests(unittest.TestCase):
    def test_video_minutes_ceiling(self):
        v = Videos()
        g, clock, alerts, *_ = make(videos=v)
        v.add("c1", "done", clock(), 250)
        self.assertEqual([h["kind"] for h in g.status()["health"]], ["minutes"])
        t = g.begin("videos", "c2", "10.0.0.2", minutes=10)
        g.finish(t, False)
        with self.assertRaises(GateRefused) as e:
            g.begin("videos", "c2", "10.0.0.2", minutes=60)
        self.assertEqual(e.exception.message, ai_gate.TECH_ISSUE)
        self.assertEqual(alerts[-1]["kind"], "minutes")
        run(g, "c2")                                          # scripts aren't affected
        g.allow_today("minutes", "admin")
        g.begin("videos", "c2", "10.0.0.2", minutes=60)

    def test_two_failed_videos_stop_that_counsellors_videos_only(self):
        v = Videos()
        g, clock, alerts, tickets, *_ = make(videos=v)
        v.add("c1", "failed", clock())
        v.add("c1", "failed", clock())
        with self.assertRaises(GateRefused) as e:
            g.begin("videos", "c1", "10.0.0.1")
        self.assertEqual((e.exception.code, e.exception.message), ("ai_stopped", ai_gate.TECH_ISSUE))
        self.assertEqual(tickets, [("c1", "videos", "video_failed")])
        run(g, "c1")                                          # their scripts still work
        self.assertEqual(g.unblock_ticket("ticket-1", "agent"), "c1")
        g.begin("videos", "c1", "10.0.0.1")
        g._swept = None
        g.begin("videos", "c1", "10.0.0.3")                  # the old failures don't stop them again

    def test_many_counsellors_failed_videos_pause_videos_for_everyone(self):
        v = Videos()
        g, clock, alerts, *_ = make(videos=v)
        for i in range(3):
            v.add(f"c{i}", "failed", clock())
        g.sweep(force=True)
        self.assertEqual([a["kind"] for a in alerts][-1], "paused")
        with self.assertRaises(GateRefused):
            g.begin("videos", "other", "10.0.0.9")
        run(g, "other")                                       # writing still works
        g.resume("admin", "videos")
        g.begin("videos", "other", "10.0.0.9")
        g.sweep(force=True)
        self.assertIsNone(g.store.active_pause("videos"), "the old failures don't pause it again")


class SwitchAndLimitTests(unittest.TestCase):
    def test_switches(self):
        g, *_ = make()
        g.set_feature("guides", False, "admin")
        with self.assertRaises(GateRefused) as e:
            g.begin("guides", "c1", "10.0.0.1")
        self.assertEqual((e.exception.status, e.exception.code, e.exception.message),
                         (503, "feature_off", ai_gate.TECH_ISSUE))
        run(g, "c1", feature="scripts")
        g.set_feature("consult", False, "admin")
        with self.assertRaises(GateRefused):
            g.require_on("consult")
        s = g.status()
        self.assertEqual({f["id"]: f["state"] for f in s["features"]},
                         {"scripts": "Working", "guides": "Off", "videos": "Working", "consult": "Off"})
        self.assertEqual([h["action"] for h in s["health"]],
                         [{"label": "Switch on", "do": "feature", "feature": "guides", "on": True},
                          {"label": "Switch on", "do": "feature", "feature": "consult", "on": True}])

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

    def test_bots_show_amber_then_red(self):
        g, clock, *_ = make()
        day = ai_gate.ist_day(clock())
        for _ in range(20):
            g.store.public_block("signup", day)
        self.assertEqual([(h["level"], h["kind"]) for h in g.status()["health"]], [("amber", "bots")])
        for _ in range(80):
            g.store.public_block("booking", day)
        self.assertEqual([(h["level"], h["kind"]) for h in g.status()["health"]], [("red", "bots")])

    def test_alerts_are_not_repeated_while_open(self):
        g, *_ = make(spend=5000)
        for _ in range(3):
            with self.assertRaises(GateRefused):
                g.begin("scripts", "c1", "10.0.0.1")
        self.assertEqual(len(g.store.open_alerts()), 1)


class ChargedTests(unittest.TestCase):
    """The gate around Growth credits (app/growth/credits.charged) and around Consult (ai_gate_api.gated)."""

    def setUp(self):
        try:
            import fastapi  # noqa: F401
        except ImportError:
            self.skipTest("fastapi not installed")

    def test_through_charged(self):
        from fastapi import HTTPException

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
        self.assertEqual((e.exception.status_code, e.exception.detail["message"]), (503, ai_gate.TECH_ISSUE))
        with self.assertRaises(HTTPException) as e:
            attempt()
        self.assertEqual(e.exception.detail["error"], "ai_stopped")
        self.assertEqual(inner.settled, [True, False, False, False], "credits back every time it failed or stopped")

        class Broken(MemoryStore):
            def settings(self):
                raise RuntimeError("relation ai_gate_settings does not exist")

        inner2 = Credits()
        with charged(Gated(inner2, Gate(Broken())), c):
            pass
        self.assertEqual(inner2.settled, [True], "before the migration: no limits, and the credits aren't left held")

    def test_free_steps_pass_the_gate_too(self):
        """"Your own topic"'s 4 points (27 Dec 2026): free, but counted and stopped like any AI request."""
        from fastapi import HTTPException

        from app.ai_gate_api import Gated
        from app.growth.credits import gated_free

        class Credits:
            def authorize(self, c, key, kind="script"):
                raise AssertionError("nothing is charged")

        g, *_ = make()
        credits, c = Gated(Credits(), g), {"id": "c1"}

        def attempt(exc=None):
            with gated_free(credits, c):
                if exc:
                    raise exc

        attempt()
        with self.assertRaises(HTTPException):
            attempt(HTTPException(502, {"error": "generation_failed", "message": "x"}))
        with self.assertRaises(HTTPException) as e:
            attempt(RuntimeError("boom"))
        self.assertEqual(e.exception.detail["message"], ai_gate.TECH_ISSUE, "the second failure stops them")
        with self.assertRaises(HTTPException) as e:
            attempt()
        self.assertEqual(e.exception.detail["error"], "ai_stopped", "two failures stop the counsellor, as for scripts")
        with gated_free(object(), c):                         # no gate (tests, DEV_MODE): just runs
            pass

    def test_consult(self):
        from fastapi import HTTPException

        from app.ai_gate_api import gated
        g, *_ = make()
        c = {"id": "c1"}
        with gated(g, "consult", c):
            pass
        with self.assertRaises(HTTPException) as e:
            with gated(g, "consult", c):
                raise HTTPException(422, {"error": "identifiers_detected", "types": ["PHONE"]})
        self.assertEqual(e.exception.status_code, 422, "client details are a refusal, not a failure")
        with self.assertRaises(RuntimeError):
            with gated(g, "consult", c):
                raise RuntimeError("model down")
        with self.assertRaises(HTTPException) as e:
            with gated(g, "consult", c):
                raise RuntimeError("model down")
        self.assertEqual(e.exception.detail["message"], ai_gate.TECH_ISSUE)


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
            for tbl in ("ai_attempts", "ai_blocks", "ai_pauses", "ai_inflight", "admin_alerts", "ai_gate_settings",
                        "public_blocks", "reel_jobs"):
                c.execute(f"delete from {tbl}")
            for i in self.ids:
                c.execute("insert into auth.users (id, email) values (%s,%s)", (i, f"gate-{i[:8]}@clinic.test"))
                c.execute("""insert into clinicians (id, role, registration_body, full_name, level, verification_status,
                               consent_version) values (%s,'psychologist','RCI','Dr Gate','L2','verified','v1')""", (i,))

    def tearDown(self):
        from app import db
        for i in self.ids:
            db.delete_account(i)

    def _reel(self, cid, status, seconds=60):
        with self.conn() as c:
            c.execute("""insert into reel_jobs (clinician_id, status, source_key, options)
                         values (%s,%s,'k',%s::jsonb)""", (cid, status, f'{{"seconds": {seconds}}}'))

    def test_the_same_rules_in_postgres(self):
        from app.support_api import DbTickets, Support
        support = Support(DbTickets(self.conn))
        g = Gate(ai_gate.DbStore(self.conn), videos=ai_gate.DbVideos(self.conn),
                 open_ticket=lambda cid, f, e: support.auto(cid, f, e))
        a, b = self.ids[0], self.ids[1]
        t = g.begin("scripts", a, "10.0.0.1")
        with self.assertRaises(GateRefused):
            g.begin("guides", a, "10.0.0.1")
        g.finish(g.begin("consult", a, "10.0.0.1"), False)  # its own lane
        self.assertIsNone(g.finish(t, True, "generation_failed"))
        self.assertIsNotNone(run(g, a, failed=True))
        with self.assertRaises(GateRefused):
            g.begin("scripts", a)
        stopped = next(x for x in g.status()["stopped"] if x["clinician_id"] == a)
        self.assertEqual((stopped["email"], stopped["scope"]), (f"gate-{a[:8]}@clinic.test", "ai"))
        self.assertEqual(g.unblock_ticket(stopped["ticket_id"], self.ids[5]), a)
        run(g, a)
        for i in self.ids[1:6]:
            run(g, i, failed=True)
        self.assertTrue(g.store.active_pause("ai"))
        with self.assertRaises(GateRefused):
            g.begin("guides", b)
        g.resume(None)
        self.assertEqual(sorted(g.unblock(b, None)), sorted(x["ticket_id"] for x in g.status()["stopped"]
                                                            if x["clinician_id"] == b))
        run(g, b)
        g.set_feature("videos", False, self.ids[5])
        self.assertEqual(ai_gate.Gate(ai_gate.DbStore(self.conn)).settings()["features"]["videos"], False)
        g.set_feature("videos", True, self.ids[5])
        g.allow_today("spend", self.ids[5])
        self.assertEqual(g.settings()["overrides"]["spend"], ai_gate.ist_day(datetime.now(timezone.utc)))

        # Videos, from reel_jobs.
        self._reel(a, "failed")
        self._reel(a, "failed")
        with self.assertRaises(GateRefused):
            g.begin("videos", a, minutes=1)
        self.assertEqual([x["scope"] for x in g.status()["stopped"] if x["clinician_id"] == a], ["videos"])
        self._reel(b, "done", 600)
        self.assertAlmostEqual(ai_gate.DbVideos(self.conn).minutes_today(ai_gate.day_start(datetime.now(timezone.utc)))
                               , 12.0, places=1)
        g.store.public_block("signup", ai_gate.ist_day(datetime.now(timezone.utc)))
        self.assertEqual(g.status()["public_blocks_today"], {"signup": 1})
        n = len(g.store.open_alerts())
        g.store.dismiss_alert(g.store.open_alerts()[0]["id"], None)
        self.assertEqual(len(g.store.open_alerts()), n - 1)
        g.store.prune(datetime.now(timezone.utc) + timedelta(days=1))
        with self.conn() as c:
            self.assertEqual(c.execute("select count(*) n from ai_attempts").fetchone()["n"], 0)


if __name__ == "__main__":
    unittest.main()
