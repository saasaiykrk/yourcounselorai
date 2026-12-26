"""LinkedIn outreach list (app/outreach/): what must hold.

- only https linkedin.com profile links; the same person is never added twice, and an upload never resets a status;
- job titles sort people (clear, please check, not stored); without job titles everyone is kept; 30-day window;
- the connections file is read in the browser (CSV and LinkedIn's ZIP) and email addresses never leave it;
- the daily limit counts all messages by India time; a message is recorded once; follow-ups come on time, then stop;
- copying is blocked until the name and demo link are set, and at the limit;
- people who reply reach the CRM once, bookings come back; a CRM that is down loses nothing;
- only admins reach the endpoints; with the feature off only a status answers;
- the admin scripts share one scope: no top-level name twice.
The same rules run against Postgres when TEST_DATABASE_URL is set."""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone

HAVE = all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "pydantic"))
URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = HAVE and bool(URL) and importlib.util.find_spec("psycopg") is not None
ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "app" / "admin_web"

if HAVE:
    import httpx
    from fastapi import FastAPI, Header, HTTPException
    from fastapi.testclient import TestClient

    from app.outreach import api as outreach_api
    from app.outreach import build, core
    from app.outreach.crm import Crm, CrmError
    from app.outreach.service import OutreachError, OutreachService
    from app.outreach.store import MemoryStore

T0 = datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)          # 11:30 in India
WORDS = ["psychologist", "counsellor", "counselor", "psychotherapist", "therapist"]


def row(slug="priya-s", first="Priya", last="Sharma", title="", company="", day="2026-12-24", url=None):
    return {"first_name": first, "last_name": last, "url": url or f"https://www.linkedin.com/in/{slug}",
            "title": title, "company": company, "connected_on": day}


class FakeCrm:
    def __init__(self):
        self.ready, self.down, self.leads, self.bookings = True, False, [], {}

    def add_lead(self, person, phone=""):
        if self.down:
            raise CrmError("The CRM didn't answer.")
        self.leads.append((person["code"], phone))

    def booked(self):
        if self.down:
            raise CrmError("The CRM didn't answer.")
        return self.bookings


@unittest.skipUnless(HAVE, "needs fastapi, httpx")
class RulesTest(unittest.TestCase):
    def test_only_https_linkedin_profiles_in_one_form(self):
        same = {core.profile_url(u) for u in (
            "https://www.linkedin.com/in/Priya-S", "https://linkedin.com/in/priya-s/", "https://in.linkedin.com/in/priya-s?x=1#y",
            " https://www.linkedin.com/in/priya-s/en ")}
        self.assertEqual(same, {"https://www.linkedin.com/in/priya-s"})
        self.assertEqual(core.profile_url("https://www.linkedin.com/in/प्रिया"),
                         core.profile_url("https://www.linkedin.com/in/%E0%A4%AA%E0%A5%8D%E0%A4%B0%E0%A4%BF%E0%A4%AF%E0%A4%BE"))
        for bad in ("http://www.linkedin.com/in/x", "https://linkedin.com.evil.test/in/x", "https://evil.test/in/x",
                    "javascript:alert(1)", "https://www.linkedin.com/company/x", "https://www.linkedin.com/in/", "", None,
                    "https://user@www.linkedin.com/in/x", "https://www.linkedin.com:99999/in/x",
                    "https://www.linkedin.com/in/%22%3E%3Cscript%3E"):
            self.assertIsNone(core.profile_url(bad), bad)

    def test_job_titles(self):
        def kind(title, name="Priya Sharma", has=True):
            return core.classify(name, title, WORDS, has)
        for t in ("Counselling Psychologist", "RCI Clinical PSYCHOLOGIST", "School Counsellor", "Therapists at Mind",
                  "Educational Psychologist"):
            self.assertEqual(kind(t), "psych", t)
        for t in ("Physiotherapist", "Wellness coach", "", "Occupational Therapist", "Career Counsellor", "Psychiatrist",
                  "Psychology student"):
            self.assertEqual(kind(t), "check", t)
        for t in ("Software Engineer", "HR Manager"):
            self.assertEqual(kind(t), "other", t)
        self.assertEqual(kind("", has=False), "unknown")
        self.assertEqual(kind("", "Priya Sharma, Psychologist", has=False), "psych")

    def test_messages_are_filled_in(self):
        self.assertEqual(core.booking_link("https://x.in/demo?a=1#t", "abc"), "https://x.in/demo?a=1&li=abc#t")
        self.assertEqual(core.fill("Hi [Name] [demo link] [Your name] [other]", name="[demo link]", link="L", me="Me"),
                         "Hi [demo link] L Me [other]")
        for first, full, want in (("PRIYA", "", "Priya"), ("Dr. Priya", "", "Dr. Priya"), ("Priya 🌸", "", "Priya"),
                                  ("Priya, PhD", "", "Priya"), ("P", "P Sharma", "P Sharma"), ("", "", "there"),
                                  ("प्रिया", "", "प्रिया"), ("McKenna", "", "McKenna")):
            self.assertEqual(core.greeting_name(first, full), want)
        self.assertLessEqual(len(core.CONNECT_NOTE), 200)

    def test_settings_are_checked(self):
        self.assertFalse(core.Settings().ready)
        for bad in ({"demo_link": "http://x.in"}, {"demo_link": "javascript:x"}, {"daily_limit": 0}, {"daily_limit": 500},
                    {"title_words": [" "]}):
            with self.assertRaises(ValueError):
                core.Settings(**bad)


