"""Support tickets, the Support portal (/v1/support-desk) and the admin's AI status page over HTTP (owner, 27 Dec 2026;
app/support_api.py, app/ai_gate_api.py). Memory storage always; the same flow against Postgres when TEST_DATABASE_URL
is set."""
import importlib.util
import os
import unittest
import uuid

HAVE_FASTAPI = importlib.util.find_spec("fastapi") is not None and importlib.util.find_spec("httpx") is not None
URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = HAVE_FASTAPI and bool(URL) and importlib.util.find_spec("psycopg") is not None


class Mail:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, subject, body))


def no_phone_numbers(text):
    if any(ch.isdigit() for ch in text.replace(" ", "")) and sum(ch.isdigit() for ch in text) >= 10:
        raise ValueError("identifiers")


def build(store, admins):
    from fastapi import FastAPI, Header, HTTPException
    from fastapi.testclient import TestClient

    from app import ai_gate, ai_gate_api, support_api

    def current_user(x_user: str = Header(...)):
        return {"id": x_user, "email": None}

    def admin(x_user: str = Header(...)):
        if x_user not in admins:
            raise HTTPException(403, "admin only")
        return {"id": x_user}

    class Router:
        model = "test-model"

        def run_structured(self, system, user, schema, max_tokens):
            return {"ok": True}, None

    app = FastAPI()
    mail = Mail()
    support = support_api.Support(store, mail)
    support_api.install(app, support, current_user=current_user, is_admin=lambda u: u["id"] in admins,
                        clean_note=no_phone_numbers)
    gate = ai_gate.Gate(ai_gate.MemoryStore())
    ai_gate_api.install(app, gate, admin=admin, support=support, router=Router())

    @app.post("/v1/reels/{rid}/start")
    def start(rid: str):
        return {"started": rid}

    return TestClient(app), mail, gate, support


def as_(uid):
    return {"x-user": uid}


