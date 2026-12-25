"""Growth Studio step P1-01, the Brand Kit (app/growth/): field checks (standard library), the endpoints and the
admin switch (FastAPI, memory store), and the Postgres store with account deletion (TEST_DATABASE_URL)."""
import base64
import importlib.util
import os
import unittest
import uuid

from app.growth import brand
from app.growth.store import MemoryStore


def phone(raw):
    digits = "".join(ch for ch in raw if ch.isdigit())
    return "+91" + digits[-10:] if len(digits) >= 10 else None


FULL = {"display_name": "Meera Shah, Counselling Psychologist", "qualification": "M.A. Clinical Psychology",
        "specialties": ["relationship", "counselling"], "languages": ["hinglish", "en"], "city": "Pune",
        "colour_primary": "#6a11ba", "colour_accent": "#E83C7D", "whatsapp": "98765 43210",
        "offer": "Free 15-minute discovery call", "tone": "warm"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


class FieldTests(unittest.TestCase):
    def test_a_full_kit_is_cleaned_and_complete_once_there_is_a_photo(self):
        kit = brand.clean(FULL, phone)
        self.assertEqual(kit["colour_primary"], "#6A11BA")
        self.assertEqual(kit["languages"], ["en", "hinglish"], "kept in a fixed order")
        self.assertEqual(kit["whatsapp"], "+919876543210")
        self.assertEqual(brand.missing(kit, has_photo=False), ["photo"])
        self.assertEqual(brand.missing(kit, has_photo=True), [])

    def test_missing_lists_required_fields_in_wizard_order(self):
        self.assertEqual(brand.missing({}, False), [*brand.REQUIRED, "photo"])

    def test_problems_are_all_reported(self):
        with self.assertRaises(brand.BrandKitError) as e:
            brand.clean({"specialties": ["astrology"], "languages": ["klingon"], "colour_primary": "purple",
                         "whatsapp": "123", "tone": "angry", "website_url": "http://x.in", "nickname": "M"}, phone)
        self.assertEqual(len(e.exception.problems), 7)

    def test_offers_never_promise_results(self):
        for bad in ("Guaranteed results in 4 sessions", "Cure your anxiety", "100% confidential healing",
                    "Best psychologist in Pune", "Permanently fix your marriage"):
            with self.assertRaises(brand.BrandKitError, msg=bad):
                brand.clean({"offer": bad}, phone)
        for ok in ("Free 15-minute discovery call", "First session at a reduced fee for students"):
            self.assertEqual(brand.clean({"offer": ok}, phone)["offer"], ok)

    def test_instagram_handle_from_a_link_or_at_sign(self):
        for raw in ("@meera.shah", "instagram.com/meera.shah/", "https://www.instagram.com/meera.shah?igsh=1"):
            self.assertEqual(brand.clean({"instagram_handle": raw}, phone)["instagram_handle"], "meera.shah")

    def test_specialties_one_to_three(self):
        with self.assertRaises(brand.BrandKitError):
            brand.clean({"specialties": ["clinical", "career", "school", "workplace"]}, phone)
        self.assertEqual(brand.clean({"specialties": ["career", "career"]}, phone)["specialties"], ["career"])

    def test_empty_values_clear_a_field(self):
        kit = brand.merge(brand.clean(FULL, phone), brand.clean({"city": "", "never_say": []}, phone))
        self.assertNotIn("city", kit)
        self.assertIn("city", brand.missing(kit, True))

    def test_light_brand_colour_gets_a_contrast_warning(self):
        self.assertEqual(brand.warnings({"colour_primary": "#6A11BA"}), [])
        self.assertEqual(len(brand.warnings({"colour_primary": "#F5E663"})), 1)
        for p in brand.COLOUR_PRESETS:
            self.assertGreaterEqual(brand.contrast_ratio(p["primary"], "#FFFFFF"), 4.5, p["name"])

    def test_nothing_in_the_kit_is_generated(self):
        # The server only stores what the counsellor sent: no field is filled in for them.
        self.assertEqual(brand.clean({"qualification": "  M.Phil  Clinical\nPsychology "}, phone),
                         {"qualification": "M.Phil Clinical Psychology"})
        self.assertEqual(brand.merge({}, brand.clean({"city": "Pune"}, phone)), {"city": "Pune"})


@unittest.skipUnless(all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class ApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import Depends, FastAPI, HTTPException
        from fastapi.testclient import TestClient

        from app.growth import api

        self.store = MemoryStore()
        app = FastAPI()

        def verified(x_who: str = "c1"):
            if x_who == "pending":
                raise HTTPException(403, "registration not yet verified")
            return {"id": x_who}

        def admin(x_who: str = "c1"):
            if x_who != "admin":
                raise HTTPException(403, "admin only")
            return {"id": "admin"}

        required = api.install(app, self.store, verified, admin, phone)

        @app.get("/v1/growth/needs-kit")
        def needs_kit(c: dict = Depends(required)):
            return {"ok": True, "city": c["brand_kit"]["city"]}

        self.client = TestClient(app)

    def on(self):
        self.store.set_enabled(True, "admin")

    def test_hidden_until_the_admin_switches_it_on(self):
        self.assertEqual(self.client.get("/v1/growth/brand-kit").status_code, 404)
        self.assertEqual(self.client.put("/v1/admin/growth-settings", params={"x_who": "c1"},
                                         json={"enabled": True}).status_code, 403, "admins only")
        r = self.client.put("/v1/admin/growth-settings", params={"x_who": "admin"}, json={"enabled": True})
        self.assertEqual(r.json(), {"enabled": True})
        self.assertEqual(self.client.get("/v1/growth/brand-kit").status_code, 200)

    def test_only_verified_clinicians(self):
        self.on()
        self.assertEqual(self.client.get("/v1/growth/brand-kit", params={"x_who": "pending"}).status_code, 403)

    def test_wizard_saves_page_by_page_and_the_gate_opens_when_complete(self):
        self.on()
        first = self.client.get("/v1/growth/brand-kit").json()
        self.assertFalse(first["complete"])
        self.assertEqual(len(first["options"]["colour_presets"]), 6)
        r = self.client.get("/v1/growth/needs-kit")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"]["error"], "BRAND_KIT_INCOMPLETE")

        page1 = {k: FULL[k] for k in ("display_name", "qualification", "specialties", "languages", "city")}
        self.assertEqual(self.client.put("/v1/growth/brand-kit", json=page1).json()["missing"],
                         ["colour_primary", "colour_accent", "whatsapp", "offer", "tone", "photo"])
        rest = {k: v for k, v in FULL.items() if k not in page1}
        self.assertEqual(self.client.put("/v1/growth/brand-kit", json=rest).json()["missing"], ["photo"])
        self.assertEqual(self.client.get("/v1/growth/needs-kit").status_code, 409, "a photo is required")

        self.assertEqual(self.client.put("/v1/growth/brand-kit/photo",
                                         json={"image": base64.b64encode(PNG).decode()}).json(), {"photo_version": 1})
        view = self.client.get("/v1/growth/brand-kit").json()
        self.assertTrue(view["complete"])
        self.assertEqual(view["kit"]["whatsapp"], "+919876543210")
        self.assertEqual(self.client.get("/v1/growth/needs-kit").json(), {"ok": True, "city": "Pune"})
        photo = self.client.get("/v1/growth/brand-kit/photo")
        self.assertEqual((photo.status_code, photo.headers["content-type"]), (200, "image/png"))

    def test_bad_fields_and_images_are_refused(self):
        self.on()
        r = self.client.put("/v1/growth/brand-kit", json={"offer": "Guaranteed cure", "tone": "loud"})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(len(r.json()["detail"]["problems"]), 2)
        self.assertEqual(self.client.get("/v1/growth/brand-kit").json()["kit"], {}, "nothing saved")
        for image in ("not base64!", base64.b64encode(b"GIF89a....").decode(),
                      base64.b64encode(b"\xff\xd8\xff" + b"0" * (400 * 1024)).decode()):
            self.assertEqual(self.client.put("/v1/growth/brand-kit/logo", json={"image": image}).status_code, 422)

    def test_logo_is_optional_and_removable(self):
        self.on()
        self.client.put("/v1/growth/brand-kit/logo", json={"image": base64.b64encode(PNG).decode()})
        self.assertTrue(self.client.get("/v1/growth/brand-kit").json()["has_logo"])
        self.client.delete("/v1/growth/brand-kit/logo")
        self.assertEqual(self.client.get("/v1/growth/brand-kit/logo").status_code, 404)
        self.assertNotIn("logo", brand.missing({}, False))


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class DbStoreTests(unittest.TestCase):
    def setUp(self):
        import psycopg
        from psycopg.rows import dict_row

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        self.db, self.store = db, DbStore(db._conn)
        self.cid = str(uuid.uuid4())
        with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
            c.execute("insert into auth.users (id, email) values (%s,%s)", (self.cid, f"g-{self.cid[:8]}@clinic.test"))
            c.execute("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
                           verification_status, consent_version, consent_at, is_admin)
                         values (%s,'psychologist','RCI','A1','Dr Meera Shah','L2','verified','v5',now(), true)""",
                      (self.cid,))
        def q(sql, *a):
            with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
                cur = c.execute(sql, a)
                return cur.fetchall() if cur.description else None
        self.q = q

    def test_kit_images_switch_and_deletion(self):
        self.assertEqual(self.store.get_kit(self.cid)["kit"], {})
        self.store.save_kit(self.cid, {"city": "Pune"})
        self.assertEqual(self.store.set_image(self.cid, "photo", PNG, "image/png"), 1)
        self.assertEqual(self.store.set_image(self.cid, "photo", PNG, "image/png"), 2)
        self.store.save_kit(self.cid, {"city": "Mumbai"})
        row = self.store.get_kit(self.cid)
        self.assertEqual((row["kit"], row["has_photo"], row["photo_version"]), ({"city": "Mumbai"}, True, 2))
        self.assertEqual(self.store.image(self.cid, "photo"), (PNG, "image/png"))
        self.assertIsNone(self.store.image(self.cid, "logo"))

        self.store.set_enabled(True, self.cid)
        self.assertTrue(self.store.enabled())
        self.assertEqual(self.q("select count(*) n from admin_audit where action='growth_switch' and actor_id=%s",
                                self.cid)[0]["n"], 1)
        self.store.set_enabled(False, self.cid)
        self.assertFalse(self.store.enabled())

        self.q("update clinicians set is_admin=false where id=%s", self.cid)
        self.assertEqual(self.db.delete_account(self.cid), "deleted")
        self.assertEqual(self.q("select 1 from growth_brand_kits where clinician_id=%s", self.cid), [])


if __name__ == "__main__":
    unittest.main()