class ServiceCases:
    """Run on both stores."""
    ACTOR = "admin-1"

    def make_store(self):
        raise NotImplementedError

    def setUp(self):
        self.now = T0
        self.store, self.crm = self.make_store(), FakeCrm()
        self.svc = OutreachService(self.store, self.crm, clock=lambda: self.now)
        self.settings()

    def settings(self, **kw):
        self.store.save_settings(core.Settings(**{"my_name": "Asha", "demo_link": "https://x.in/demo", **kw}).model_dump(), self.ACTOR)

    def add(self, *rows, has_titles=False, dry_run=False):
        return self.svc.import_rows(list(rows), has_titles, dry_run, self.ACTOR)

    def all(self):
        return {p["profile_url"].rsplit("/", 1)[1]: p for p in self.svc.home()["people"]}

    def send(self, slug, over=False):
        p = self.all()[slug]
        self.svc.sent(p["id"], p["steps"] + 1, over, self.ACTOR)

    def test_import_counts_window_and_duplicates(self):
        rows = [row("a"), row("a", url="https://linkedin.com/in/A/"), row("old", day="2026-11-25"), row("edge", day="2026-11-26"),
                row("bad", url="http://www.linkedin.com/in/bad"), row("noday", day=""), row("future", day="2027-01-10")]
        r = self.add(*rows, dry_run=True)
        self.assertEqual((r["ready"], r["older"], r["unreadable"], r["added"]), (2, 1, 3, 0))
        self.assertEqual(self.all(), {}, "a preview saves nothing")
        self.assertEqual(self.add(*rows)["added"], 2)
        self.settings(window_days=60)
        r = self.add(*rows)
        self.assertEqual((r["ready"], r["already"], r["added"]), (1, 2, 1))

    def test_titles_sort_people_and_others_are_not_stored(self):
        r = self.add(row("p", title="Clinical Psychologist"), row("c", title="Wellness coach"), row("e", title="Engineer"), row("n"),
                     has_titles=True)
        self.assertEqual((r["ready"], r["likely"], r["check"], r["other"]), (1, 1, 2, 1))
        people = self.all()
        self.assertEqual({k: v["status"] for k, v in people.items()}, {"p": "todo", "c": "check", "n": "check"})
        self.assertEqual(people["c"]["message"], "")
        self.svc.set_status(people["c"]["id"], "open")
        self.assertIn("Hi Priya", self.all()["c"]["message"])

    def test_uploading_again_never_resets_a_status(self):
        self.add(row("a"), row("b"))
        self.send("a")
        self.svc.set_status(self.all()["b"]["id"], "skipped")
        self.add(row("a"), row("b"))
        self.assertEqual({k: v["status"] for k, v in self.all().items()}, {"a": "active", "b": "skipped"})

    def test_follow_ups_come_on_time_then_stop(self):
        self.add(row("a"))
        self.assertIn("thank you for connecting", self.all()["a"]["message"])
        self.send("a")
        for days, gap in ((10, "a quick follow-up"), (15, "one last note")):
            self.now += timedelta(days=days - 1)
            self.assertEqual((self.all()["a"]["step"], self.all()["a"]["message"]), (0, ""))
            with self.assertRaises(OutreachError):
                self.send("a")
            self.now += timedelta(days=1)
            p = self.all()["a"]
            self.assertIn(gap, p["message"])
            self.assertRegex(p["message"], r"https://x\.in/demo\?li=[a-z0-9]{10}")
            self.send("a")
        self.now += timedelta(days=400)
        self.assertEqual((self.all()["a"]["status"], self.all()["a"]["step"]), ("finished", 0))
        with self.assertRaises(OutreachError):
            self.svc.sent(self.all()["a"]["id"], 3, False, self.ACTOR)

    def test_a_reply_or_no_interest_stops_follow_ups(self):
        self.add(row("a"), row("b"))
        self.send("a"), self.send("b")
        self.svc.set_status(self.all()["a"]["id"], "replied")
        self.svc.set_status(self.all()["b"]["id"], "not_interested")
        self.now += timedelta(days=60)
        people = self.all()
        self.assertEqual((people["a"]["step"], people["b"]["step"], people["b"]["message"]), (0, 0, ""))
        self.assertIn("Thank you, Priya!", people["a"]["message"], "a demo invite is ready for who replied")
        self.svc.set_status(people["b"]["id"], "open")
        self.assertEqual(self.all()["b"]["step"], 2, "put back where they were")

    def test_the_same_message_is_recorded_once_and_can_be_undone(self):
        self.add(row("a"))
        pid = self.all()["a"]["id"]
        self.svc.sent(pid, 1, False, self.ACTOR)
        with self.assertRaises(OutreachError):
            self.svc.sent(pid, 1, False, self.ACTOR)
        self.assertEqual(self.svc.home()["sent_today"], 1)
        self.svc.undo(pid)
        self.assertEqual((self.svc.home()["sent_today"], self.all()["a"]["status"], self.all()["a"]["last_sent_on"]), (0, "todo", None))
        self.svc.sent(pid, 1, False, self.ACTOR)

    def test_daily_limit_by_india_time_counts_follow_ups(self):
        self.settings(daily_limit=2)
        self.add(row("a"), row("b"), row("c"))
        self.send("a")
        self.now += timedelta(days=10)
        self.add(row("d", day="2027-01-04"))
        self.send("a"), self.send("b")                             # a follow-up and a first message
        h = self.svc.home()
        self.assertEqual(h["sent_today"], 2)
        self.assertIn("today's limit of 2", h["blocked"])
        self.assertEqual({p["message"] for p in h["people"]}, {""}, "nothing to copy at the limit")
        with self.assertRaises(OutreachError) as e:
            self.send("c")
        self.assertEqual(e.exception.code, "limit")
        self.send("c", over=True)                                  # it was already sent on LinkedIn: keep the record
        self.svc.store.delete(self.all()["c"]["id"])
        self.assertEqual(self.svc.home()["sent_today"], 3, "deleting someone doesn't free up the limit")
        self.now = datetime(2027, 1, 5, 18, 29, tzinfo=timezone.utc)   # 23:59 in India, same day
        self.assertEqual(self.svc.home()["sent_today"], 3)
        self.now += timedelta(minutes=2)
        self.assertEqual((self.svc.home()["sent_today"], self.svc.home()["blocked"]), (0, ""))

    def test_copying_waits_for_name_and_link(self):
        self.add(row("a"))
        for missing in ({"my_name": ""}, {"demo_link": ""}):
            self.settings(**missing)
            self.assertIn("Settings", self.svc.home()["blocked"])
            self.assertEqual(self.all()["a"]["message"], "")

    def test_replies_reach_the_crm_once_and_wait_if_it_is_down(self):
        self.add(row("a"), row("b"))
        a, b = self.all()["a"]["id"], self.all()["b"]["id"]
        self.crm.down = True
        self.svc.set_status(a, "replied"), self.svc.set_status(b, "replied")
        self.assertEqual(self.all()["a"]["crm"], "pending")
        self.assertFalse(self.svc.sync()["ok"])
        self.svc.set_status(b, "not_interested")
        self.crm.down = False
        self.assertEqual(self.svc.sync()["sent"], 1, "who said no in the meantime isn't sent")
        self.svc.set_status(a, "open"), self.svc.set_status(a, "replied"), self.svc.sync()
        self.assertEqual(len(self.crm.leads), 1)
        self.assertEqual(self.all()["a"]["crm"], "sent")

    def test_bookings_come_back_and_stop_follow_ups(self):
        self.add(row("a"), row("b"))
        self.send("a")
        code = self.store.person(self.all()["a"]["id"])["code"]
        self.crm.bookings = {code: "2026-12-30", "zzzzzzzzzz": "2026-12-30"}
        self.assertEqual(self.svc.sync()["booked"], 1)
        self.assertEqual(self.svc.sync()["booked"], 0)
        p = self.all()["a"]
        self.assertEqual((p["status"], p["demo_on"], self.all()["b"]["status"]), ("booked", "2026-12-30", "todo"))

    def test_booked_by_hand_with_a_phone_number(self):
        self.add(row("a"))
        pid = self.all()["a"]["id"]
        self.crm.down = True
        with self.assertRaises(OutreachError):
            self.svc.set_status(pid, "booked", "9876543210")
        self.assertEqual(self.all()["a"]["status"], "todo", "nothing changes when the number couldn't be passed on")
        self.crm.down = False
        self.svc.set_status(pid, "booked", "9876543210")
        self.assertEqual([x[1] for x in self.crm.leads], ["9876543210"])
        self.assertNotIn("9876543210", json.dumps(self.store.person(pid), default=str))

    def test_without_the_crm_everything_else_works(self):
        self.crm.ready = False
        self.add(row("a"))
        self.svc.set_status(self.all()["a"]["id"], "replied")
        self.assertEqual((self.svc.sync()["crm_ready"], self.all()["a"]["crm"], self.crm.leads), (False, "pending", []))

    def test_delete_one_and_everyone(self):
        self.add(row("a"), row("b"), row("c"))
        self.assertTrue(self.store.delete(self.all()["a"]["id"]))
        self.assertEqual(self.store.delete_all(self.ACTOR), 2)
        self.assertEqual(self.all(), {})