class Flow:
    """The whole ticket life, run on memory and on Postgres."""

    def run_flow(self, store, ids):
        counsellor, admin, agent, other = ids
        client, mail, gate, support = build(store, {admin})

        # Report a problem: who they are comes from the account, never from the request.
        r = client.post("/v1/support/tickets", headers=as_(counsellor),
                        json={"screen": "AI scripts", "error_code": "generation_failed",
                              "error_message": "Something went wrong", "note": "Marathi script didn't save",
                              "app_version": "1.4.0", "device": "Pixel 7"})
        self.assertEqual(r.status_code, 200, r.text)
        tid = r.json()["id"]
        self.assertEqual(client.post("/v1/support/tickets", headers=as_(counsellor),
                                     json={"email": "someone@else.test"}).status_code, 422)
        r = client.post("/v1/support/tickets", headers=as_(counsellor),
                        json={"screen": "Consult", "note": "client called from 98765 43210"})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        self.assertEqual(len(mail.sent), 1)
        to, subject, body = mail.sent[0]
        self.assertEqual(to, "yourcounselor@fabeminds.com")
        self.assertIn("AI scripts", subject)
        self.assertIn(self.email(counsellor), body)
        self.assertIn("Pixel 7", body)

        # The Support portal: the support team and admins only.
        self.assertEqual(client.get("/v1/support-desk/tickets", headers=as_(agent)).status_code, 403)
        self.assertEqual(client.get("/v1/support-desk/me", headers=as_(admin)).json()["is_admin"], True)
        r = client.post("/v1/support-desk/staff", headers=as_(admin), json={"email": "nobody@nowhere.test"})
        self.assertEqual(r.status_code, 404)
        r = client.post("/v1/support-desk/staff", headers=as_(admin), json={"email": self.email(agent).upper()})
        self.assertEqual([s["email"] for s in r.json()["staff"]], [self.email(agent)])
        self.assertEqual(client.get("/v1/support-desk/me", headers=as_(agent)).json(),
                         {"email": self.email(agent), "is_admin": False})
        self.assertEqual(client.get("/v1/support-desk/staff", headers=as_(agent)).status_code, 403,
                         "the support team can't add people")
        self.assertEqual(client.get("/v1/admin/ai-status", headers=as_(agent)).status_code, 403,
                         "nor open the admin")

        d = client.get("/v1/support-desk/tickets", headers=as_(agent)).json()
        self.assertEqual([t["id"] for t in d["tickets"]], [tid])
        self.assertEqual((d["counts"]["pending"], d["counts"]["resolved"]), (1, 0))
        t = d["tickets"][0]
        self.assertEqual((t["name"], t["email"], t["mobile"]), (self.name(counsellor), self.email(counsellor),
                                                               self.mobile(counsellor)))
        self.assertEqual(client.get("/v1/support-desk/tickets?q=marathi", headers=as_(agent)).json()["tickets"][0]
                         ["id"], tid)
        self.assertEqual(client.get("/v1/support-desk/tickets?q=zzz", headers=as_(agent)).json()["tickets"], [])

        # Assign to me, in progress, a note, resolve, reopen.
        r = client.put(f"/v1/support-desk/tickets/{tid}", headers=as_(agent), json={"assign": "me",
                                                                                     "status": "in_progress"})
        self.assertEqual((r.json()["ticket"]["status"], r.json()["ticket"]["assigned_to"]), ("in_progress", agent))
        self.assertEqual(len(client.get("/v1/support-desk/tickets?mine=true", headers=as_(agent)).json()["tickets"]), 1)
        self.assertEqual(client.get("/v1/support-desk/tickets?mine=true", headers=as_(admin)).json()["tickets"], [])
        r = client.post(f"/v1/support-desk/tickets/{tid}/notes", headers=as_(agent),
                        json={"note": "Called them; the fix is in the next update."})
        self.assertEqual(r.status_code, 200)
        r = client.put(f"/v1/support-desk/tickets/{tid}", headers=as_(agent), json={"status": "resolved"})
        self.assertEqual(r.json()["ticket"]["status"], "resolved")
        self.assertIsNotNone(r.json()["ticket"]["resolved_at"])
        self.assertEqual([e["action"] for e in r.json()["events"]], ["created", "status", "assigned", "note", "status"])
        self.assertEqual(r.json()["events"][-1]["actor_email"], self.email(agent))
        self.assertEqual(client.get("/v1/support-desk/tickets", headers=as_(agent)).json()["tickets"], [],
                         "resolved tickets leave Pending")
        self.assertEqual(len(client.get("/v1/support-desk/tickets?status=resolved", headers=as_(agent))
                             .json()["tickets"]), 1)
        r = client.put(f"/v1/support-desk/tickets/{tid}", headers=as_(admin), json={"status": "open",
                                                                                     "priority": "urgent"})
        self.assertEqual((r.json()["ticket"]["status"], r.json()["ticket"]["resolved_at"]), ("open", None))
        self.assertEqual(client.get(f"/v1/support-desk/tickets/{uuid.uuid4()}", headers=as_(agent)).status_code, 404)

        # The counsellor sees where their reports stand.
        mine = client.get("/v1/support/tickets", headers=as_(counsellor)).json()["tickets"]
        self.assertEqual([(m["id"], m["status"]) for m in mine], [(tid, "open")])
        self.assertEqual(client.get("/v1/support/tickets", headers=as_(other)).json()["tickets"], [])

        # The AI safety gate's automatic ticket: high priority, emailed, and in the same person's history.
        support.auto(counsellor, "AI scripts", "generation_failed")
        d = client.get("/v1/support-desk/tickets", headers=as_(agent)).json()
        auto = next(t for t in d["tickets"] if t["source"] == "auto")
        self.assertEqual((auto["priority"], auto["email"]), ("high", self.email(counsellor)))
        self.assertIn("automatic ticket", mail.sent[-1][1])
        self.assertEqual([h["id"] for h in client.get(f"/v1/support-desk/tickets/{auto['id']}", headers=as_(agent))
                          .json()["history"]], [tid])

        # Ten reports a day at most.
        for _ in range(9):
            client.post("/v1/support/tickets", headers=as_(counsellor), json={"screen": "x"})
        self.assertEqual(client.post("/v1/support/tickets", headers=as_(counsellor), json={}).status_code, 429)

        # Removed from the team: no access.
        client.delete(f"/v1/support-desk/staff/{agent}", headers=as_(admin))
        self.assertEqual(client.get("/v1/support-desk/tickets", headers=as_(agent)).status_code, 403)


