"""Growth Studio step 6, free guides (app/growth/handouts.py, handout_pdf.py, handouts_api.py): the renderer makes a
2-3 page PDF fast, with the right QR links, the disclaimer and crisis line from the register (never typed), Hindi
refused for now; the guide continues the approved script (same keyword and points); the endpoints with a fake model;
and the Postgres store (TEST_DATABASE_URL). growth-studio-kit/phase-1/P1-06 acceptance checks."""
import base64
import copy
import importlib.util
import json
import os
import pathlib
import time
import unittest
import uuid

from app.growth import crisis, guard, handouts
from app.growth.store import MemoryStore

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLE = json.loads((ROOT / "growth-studio-kit/reference/handout-renderer/examples/handout-REL-PAUSE.json").read_text())
BRAND = {"display_name": "Meera Shah", "qualification": "M.A. Counselling Psychology", "city": "Pune",
         "colour_primary": "#2F5D62", "colour_accent": "#E07A5F", "whatsapp": "+919800000000",
         "booking_url": "https://app.yourcounselor.in/meera-shah", "instagram_handle": "meera.example",
         "offer": "Book a free 15-minute discovery call"}
HAVE_PDF = all(importlib.util.find_spec(m) for m in ("reportlab", "PIL"))
HAVE_PYPDF = importlib.util.find_spec("pypdf") is not None


def script_like(h):
    return {"keyword": h["keyword"], "points": [{"title": p["title"]} for p in h["points"]]}


class HelperTests(unittest.TestCase):
    def test_the_guide_continues_the_script(self):
        s = script_like(EXAMPLE)
        self.assertEqual(handouts.extra_problems(EXAMPLE, s), [])
        other = {**s, "keyword": "CALM", "points": list(reversed(s["points"]))}
        problems = handouts.extra_problems(EXAMPLE, other)
        self.assertEqual(len(problems), 2)

    def test_guard_fields_carry_the_exact_disclaimer_and_panel(self):
        f = handouts.guard_fields(EXAMPLE, brand=BRAND, sensitive=True, language="en")
        self.assertEqual(f["disclaimer"], crisis.disclaimer("Meera Shah", "en"))
        self.assertIn(crisis.numbers()["telemanas"][0], f["next_step_panel"])
        r = guard.check("handout", f, sensitive=True, brand=BRAND)
        self.assertNotIn("6.disclaimer", {b.rule for b in r.blocks})
        self.assertNotIn("4.crisis_line", {b.rule for b in r.blocks})

    def test_page_fix(self):
        self.assertIsNone(handouts.page_fix(2))
        self.assertIsNone(handouts.page_fix(3))
        self.assertIn("Shorten", handouts.page_fix(4))
        self.assertIn("fuller", handouts.page_fix(1))