@unittest.skipUnless(HAVE, "needs fastapi, httpx")
class MemoryServiceTest(ServiceCases, unittest.TestCase):
    def make_store(self):
        return MemoryStore()


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class DbServiceTest(ServiceCases, unittest.TestCase):
    def make_store(self):
        import psycopg
        from psycopg.rows import dict_row

        from app.outreach.store import DbStore
        self.conn = lambda: psycopg.connect(URL, autocommit=True, row_factory=dict_row)
        self.ACTOR = str(uuid.uuid4())
        with self.conn() as c:
            for _ in range(2):                                     # safe to run twice
                c.execute((ROOT / "db/migrations/033_outreach.sql").read_text())
            c.execute("truncate outreach_people, outreach_messages, outreach_settings")
            c.execute("insert into auth.users (id, email) values (%s, %s)", (self.ACTOR, f"{self.ACTOR}@x.test"))
            c.execute("""insert into clinicians (id, role, registration_body, level, verification_status, consent_version)
                         values (%s, 'psychologist', 'RCI', 'L2', 'verified', 'v1')""", (self.ACTOR,))
        return DbStore(self.conn)

    def test_tables_are_closed_and_audit_has_no_names(self):
        self.add(row("a"))
        with self.conn() as c:
            rls = c.execute("select relrowsecurity as on from pg_class where relname like 'outreach_%%' and relkind = 'r'").fetchall()
            self.assertEqual([r["on"] for r in rls], [True] * 3)
            log = c.execute("select detail from admin_audit where actor_id = %s", (self.ACTOR,)).fetchall()
        self.assertEqual([r["detail"] for r in log], [{"added": 1}])

    def test_two_admins_at_once_cant_pass_the_limit(self):
        from concurrent.futures import ThreadPoolExecutor
        self.settings(daily_limit=3)
        self.add(*[row(f"p{i}") for i in range(8)])
        ids = [p["id"] for p in self.svc.home()["people"]]

        def one(pid):
            try:
                self.svc.sent(pid, 1, False, self.ACTOR)
                return 1
            except OutreachError:
                return 0
        with ThreadPoolExecutor(8) as ex:
            self.assertEqual(sum(ex.map(one, ids)), 3)