@unittest.skipUnless(HAVE_FASTAPI, "fastapi not installed")
class MemorySupportTests(Flow, unittest.TestCase):
    def setUp(self):
        from app import support_api
        self.ids = [str(uuid.uuid4()) for _ in range(4)]
        self.people = {i: {"name": f"Dr {n}", "email": f"{n.lower()}@clinic.test", "mobile": f"+9198765000{k}"}
                       for k, (i, n) in enumerate(zip(self.ids, ("Asha", "Admin", "Agent", "Other")))}
        self.store = support_api.MemoryTickets(self.people)

    def email(self, uid):
        return self.people[uid]["email"]

    def name(self, uid):
        return self.people[uid]["name"]

    def mobile(self, uid):
        return self.people[uid]["mobile"]

    def test_the_whole_ticket_life(self):
        self.run_flow(self.store, self.ids)


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class DbSupportTests(Flow, unittest.TestCase):
    def setUp(self):
        import psycopg

        from app import db
        db._DSN = URL
        self.ids = [str(uuid.uuid4()) for _ in range(4)]
        with psycopg.connect(URL, autocommit=True) as c:
            c.execute("delete from support_tickets")
            for k, i in enumerate(self.ids):
                c.execute("insert into auth.users (id, email) values (%s,%s)", (i, f"sup-{i[:8]}@clinic.test"))
                c.execute("""insert into clinicians (id, role, registration_body, full_name, level, verification_status,
                               consent_version, mobile) values (%s,'psychologist','RCI',%s,'L2','verified','v1',%s)""",
                          (i, f"Dr Support {k}", f"+91987650000{k}"))

    def tearDown(self):
        from app import db
        for i in self.ids:
            db.delete_account(i)

    def email(self, uid):
        return f"sup-{uid[:8]}@clinic.test"

    def name(self, uid):
        return f"Dr Support {self.ids.index(uid)}"

    def mobile(self, uid):
        return f"+91987650000{self.ids.index(uid)}"

    def test_the_whole_ticket_life_in_postgres(self):
        from app import db, support_api
        self.run_flow(support_api.DbTickets(db._conn), self.ids)
        with db._conn() as c:
            left = c.execute("select count(*) n from support_tickets where user_id = any(%s::uuid[])",
                             (self.ids,)).fetchone()["n"]
        self.assertGreater(left, 0)


