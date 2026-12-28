"""Webinar demo codes over HTTP, against a real Postgres (migration 035). The app runs in DEV_MODE; the billing and
booking stores are the real database, and the demo's own access checks run for real (only sign-in is faked).
Skipped without TEST_DATABASE_URL.

What must hold (owner, 27 December 2026):
- the admin's limits hold: sign-ups in all and per day, the window, the on/off switch;
- one demo per account and per mobile number; verified accounts and accounts with a plan get none;
- a demo gives Growth Studio credits, a booking page and the calendar for its hours, and never the clinical assistant
  or a level;
- the demo page is hidden from search, takes at most 5 test bookings and emails only the counsellor;
- buying a plan keeps the account and removes the demo page; without a plan the account is kept (locked) and its
  demo content goes after 7 days."""
import base64
import importlib.util
import os
import unittest
import uuid
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE = bool(URL) and all(importlib.util.find_spec(m) for m in ("fastapi", "httpx", "psycopg", "cryptography",
                                                                "anthropic"))

if HAVE:
    os.environ["DEV_MODE"] = "1"
    import psycopg
    from fastapi.testclient import TestClient

    from app import billing, billing_db, booking, booking_api, booking_db, db, demo, main
    db._DSN = URL

UTC = timezone.utc


def _sql(q, *a):
    with psycopg.connect(URL, autocommit=True, row_factory=psycopg.rows.dict_row) as c:
        cur = c.execute(q, a)
        return cur.fetchall() if cur.description else None