@unittest.skipUnless(HAVE, "needs fastapi, httpx")
class ApiTest(unittest.TestCase):
    H = {"Authorization": "admin"}

    def client(self, svc):
        app = FastAPI()

        def admin(authorization: str = Header("")):
            if authorization != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin-1"}
        outreach_api.install(app, svc, admin)
        return TestClient(app), app

    def test_every_route_is_admin_only(self):
        c, app = self.client(OutreachService(MemoryStore(), FakeCrm()))
        n = 0
        for r in app.routes:
            if r.path.startswith("/v1/admin/outreach"):
                for m in r.methods:
                    n += 1
                    self.assertEqual(c.request(m, r.path.replace("{pid}", str(uuid.uuid4())), json={}).status_code, 403, r.path)
        self.assertGreaterEqual(n, 10)

    def test_off_means_only_a_status(self):
        c, _ = self.client(None)
        self.assertEqual(c.get("/v1/admin/outreach", headers=self.H).json(), {"enabled": False})
        self.assertEqual(c.get("/v1/admin/outreach/list", headers=self.H).status_code, 404)
        env = {k: os.environ.pop(k, None) for k in ("OUTREACH_ENABLED", "SOCIAL_ENABLED")}
        try:
            os.environ["SOCIAL_ENABLED"] = "1"
            self.assertIsNone(build(type("C", (), {"dev_mode": True}), None))
            os.environ["OUTREACH_ENABLED"] = "1"
            self.assertIsNotNone(build(type("C", (), {"dev_mode": True}), None))
        finally:
            for k, v in env.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v

    def test_the_whole_flow(self):
        c, _ = self.client(OutreachService(MemoryStore(), FakeCrm(), clock=lambda: T0))
        base = "/v1/admin/outreach"
        self.assertEqual(c.post(f"{base}/import", headers=self.H, json={"rows": [{**row(), "email": "a@b.in"}], "has_titles": False}).status_code,
                         422, "email addresses are refused")
        body = {"rows": [row(first="<img src=x onerror=alert(1)>")], "has_titles": False}
        self.assertEqual(c.post(f"{base}/import", headers=self.H, json=body).json()["added"], 0, "a preview unless asked to save")
        self.assertEqual(c.post(f"{base}/import", headers=self.H, json={**body, "dry_run": False}).json()["added"], 1)
        r = c.put(f"{base}/settings", headers=self.H, json={"demo_link": "http://x.in"})
        self.assertEqual((r.status_code, r.json()["detail"]["message"]), (422, "Demo link: The demo link must start with https://"))
        self.assertEqual(c.put(f"{base}/settings", headers=self.H, json={"my_name": "Asha"}).status_code, 200)
        p = c.get(f"{base}/list", headers=self.H).json()["people"][0]
        self.assertNotIn("code", p)
        self.assertEqual(c.post(f"{base}/people/{p['id']}/sent", headers=self.H, json={"step": 1}).status_code, 200)
        again = c.post(f"{base}/people/{p['id']}/sent", headers=self.H, json={"step": 1})
        self.assertEqual((again.status_code, again.json()["detail"]["error"]), (409, "stale"))
        self.assertEqual(c.post(f"{base}/people/{p['id']}/status", headers=self.H, json={"status": "check"}).status_code, 422)
        self.assertEqual(c.delete(f"{base}/people/{p['id']}", headers=self.H).status_code, 200)
        self.assertEqual(c.post(f"{base}/people/{p['id']}/undo", headers=self.H).status_code, 404)