@unittest.skipUnless(HAVE_FASTAPI, "fastapi not installed")
class AiStatusApiTests(unittest.TestCase):
    def setUp(self):
        from app import support_api
        self.client, self.mail, self.gate, _ = build(support_api.MemoryTickets(), {"admin"})

    def test_status_switches_limits_test_now_and_alerts(self):
        c, admin = self.client, as_("admin")
        self.assertEqual(c.get("/v1/admin/ai-status", headers=as_("someone")).status_code, 403)
        d = c.get("/v1/admin/ai-status", headers=admin).json()
        self.assertEqual([f["state"] for f in d["features"]], ["Working"] * 4)
        d = c.put("/v1/admin/ai-status/features", headers=admin, json={"feature": "videos", "on": False}).json()
        self.assertEqual(d["features"][2]["state"], "Off")
        r = c.post("/v1/reels/r1/start")
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (503, "feature_off"))
        c.put("/v1/admin/ai-status/features", headers=admin, json={"feature": "videos", "on": True})
        self.assertEqual(c.post("/v1/reels/r1/start").status_code, 200)
        self.assertEqual(c.put("/v1/admin/ai-status/limits", headers=admin,
                               json={"limits": {"failures_per_day": 0}}).status_code, 422)
        d = c.put("/v1/admin/ai-status/limits", headers=admin, json={"limits": {"daily_spend_inr": 3000}}).json()
        self.assertEqual(d["limits"]["daily_spend_inr"], 3000)
        r = c.post("/v1/admin/ai-status/test", headers=admin, json={"feature": "scripts"}).json()
        self.assertTrue(r["ok"], r)
        self.assertIn("test-model", r["message"])

        cid = str(uuid.uuid4())
        for _ in range(2):
            t = self.gate.begin("scripts", cid, "10.0.0.1")
            self.gate.finish(t, True, "generation_failed")
        d = c.get("/v1/admin/ai-status", headers=admin).json()
        self.assertEqual([s["clinician_id"] for s in d["stopped"]], [cid])
        self.assertEqual([a["kind"] for a in d["alerts"]], ["counsellor_stopped"])
        self.assertTrue(any("alert" in s for _, s, _ in self.mail.sent), "the alert is emailed")
        self.assertTrue(any("automatic ticket" in s for _, s, _ in self.mail.sent))
        c.post("/v1/admin/ai-status/unblock", headers=admin, json={"clinician_id": cid})
        self.assertEqual(c.get("/v1/admin/ai-status", headers=admin).json()["stopped"], [])
        aid = d["alerts"][0]["id"]
        self.assertEqual(c.post(f"/v1/admin/alerts/{aid}/dismiss", headers=admin).json()["alerts"], [])


    def test_resolving_the_ticket_lifts_the_stop_and_tells_the_counsellor(self):
        c, admin = self.client, as_("admin")
        cid = str(uuid.uuid4())
        for _ in range(2):
            self.gate.finish(self.gate.begin("scripts", cid, "10.0.0.1"), True, "generation_failed")
        stopped = c.get("/v1/admin/ai-status", headers=admin).json()["stopped"]
        tid = stopped[0]["ticket_id"]
        self.assertTrue(tid)
        t = c.get(f"/v1/support-desk/tickets/{tid}", headers=admin).json()["ticket"]
        self.assertEqual((t["source"], t["priority"], t["status"]), ("auto", "high", "open"))
        self.mail.sent.clear()
        c.put(f"/v1/support-desk/tickets/{tid}", headers=admin, json={"status": "resolved"})
        self.assertEqual(c.get("/v1/admin/ai-status", headers=admin).json()["stopped"], [], "lifted at once")
        self.gate.finish(self.gate.begin("scripts", cid, "10.0.0.1"), False)
        fixed = [(to, s) for to, s, _ in self.mail.sent if "fixed" in s]
        self.assertEqual(fixed, [("dev@example.com", "YourCounselor: the issue is fixed")])

        # Switch back on in AI status resolves the ticket too.
        for _ in range(2):
            self.gate.finish(self.gate.begin("guides", cid, "10.0.0.1"), True, "generation_failed")
        tid2 = c.get("/v1/admin/ai-status", headers=admin).json()["stopped"][0]["ticket_id"]
        c.post("/v1/admin/ai-status/unblock", headers=admin, json={"clinician_id": cid})
        t = c.get(f"/v1/support-desk/tickets/{tid2}", headers=admin).json()["ticket"]
        self.assertEqual(t["status"], "resolved")

    def test_a_long_wait_turns_the_ticket_urgent_and_reminds_support(self):
        c, admin = self.client, as_("admin")
        cid = str(uuid.uuid4())
        for _ in range(2):
            self.gate.finish(self.gate.begin("scripts", cid, "10.0.0.1"), True, "generation_failed")
        from datetime import timedelta
        self.gate.store.blocks_[0]["since"] -= timedelta(hours=5)
        self.mail.sent.clear()
        h = c.get("/v1/admin/health", headers=admin).json()
        self.assertIn("Waiting 5 h", h["items"][0]["message"])
        tid = self.gate.store.blocks_[0]["ticket_id"]
        self.assertEqual(c.get(f"/v1/support-desk/tickets/{tid}", headers=admin).json()["ticket"]["priority"],
                         "urgent")
        self.assertTrue(any("still waiting" in s for _, s, _ in self.mail.sent))

    def test_alert_emails_at_most_five_an_hour_then_one_summary(self):
        for i in range(8):
            self.gate.store.add_alert("x", f"k{i}", f"Alert {i}", "m", {})
            self.gate.on_flush()
        alerts = [s for _, s, _ in self.mail.sent if s.startswith("YourCounselor alert")]
        self.assertEqual(len(alerts), 5, alerts)
        self.assertEqual(len(self.gate.store.open_alerts()), 8, "every alert still shows in the admin")
        for a in self.gate.store.alerts:
            if a["emailed"]:
                a["emailed"] -= __import__("datetime").timedelta(hours=2)
        self.gate.on_flush()
        last = [s for _, s, _ in self.mail.sent if s.startswith("YourCounselor alert")][-1]
        self.assertEqual(last, "YourCounselor alert: Alert 7 (+2 more)")

    def test_health_and_allow_today(self):
        c, admin = self.client, as_("admin")
        self.assertEqual(c.get("/v1/admin/health", headers=as_("someone")).status_code, 403)
        self.assertEqual(c.get("/v1/admin/health", headers=admin).json()["items"], [])
        self.gate.spend_today = lambda: 5000.0
        item = c.get("/v1/admin/health", headers=admin).json()["items"][0]
        self.assertEqual((item["level"], item["action"]["do"]), ("red", "override"))
        d = c.post("/v1/admin/ai-status/allow-today", headers=admin, json={"what": "spend"}).json()
        self.assertFalse(d["spend_hit"])
        self.assertEqual(c.get("/v1/admin/health", headers=admin).json()["items"], [])
        self.assertEqual(c.post("/v1/internal/ai-gate/sweep").status_code, 403, "only the scheduler")


if __name__ == "__main__":
    unittest.main()