@unittest.skipUnless(HAVE, "TEST_DATABASE_URL not set")
class DemoApiTests(unittest.TestCase):
    def setUp(self):
        self.admin_id = self.person("verified", admin=True)
        self.who = self.admin_id
        self.emails = {}                     # who → the sign-in email the session proves
        main.app.dependency_overrides[main.current_user] = lambda: {"id": self.who,
                                                                    "proven_email": self.emails.get(self.who)}

        def adm():
            row = db.get_clinician(self.who)
            if not row.get("is_admin"):
                raise main.HTTPException(403, "admin only")
            return {**row, "id": self.who}
        main.app.dependency_overrides[main.admin] = adm
        b, k = main.BILLING, main.BOOKING
        self.saved = (b.store, b.store_on, k.cfg, k.store, k.store_on, k.sealer, k.mailer, k.limit)
        b.store, b.store_on = billing_db, (lambda: True)
        billing_db.save_config(billing.validate({"enabled": True}), self.admin_id, {"test": [None, None]})
        b.forget_config()
        k.cfg = SimpleNamespace(public_base_url="https://yc.test", cron_token="cron-secret-123")
        k.store, k.store_on = booking_db, (lambda: True)
        k.sealer = booking.Sealer(base64.b64encode(os.urandom(32)).decode())
        k.mailer, k.limit = None, booking_api._RateLimit(1000, 600)
        self.client = TestClient(main.app)
        self.code = "WEB" + uuid.uuid4().hex[:6].upper()

    def tearDown(self):
        main.app.dependency_overrides.clear()
        b, k = main.BILLING, main.BOOKING
        b.store, b.store_on, k.cfg, k.store, k.store_on, k.sealer, k.mailer, k.limit = self.saved
        b.forget_config()

    # --- helpers --------------------------------------------------------------------------------
    def person(self, status="pending", admin=False, mobile=None) -> str:
        cid = str(uuid.uuid4())
        mobile = mobile or "+9198" + str(uuid.uuid4().int)[:8]
        _sql("insert into auth.users (id, email) values (%s,%s)", cid, f"d-{cid[:8]}@test")
        _sql("""insert into clinicians (id, full_name, role, registration_body, level, verification_status,
                  consent_version, is_admin, mobile) values (%s,'Meera Joshi','psychologist','RCI',%s,%s,'v1',%s,%s)""",
             cid, "L2" if status == "verified" else None, status, admin, mobile)
        return cid

    def as_(self, who):
        self.who = who
        return self.client

    def make_code(self, **over):
        now = datetime.now(UTC)
        body = {"code": self.code.lower(), "label": "Webinar 27 Dec", "max_signups": 3, "daily_limit": 2,
                "starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=6)).isoformat(),
                **over}
        r = self.as_(self.admin_id).post("/v1/admin/demos", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["code"]

    def redeem(self, who, code=None, device="each"):
        """device "each": a phone of this account's own (one per person); None: no phone ID (the web panel)."""
        body = {"code": f"  {(code or self.code).lower()} "}
        if device:
            body["device"] = f"phone-{who}" if device == "each" else device
        return self.as_(who).post("/v1/demo/redeem", json=body)

    def demo_row(self, who):
        return _sql("select * from demo_redemptions where clinician_id=%s", who)[0]

    def book(self, slug, at: datetime, n: int):
        return self.client.post(f"/v1/public/booking/{slug}", json={
            "starts_at": at.astimezone(UTC).isoformat().replace("+00:00", "Z"), "first_name": "Test",
            "email": f"tester{n}-{uuid.uuid4().hex[:6]}@example.com", "consent": True})

    # --- cheating (owner, 28 Dec 2026): one demo per phone, no throwaway emails ---------------------------------
    def test_one_demo_per_phone_whatever_the_email_or_mobile(self):
        self.make_code(max_signups=10, daily_limit=None)
        first, second = self.person(), self.person()      # two emails, two mobile numbers, one phone
        phone, other = uuid.uuid4().hex[:16], uuid.uuid4().hex[:16]
        self.assertEqual(self.redeem(first, device=phone).status_code, 200)
        r = self.redeem(second, device=phone.upper())
        self.assertEqual((r.status_code, r.json()["detail"]["message"]), (409, demo.DEVICE_USED))
        self.assertEqual(self.redeem(second, device=other).status_code, 200, "another phone is fine")
        row = self.demo_row(first)
        self.assertRegex(row["device"], r"^[0-9a-f]{64}$")
        self.assertNotIn(phone, row["device"], "a one-way hash, never the phone's ID")

    def test_no_phone_id_no_demo(self):
        self.make_code()
        r = self.redeem(self.person(), device=None)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "device_needed"))
        self.assertIn("app on your phone", r.json()["detail"]["message"])

    def test_throwaway_email_refused(self):
        self.make_code()
        who = self.person()
        self.emails[who] = "someone@sub.mailinator.com"
        r = self.redeem(who)
        self.assertEqual((r.status_code, r.json()["detail"]["message"]), (422, demo.DISPOSABLE_EMAIL))
        self.emails[who] = "someone@gmail.com"
        self.assertEqual(self.redeem(who).status_code, 200)

    # --- the whole journey --------------------------------------------------------------------
    def test_a_webinar_demo_from_code_to_plan(self):
        made = self.make_code()
        self.assertEqual((made["code"], made["credits"], made["hours"], made["enabled"]), (self.code, 4, 24, True))
        a, b, c = self.person(), self.person(), self.person()

        # A signs up and types the code (any case, spaces around it).
        r = self.redeem(a)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["demo"]
        self.assertEqual((d["active"], d["ended"], r.json()["credits"]), (True, False, 4))
        slug = d["booking_slug"]
        self.assertRegex(slug, r"^demo-[a-z0-9]{6}$")
        ends = datetime.fromisoformat(d["ends_at"])
        self.assertAlmostEqual((ends - datetime.now(UTC)).total_seconds(), 24 * 3600, delta=120)
        self.assertEqual(billing_db.balance(a)["growth"], 4, "4 Growth Studio credits, once")

        me = self.as_(a).get("/v1/me").json()
        self.assertTrue(me["demo"]["active"])
        self.assertEqual(set(me["features"]["unlocked"]), {"booking", "appointments"},
                         "the booking page and calendar only: no library, PDFs or AI-Guided reports")
        self.assertIsNone(me["level"])

        # Growth Studio and the calendar open; the clinical assistant does not, and no level is given.
        g = main.growth_clinician({"id": a})
        self.assertEqual((g["level"], g["demo"]), (None, True))
        main.booking_clinician({"id": a})
        with self.assertRaises(main.HTTPException) as e:
            main.verified_clinician({"id": a})
        self.assertEqual(e.exception.status_code, 403)
        consult = self.as_(a).post("/v1/consult", json={"text": "x" * 40, "deid_attested": True, "mode": "B"})
        self.assertEqual(consult.status_code, 403, "no clinical assistant in a demo")
        cal = self.as_(a).get("/v1/calendar")
        self.assertEqual(cal.status_code, 200, cal.text)
        self.assertEqual(cal.json()["booking_url"], f"https://yc.test/{slug}")

        # One demo per account and per mobile number.
        self.assertEqual(self.redeem(a).status_code, 409)
        twin = self.person(mobile=db.get_clinician(a)["mobile"])
        self.assertEqual(self.redeem(twin).json()["detail"]["error"], "already_used")
        # Verified accounts get none.
        self.assertEqual(self.redeem(self.person("verified")).json()["detail"]["error"], "not_new")

        # Today's limit (2): B gets in, C is told it is full.
        self.assertEqual(self.redeem(b).status_code, 200)
        full = self.redeem(c)
        self.assertEqual((full.status_code, full.json()["detail"]["message"]), (410, "This demo code is full or has ended."))
        self.assertEqual(self.redeem(c, "NOPE-123").status_code, 404)

        # The demo page: hidden from search, a banner, 5 test bookings, emails to the counsellor only.
        page = self.client.get(f"/{slug}")
        self.assertEqual(page.headers.get("x-robots-tag"), "noindex, nofollow")
        self.assertIsNone(self.client.get("/dr-someone").headers.get("x-robots-tag"))
        prof = self.client.get(f"/v1/public/booking/{slug}").json()
        self.assertTrue(prof["demo"])
        day = date.today() + timedelta(days=2)
        tz = booking.zone("Asia/Kolkata")
        for n in range(6):
            r = self.book(slug, datetime.combine(day, time(10, 0), tzinfo=tz) + timedelta(minutes=30 * n), n)
            self.assertEqual(r.status_code, 200 if n < 5 else 409, r.text)
        self.assertEqual(r.json()["detail"]["error"], "demo_full")
        to = {x["recipient"] for x in _sql("""select n.recipient from booking_notifications n
                                              join appointments p on p.id = n.appointment_id
                                              where p.clinician_id=%s""", a)}
        self.assertEqual(to, {"consultant"}, "nobody who made a test booking is emailed")

        # The demo link stays the demo's, and nobody can choose a demo- link.
        s = {k: v for k, v in self.as_(a).get("/v1/calendar").json()["settings"].items() if k != "photo_version"}
        moved = self.as_(a).put("/v1/calendar/settings", json={**s, "slug": "meera-joshi"})
        self.assertEqual(moved.status_code, 422)
        same = self.as_(a).put("/v1/calendar/settings", json={**s, "bio": "Testing the page."})
        self.assertEqual(same.status_code, 200, same.text)

        # The admin sees the numbers and who signed up.
        codes = {x["code"]: x for x in self.as_(self.admin_id).get("/v1/admin/demos").json()["codes"]}
        row = codes[self.code]
        self.assertEqual((row["signups"], row["signups_today"], row["paid"], row["running"]), (2, 2, 0, 2))
        people = self.as_(self.admin_id).get(f"/v1/admin/demos/{row['id']}/signups").json()["signups"]
        self.assertEqual(len(people), 2)
        self.assertEqual(set(people[0]), {"name", "email", "mobile", "signed_up", "ends_at", "paid", "verified"})
        self.assertEqual(self.as_(a).get("/v1/admin/demos").status_code, 403, "admins only")

        # B buys a plan during the demo: account and credits stay, the demo page and its bookings go.
        b_slug = _sql("select slug from booking_settings where clinician_id=%s", b)[0]["slug"]
        self.book(b_slug, datetime.combine(day, time(11, 0), tzinfo=tz), 9)
        billing_db.admin_grant(b, "practice", self.admin_id, "paid at the webinar", main.BILLING.config()[1], None, 30)
        self.assertIsNotNone(self.demo_row(b)["paid_at"])
        self.assertEqual(_sql("select count(*) n from appointments where clinician_id=%s", b)[0]["n"], 0)
        self.assertEqual(_sql("select count(*) n from booking_settings where clinician_id=%s", b)[0]["n"], 0)
        self.assertEqual(self.client.get(f"/v1/public/booking/{b_slug}").status_code, 404)
        self.assertEqual(billing_db.balance(b)["growth"], 4)
        # Owner, 27 Dec 2026: no waiting for what isn't clinical. Growth Studio and the calendar stay open; the
        # clinical assistant and the public booking page wait for verification.
        main.growth_clinician({"id": b})
        self.assertFalse(main.booking_clinician({"id": b})["demo_page"])
        with self.assertRaises(main.HTTPException):
            main.verified_clinician({"id": b})
        cal = self.as_(b).get("/v1/calendar").json()
        self.assertTrue(cal["page_waits_for_verification"])
        s_b = {**{k: v for k, v in cal["settings"].items() if k != "photo_version"}, "slug": "meera-" + b[:6],
               "enabled": True}
        self.assertEqual(self.as_(b).put("/v1/calendar/settings", json=s_b).status_code, 200)
        self.assertEqual(self.client.get(f"/v1/public/booking/meera-{b[:6]}").status_code, 404,
                         "their own page goes live once the registration is checked")
        _sql("update clinicians set verification_status='verified', level='L2' where id=%s", b)
        self.assertEqual(self.client.get(f"/v1/public/booking/meera-{b[:6]}").status_code, 200)
        _sql("update clinicians set verification_status='pending', level=null where id=%s", b)
        me_b = self.as_(b).get("/v1/me").json()["demo"]
        self.assertEqual((me_b["paid"], me_b["ended"]), (True, False))
        codes = {x["code"]: x for x in self.as_(self.admin_id).get("/v1/admin/demos").json()["codes"]}
        self.assertEqual(codes[self.code]["paid"], 1)

        # A's demo ends without a plan: locked on "Choose a plan", page gone, but plans can still be bought.
        _sql("update demo_redemptions set ends_at = now() - interval '1 minute' where clinician_id=%s", a)
        _sql("update entitlements set expires_at = now() - interval '1 minute' where clinician_id=%s and plan='demo'", a)
        me = self.as_(a).get("/v1/me").json()
        self.assertEqual((me["demo"]["active"], me["demo"]["ended"]), (False, True))
        self.assertEqual(me["features"]["unlocked"], [])
        for dep in (main.growth_clinician, main.booking_clinician):
            with self.assertRaises(main.HTTPException):
                dep({"id": a})
        main.billing_clinician({"id": a})
        self.assertEqual(self.as_(a).get("/v1/billing/me").status_code, 200)
        self.assertEqual(self.client.get(f"/v1/public/booking/{slug}").status_code, 404)
        self.assertEqual(billing_db.balance(a)["growth"], 0)

        # B's demo hours end too: having paid, Growth Studio and the calendar stay open.
        _sql("update demo_redemptions set ends_at = now() - interval '1 minute' where clinician_id=%s", b)
        main.growth_clinician({"id": b})
        main.booking_clinician({"id": b})
        self.assertFalse(self.as_(b).get("/v1/me").json()["demo"]["ended"])

        # A week later the demo content goes; the account never does.
        _sql("update demo_redemptions set ends_at = now() - interval '8 days' where clinician_id=%s", a)
        self.as_(self.admin_id).get("/v1/admin/demos")
        self.assertIsNotNone(self.demo_row(a)["cleaned_at"])
        self.assertEqual(_sql("select count(*) n from appointments where clinician_id=%s", a)[0]["n"], 0)
        self.assertEqual(_sql("select count(*) n from booking_settings where clinician_id=%s", a)[0]["n"], 0)
        self.assertIsNotNone(db.get_clinician(a), "the account is kept for follow-up")

    def test_the_admins_switch_window_and_total_limit(self):
        made = self.make_code(max_signups=1, daily_limit=None)
        first, second = self.person(), self.person()
        off = self.as_(self.admin_id).put(f"/v1/admin/demos/{made['id']}", json={**made, "enabled": False})
        self.assertEqual(off.status_code, 200, off.text)
        self.assertEqual(self.redeem(first).status_code, 410, "switched off")
        self.as_(self.admin_id).put(f"/v1/admin/demos/{made['id']}", json={**made, "enabled": True})
        self.assertEqual(self.redeem(first).status_code, 200)
        self.assertEqual(self.redeem(second).status_code, 410, "one sign-up in all")
        later = self.make_code(code=self.code + "B",
                               starts_at=(datetime.now(UTC) + timedelta(hours=2)).isoformat())
        self.assertEqual(self.redeem(second, later["code"]).status_code, 410, "not started yet")
        self.assertEqual(self.as_(self.admin_id).post("/v1/admin/demos", json={
            **{k: later[k] for k in ("code", "max_signups", "starts_at", "ends_at")}}).status_code, 409,
            "a code is used once")
        bad = self.as_(self.admin_id).post("/v1/admin/demos", json={**later, "code": "OK-CODE", "hours": 0})
        self.assertEqual(bad.status_code, 422)

    def test_someone_without_a_mobile_number_or_consent_gets_no_demo(self):
        self.make_code()
        no_mobile = self.person()
        _sql("update clinicians set mobile=null where id=%s", no_mobile)
        self.assertEqual(self.redeem(no_mobile).json()["detail"]["error"], "mobile_needed")
        no_consent = self.person()
        _sql("update clinicians set consent_version=null where id=%s", no_consent)
        self.assertEqual(self.redeem(no_consent).json()["detail"]["error"], "profile_needed")


if __name__ == "__main__":
    unittest.main()