@unittest.skipUnless(HAVE, "needs fastapi, httpx")
class CrmTest(unittest.TestCase):
    def test_calls_follow_the_redirect_and_never_log_who(self):
        seen = []

        def handler(req):
            if req.method == "POST":
                seen.append(json.loads(req.content))
                return httpx.Response(302, headers={"location": "https://script.googleusercontent.com/echo"})
            return httpx.Response(200, json={"ok": True, "booked": [{"code": "abcdefgh23", "date": "2026-12-30"}, {"code": "<x>"}, 5]})
        crm = Crm("https://script.google.com/macros/s/x/exec", "k", httpx.MockTransport(handler))
        self.assertEqual(crm.booked(), {"abcdefgh23": "2026-12-30"})
        crm.add_lead({"code": "abcdefgh23", "name": "Priya", "title": "", "company": "", "profile_url": "u"}, "9876543210")
        self.assertEqual((seen[1]["op"], seen[1]["key"], seen[1]["phone"]), ("outreachLead", "k", "9876543210"))
        for bad in (lambda r: httpx.Response(200, text="<html>"), lambda r: httpx.Response(200, json={"ok": False, "error": "bad_key"})):
            with self.assertLogs("outreach", "WARNING") as logs, self.assertRaises(CrmError):
                Crm("https://script.google.com/x", "k", httpx.MockTransport(bad)).add_lead(
                    {"code": "c", "name": "Priya", "title": "", "company": "", "profile_url": "https://www.linkedin.com/in/priya"})
            self.assertNotIn("riya", " ".join(logs.output))
        self.assertFalse(Crm("https://evil.test/x", "k").ready)
        self.assertFalse(Crm("https://script.google.com/x", "").ready)


class AdminPageTest(unittest.TestCase):
    def test_no_top_level_name_is_used_twice(self):
        names: dict[str, str] = {}
        for f in sorted(WEB.glob("*.js")):
            for n in re.findall(r"^(?:async )?(?:function\*?|const|let|var|class) +([\w$]+)", f.read_text(), re.M):
                self.assertNotIn(n, names, f"{n} is in {f.name} and {names.get(n)}")
                names[n] = f.name
                if f.name == "outreach.js":
                    self.assertRegex(n, r"(?i)outreach")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_connections_file_is_read_in_the_browser(self):
        r = subprocess.run(["node", str(ROOT / "tests" / "outreach_file.mjs"), str(WEB / "outreach.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
