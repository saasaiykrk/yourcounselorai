"""Growth Studio step 6, free guides (app/growth/handouts.py, handout_pdf.py, handouts_api.py): the renderer makes the
3-page Mind Manual fast, in YourCounselor colours, with the right QR links, the disclaimer and crisis line from the register (never typed), Hindi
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
EXAMPLE = json.loads((ROOT / "app/growth/rules/examples/handout-SPOT.json").read_text())
SCHEMA = json.loads((ROOT / "app/growth/rules/schemas/handout.schema.json").read_text())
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
        no_stops = {**s, "points": [{"title": p["title"].rstrip(".")} for p in s["points"]]}
        self.assertEqual(handouts.extra_problems(EXAMPLE, no_stops), [], "a closing full stop is not a change")
        short_row = {**EXAMPLE, "tool": {**EXAMPLE["tool"], "example": EXAMPLE["tool"]["example"][:2]}}
        self.assertIn("tool.example must have one cell", handouts.extra_problems(short_row, s)[0])

    def test_the_example_matches_the_schema(self):
        from app.growth import core
        self.assertEqual(core.validate(EXAMPLE, SCHEMA), [])
        self.assertNotIn("plan7", SCHEMA["properties"], "owner: no 7-day plan; section 06 is Keep it handy")
        self.assertTrue({"pocket_card", "get_help", "science"} <= set(SCHEMA["required"]))
        strict = core.api_schema(SCHEMA)
        self.assertFalse(strict["properties"]["why_now"]["additionalProperties"], "every object closed for the API")

    def test_guard_fields_carry_the_exact_disclaimer_and_panel(self):
        f = handouts.guard_fields(EXAMPLE, brand=BRAND, sensitive=True, language="en")
        self.assertEqual(f["disclaimer"], crisis.disclaimer("Meera Shah", "en"))
        self.assertIn(crisis.numbers()["telemanas"][0], f["next_step_panel"])
        r = guard.check("handout", f, sensitive=True, brand=BRAND)
        self.assertNotIn("6.disclaimer", {b.rule for b in r.blocks})
        self.assertNotIn("4.crisis_line", {b.rule for b in r.blocks})

    def test_page_fix(self):
        self.assertIsNone(handouts.page_fix(3))
        self.assertIn("Shorten", handouts.page_fix(4))


@unittest.skipUnless(HAVE_PDF, "reportlab/pillow not installed")
class RendererTests(unittest.TestCase):
    def render(self, **kw):
        from app.growth import handout_pdf
        return handout_pdf.render(EXAMPLE, BRAND, **kw)

    def test_three_pages_fast(self):
        started = time.monotonic()
        pdf, pages = self.render(number=4, others=[{"number": 1, "title": "Zeigarnik effect", "promise": "Why."}])
        self.assertLess(time.monotonic() - started, 5)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(pages, 3)

    def test_optional_parts_and_every_icon(self):
        from app.growth import handout_pdf
        icons = SCHEMA["properties"]["shows_up"]["items"]["properties"]["icon"]["enum"]
        for i in range(0, len(icons), 4):
            h = copy.deepcopy(EXAMPLE)
            for j, s in enumerate(h["shows_up"]):
                s["icon"] = icons[(i + j) % len(icons)]
            h["why_now"] = {"stat": "", "text": ""}
            h["concept"]["simple_bhasha"] = ""
            h["science"][0]["reference"] = ""
            self.assertEqual(handout_pdf.render(h, BRAND)[1], 3)

    def test_too_much_text_flows_onto_a_fourth_page(self):
        from app.growth import handout_pdf
        h = copy.deepcopy(EXAMPLE)
        for s in h["science"]:
            s["evidence"] = s["evidence"] * 3
        self.assertGreater(handout_pdf.render(h, BRAND)[1], 3)

    def test_yourcounselor_colours_only(self):
        from app.growth import handout_pdf
        dart = (ROOT / "mobile/lib/core/theme/app_colors.dart").read_text()
        for key, name in (("deep_purple", "deepPurple"), ("royal_purple", "royalPurple"), ("brand_pink", "brandPink"),
                          ("berry", "berry"), ("ink", "ink"), ("muted", "muted"), ("line", "line"),
                          ("pink_tint", "pinkTint")):
            self.assertIn(f"{name} = Color(0xFF{handout_pdf.YC[key][1:]})", dart, key)
        a = handout_pdf.render(EXAMPLE, BRAND)[0]
        b = handout_pdf.render(EXAMPLE, {**BRAND, "colour_primary": "#000000", "colour_accent": "#00FF00"})[0]
        self.assertEqual(len(a), len(b), "the counsellor's own colours are not used")

    def test_qr_links_and_their_targets(self):
        from app.growth import handout_pdf
        links = handout_pdf.links(EXAMPLE, BRAND)
        self.assertEqual([label for label, _ in links], ["WhatsApp", "Book a session", "More free guides"])
        self.assertTrue(links[0][1].startswith("https://wa.me/919800000000?text=Hi%2C%20I%20got%20the%20SPOT%20guide"))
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
    """The example in the model's strict form (the example already has every key)."""
    return copy.deepcopy(h)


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
        self.handout = {**EXAMPLE, "keyword": "PAUSE",
                        "points": [{**p, "title": t} for p, t in zip(EXAMPLE["points"], topic.points)]}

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
        self.assertEqual(body["pages"], 3)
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

    def test_issue_numbers_and_collect_next(self):
        from unittest import mock

        from app.growth import handout_pdf
        seen = []
        real = handout_pdf.render

        def spy(h, brand, **kw):
            seen.append((kw["number"], [o["title"] for o in kw["others"]]))
            return real(h, brand, **kw)
        first, second = self.add_script(), self.add_script()
        with mock.patch.object(handout_pdf, "render", spy):
            self.model.answers = [api_handout({**self.handout, "title": "Guide one"}), api_score(9)]
            g1 = self.client.post("/v1/growth/handouts", json={"script_id": first}).json()
            self.model.answers = [api_handout({**self.handout, "title": "Guide two"}), api_score(9)]
            g2 = self.client.post("/v1/growth/handouts", json={"script_id": second}).json()
            seen.clear()
            self.client.get(f"/v1/growth/handouts/{g1['id']}/pdf")
            self.client.get(f"/v1/growth/handouts/{g2['id']}/pdf")
        self.assertEqual(seen, [(1, ["Guide two"]), (2, ["Guide one"])])

    def test_the_message_can_be_set_changed_and_reset(self):
        from app.growth import handout_pdf
        sid = self.add_script()
        self.model.answers = [api_handout(self.handout), api_score(9)]
        g = self.client.post("/v1/growth/handouts", json={"script_id": sid}).json()
        ai_draft = self.handout["cta_body"]
        self.assertEqual((g["message"], g["message_edited"]), (ai_draft, False))
        # the Brand Kit default is used on every guide
        kit = self.client.put("/v1/growth/brand-kit", json={"guide_message": "Thank you for reading. Say hi on WhatsApp."})
        self.assertEqual(kit.status_code, 200, kit.text)
        self.assertEqual(self.client.get(f"/v1/growth/handouts/{g['id']}").json()["message"],
                         "Thank you for reading. Say hi on WhatsApp.")
        # this guide's own message wins, and survives "make again"
        url = f"/v1/growth/handouts/{g['id']}/message"
        own = self.client.put(url, json={"message": "Comment SPOT again for my next guide."}).json()
        self.assertEqual((own["message"], own["message_edited"]), ("Comment SPOT again for my next guide.", True))
        self.model.answers = [api_handout(self.handout), api_score(9)]
        again = self.client.post("/v1/growth/handouts", json={"script_id": sid, "remake": True}).json()
        self.assertEqual(again["message"], "Comment SPOT again for my next guide.")
        row = self.store.get_handout("c1", hid=g["id"])
        self.assertIn("Comment SPOT again", handout_pdf.panel_body(row["handout"], False, "en", {"guide_message": "x"}))
        # empty = back to the default
        back = self.client.put(url, json={"message": ""}).json()
        self.assertEqual((back["message"], back["message_edited"]), ("Thank you for reading. Say hi on WhatsApp.", False))
        self.assertEqual(self.store.get_handout("c1", hid=g["id"])["handout"]["cta_body"], ai_draft)

    def test_messages_are_checked_like_all_content(self):
        sid = self.add_script()
        self.model.answers = [api_handout(self.handout), api_score(9)]
        g = self.client.post("/v1/growth/handouts", json={"script_id": sid}).json()
        url = f"/v1/growth/handouts/{g['id']}/message"
        r = self.client.put(url, json={"message": "My client Ravi Kumar, 9876543210, got better in 3 sessions."})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        r = self.client.put(url, json={"message": "My therapy is guaranteed to cure your anxiety."})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "guard_blocked"))
        self.assertEqual(self.client.put(url, json={"message": "x" * 221}).status_code, 422)
        kit = self.client.put("/v1/growth/brand-kit", json={"guide_message": "Guaranteed cure in 3 sessions."})
        self.assertEqual(kit.status_code, 422)
        self.assertEqual(self.client.get(f"/v1/growth/handouts/{g['id']}").json()["message"], self.handout["cta_body"])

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