@unittest.skipUnless(HAVE_PDF, "reportlab/pillow not installed")
class RendererTests(unittest.TestCase):
    def render(self, **kw):
        from app.growth import handout_pdf
        return handout_pdf.render(EXAMPLE, BRAND, **kw)

    def test_two_to_three_pages_fast(self):
        started = time.monotonic()
        pdf, pages = self.render()
        self.assertLess(time.monotonic() - started, 5)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn(pages, (2, 3))

    def test_qr_links_and_their_targets(self):
        from app.growth import handout_pdf
        links = handout_pdf.links(EXAMPLE, BRAND)
        self.assertEqual([label for label, _ in links], ["WhatsApp", "Book a session", "More free guides"])
        self.assertTrue(links[0][1].startswith("https://wa.me/919800000000?text=Hi%2C%20I%20got%20the%20PAUSE%20guide"))
        self.assertEqual(links[1][1], BRAND["booking_url"])
        self.assertEqual(links[2][1], "https://instagram.com/meera.example")
        pdf, _ = self.render()
        self.assertIn(b"wa.me/919800000000", pdf, "clickable link under the QR codes")
        no_extras = handout_pdf.links(EXAMPLE, {k: v for k, v in BRAND.items()
                                                if k not in ("booking_url", "instagram_handle")})
        self.assertEqual(len(no_extras), 1)

    @unittest.skipUnless(HAVE_PYPDF, "pypdf not installed")
    def test_disclaimer_and_crisis_line_from_the_register_on_the_last_page(self):
        import io

        from pypdf import PdfReader
        pdf, _ = self.render(sensitive=True)
        reader = PdfReader(io.BytesIO(pdf))
        last = " ".join(reader.pages[-1].extract_text().split())
        self.assertIn("Prepared with AI assistance and reviewed by Meera Shah", last)
        self.assertIn("Tele-MANAS 14416", last)
        text = " ".join(" ".join(p.extract_text().split()) for p in reader.pages)
        for i, p in enumerate(EXAMPLE["points"], 1):
            self.assertIn(" ".join(p["title"].split()), text, f"point {i}")

    def test_sensitive_panel_gets_the_line_once(self):
        from app.growth import handout_pdf
        line = crisis.short_line("en")
        self.assertTrue(handout_pdf.panel_body(EXAMPLE, True, "en").endswith(line))
        with_line = {**EXAMPLE, "cta_body": "Book a call. " + line}
        self.assertEqual(handout_pdf.panel_body(with_line, True, "en").count("14416"), 1)
        self.assertNotIn("14416", handout_pdf.panel_body(EXAMPLE, False, "en"))

    def test_hindi_waits_for_the_html_renderer(self):
        from app.growth import handout_pdf
        with self.assertRaises(handout_pdf.HindiNotSupported):
            handout_pdf.render(EXAMPLE, BRAND, language="hi")
        self.assertEqual(self.render(language="hinglish")[0][:4], b"%PDF")


FULL = {"display_name": "Meera Shah", "qualification": "M.A. Counselling Psychology", "specialties": ["relationship"],
        "languages": ["en", "hi"], "city": "Pune", "colour_primary": "#2F5D62", "colour_accent": "#E07A5F",
        "whatsapp": "+919800000000", "offer": "Book a free 15-minute discovery call", "tone": "warm"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class FakeModel:
    model = "fake-model"

    def __init__(self):
        self.answers, self.calls = [], []

    def run_structured(self, system, user, schema, max_tokens=2000):
        self.calls.append(json.loads(user))
        return self.answers.pop(0), {"input_tokens": 1, "output_tokens": 1}


def api_score(n=9):
    return {"scores": [{"key": k, "value": n} for k in ("usefulness", "clarity", "accuracy_safety", "design_fit")],
            "average": float(n), "pass": True, "weakest": [], "ethics_issues": [], "fix_instructions": []}


def api_handout(h):
    """The example in the model's strict form (why_now stays an object; all keys present)."""
    out = copy.deepcopy(h)
    ct = out["core_tool"]
    for k, v in (("intro", ""), ("columns", []), ("rows", []), ("widths", []), ("row_space", 8), ("groups", []),
                 ("items", []), ("text", "")):
        ct.setdefault(k, v)
    out.setdefault("why_now", None)
    return out


@unittest.skipUnless(HAVE_PDF and all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")), "app deps missing")
class HandoutApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import api, core, handouts_api, topics as topic_bank
        self.store = MemoryStore()
        self.store.set_enabled(True, "a")
        self.model = FakeModel()
        app = FastAPI()
        required = api.install(app, self.store, lambda: {"id": "c1"}, lambda: {"id": "admin"}, lambda s: s)
        handouts_api.install(app, self.store, core.GrowthAI(self.model), required)
        self.client = TestClient(app)
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})
        topic = topic_bank.bank()["REL-002"]
        self.script = {"keyword": "PAUSE", "points": [{"title": p, "spoken": p} for p in topic.points],
                       "title": topic.title}
        self.handout = {**EXAMPLE, "points": [{**p, "title": t} for p, t in zip(EXAMPLE["points"], topic.points)]}

    def add_script(self, status="approved", language="en"):
        row = self.store.create_script("c1", {"topic_id": "REL-002", "topic_version": 1, "hook_family": "retention",
                                              "language": language, "keyword": "PAUSE", "script": self.script,
                                              "score": None, "guard": None, "skill_version": "1",
                                              "rules_version": "1"})
        if status == "approved":
            self.store.update_script("c1", row["id"], {"status": "approved"})
        return row["id"]

    def test_needs_an_approved_script(self):
        sid = self.add_script(status="draft")
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "script_not_approved"))
        self.assertEqual(self.client.post("/v1/growth/handouts", json={"script_id": "nope"}).status_code, 404)

    def test_make_view_pdf_and_no_second_charge(self):
        sid = self.add_script()
        wrong = api_handout({**self.handout, "keyword": "CALM"})
        self.model.answers = [wrong, api_handout(self.handout), api_score(9)]
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["keyword"], body["score"]["pass"]), ("PAUSE", True))
        self.assertIn(body["pages"], (2, 3))
        self.assertIn("keyword must be PAUSE", self.model.calls[1]["fix_instructions"][0])
        calls = len(self.model.calls)
        again = self.client.post("/v1/growth/handouts", json={"script_id": sid}).json()
        self.assertEqual((again["id"], len(self.model.calls)), (body["id"], calls), "the existing guide, no model call")
        pdf = self.client.get(f"/v1/growth/handouts/{body['id']}/pdf")
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertIn("PAUSE-free-guide.pdf", pdf.headers["content-disposition"])
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(len(self.client.get("/v1/growth/handouts").json()["handouts"]), 1)

    def test_remake_replaces_the_guide(self):
        sid = self.add_script()
        self.model.answers = [api_handout(self.handout), api_score(9)]
        first = self.client.post("/v1/growth/handouts", json={"script_id": sid}).json()
        new = {**self.handout, "title": "The Pause Plan, version two"}
        self.model.answers = [api_handout(new), api_score(9)]
        second = self.client.post("/v1/growth/handouts", json={"script_id": sid, "remake": True}).json()
        self.assertEqual(second["id"], first["id"])
        self.assertEqual(second["title"], "The Pause Plan, version two")

    def test_hindi_script_gets_a_clear_message(self):
        sid = self.add_script(language="hi")
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "language_not_supported"))
        self.assertEqual(self.model.calls, [])


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class HandoutDbTests(unittest.TestCase):
    def test_store_upsert_and_account_deletion(self):
        import psycopg
        from psycopg.rows import dict_row

        from app import db
        from app.growth.store import DbStore
        db._DSN = URL
        store, cid = DbStore(db._conn), str(uuid.uuid4())

        def q(sql, *a):
            with psycopg.connect(URL, autocommit=True, row_factory=dict_row) as c:
                cur = c.execute(sql, a)
                return cur.fetchall() if cur.description else None
        q("insert into auth.users (id, email) values (%s,%s)", cid, f"gh-{cid[:8]}@clinic.test")
        q("""insert into clinicians (id, role, registration_body, registration_number, full_name, level,
               verification_status, consent_version, consent_at) values (%s,'psychologist','RCI','A1','Dr X','L2',
               'verified','v5',now())""", cid)
        script = store.create_script(cid, {"topic_id": "REL-002", "topic_version": 1, "hook_family": "retention",
                                           "language": "en", "keyword": "PAUSE", "script": {"keyword": "PAUSE"},
                                           "score": None, "guard": None, "skill_version": "1", "rules_version": "1"})
        row = {"script_id": script["id"], "keyword": "PAUSE", "language": "en", "handout": EXAMPLE,
               "score": {"scores": {"clarity": 9}}, "guard": {"block": False}, "pages": 3, "skill_version": "1.0",
               "rules_version": "0.1.0"}
        first = store.save_handout(cid, row)
        second = store.save_handout(cid, {**row, "pages": 2})
        self.assertEqual((second["id"], second["pages"]), (first["id"], 2), "one guide per script")
        self.assertEqual(store.get_handout(cid, script_id=script["id"])["keyword"], "PAUSE")
        self.assertIsNone(store.get_handout(str(uuid.uuid4()), hid=first["id"]), "only the owner")
        self.assertEqual(len(store.list_handouts(cid)), 1)
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_handouts where clinician_id=%s", cid), [])


if __name__ == "__main__":
    unittest.main()
