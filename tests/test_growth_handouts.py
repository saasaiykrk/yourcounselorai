"""Growth Studio step 6, free guides version 2 (app/growth/handouts.py, guide_render.py, handouts_api.py): 2-page
guides in 5 types x 4 looks, the counsellor's own branding or the YourCounselor series, a booking box they set up
(free or paid, their YourCounselor booking page as link and QR), their own confirmed "My take", English, Hinglish
and Hindi (regional languages listed, switched off until reviewed); the crisis line and disclaimer from the register
on every guide; the endpoints with a fake model; the Postgres store (TEST_DATABASE_URL)."""
import base64
import copy
import importlib.util
import json
import os
import pathlib
import re
import time
import unittest
import uuid

from app.growth import crisis, guard, guide_render, handouts
from app.growth.store import MemoryStore

ROOT = pathlib.Path(__file__).resolve().parents[1]
EX = ROOT / "app/growth/rules/examples"
TYPES = guide_render.TYPES
EXAMPLES = {t: json.loads((EX / f"guide-{t}.json").read_text()) for t in TYPES}
HINDI = json.loads((EX / "guide-cheat_sheet.hi.json").read_text())
BRAND = {"display_name": "Meera Shah", "qualification": "M.A. Counselling Psychology", "city": "Pune",
         "colour_primary": "#0F5F63", "colour_accent": "#F2A65A", "whatsapp": "+919800000000",
         "instagram_handle": "meera.example", "offer": "Free 15-minute call", "languages": ["en", "hinglish"],
         "series_name": "Calm Notes by Meera", "guide_message": "Feeling burnt out? Let's talk it through.",
         "session_kind": "free", "session_minutes": 15, "session_mode": "online"}


def have_engine() -> bool:
    try:
        import weasyprint  # noqa: F401 (needs Pango; see the Dockerfile)
        return importlib.util.find_spec("jinja2") is not None and importlib.util.find_spec("segno") is not None
    except Exception:
        return False


HAVE_ENGINE = have_engine()


def script_like(g):
    return {"keyword": g["keyword"], "points": [{"title": p["title"]} for p in g["points"]]}


class HelperTests(unittest.TestCase):
    def test_examples_match_their_schemas_in_the_strict_api_form(self):
        from app.growth import core
        for t in TYPES:
            s = core.schema(f"guide-{t}")
            self.assertEqual(core.validate(EXAMPLES[t], s), [], t)
            self.assertFalse(core.api_schema(s)["additionalProperties"])
            self.assertTrue({"my_take", "after_tool", "get_help", "quick_win", "points"} <= set(s["required"]), t)
        self.assertEqual(core.validate(HINDI, core.schema("guide-cheat_sheet")), [])

    def test_the_guide_continues_the_script(self):
        g = EXAMPLES["cheat_sheet"]
        s = script_like(g)
        self.assertEqual(handouts.extra_problems(g, s), [])
        other = {**s, "keyword": "CALM", "points": list(reversed(s["points"]))}
        self.assertEqual(len(handouts.extra_problems(g, other)), 2)
        stops = {**s, "points": [{"title": p["title"] + "."} for p in s["points"]]}
        self.assertEqual(handouts.extra_problems(g, stops), [], "a closing full stop is not a change")

    def test_a_guide_in_another_language_than_its_script(self):
        # Found by the end-to-end check: a Hindi guide for an English script could never pass, because the 4 point
        # titles had to match the English ones word for word.
        english_script = script_like(EXAMPLES["cheat_sheet"])
        self.assertEqual(handouts.extra_problems(HINDI, english_script, same_language=False), [])
        self.assertTrue(handouts.extra_problems(HINDI, english_script), "same language: titles must match")
        three = {**HINDI, "points": HINDI["points"][:3]}
        self.assertIn("4 points", handouts.extra_problems(three, english_script, same_language=False)[0])
        self.assertIn("keyword", handouts.extra_problems({**HINDI, "keyword": "THAKAN"}, english_script,
                                                        same_language=False)[0])

    def test_guard_fields_carry_the_register_disclaimer_and_crisis_line(self):
        for t in TYPES:
            f = handouts.guard_fields(EXAMPLES[t], brand=BRAND, sensitive=True, language="en")
            self.assertEqual(f["disclaimer"], crisis.disclaimer("Meera Shah", "en"))
            self.assertIn(crisis.numbers()["telemanas"][0], f["next_step_panel"])
            self.assertIn("Feeling burnt out?", f["next_step_panel"])
            r = guard.check("handout", f, sensitive=True, brand=BRAND)
            self.assertEqual([b.rule for b in r.blocks], [], t)
        own = handouts.guard_fields(EXAMPLES["say_cards"], brand=BRAND, sensitive=False, language="en",
                                    message="Comment again for more.")
        self.assertTrue(own["next_step_panel"].startswith("Comment again for more."))

    def test_page_fix_and_choices(self):
        self.assertIsNone(handouts.page_fix(2))
        self.assertIn("exactly 2", handouts.page_fix(3))
        o = handouts.options()
        self.assertEqual([x["id"] for x in o["types"]], list(TYPES))
        self.assertEqual([x["id"] for x in o["looks"]], ["clean", "notebook", "calm", "bold"])
        langs = {x["id"]: x["available"] for x in o["languages"]}
        from app.growth import languages
        self.assertEqual(set(langs), set(languages.ALL), "every script language has guides (owner, 27 Dec 2026)")
        self.assertTrue(all(langs.values()))

        class T:
            tool_type = "script"
        self.assertEqual(handouts.default_type(T()), "say_cards")
        self.assertEqual(handouts.sources(EXAMPLES["myth_fact"]), ["Leiter & Maslach, 2004", "Maslach & Leiter, 2016",
                                                                 "WHO, ICD-11, 2019"])


class PaletteTests(unittest.TestCase):
    def test_yourcounselor_colours_match_the_app(self):
        dart = (ROOT / "mobile/lib/core/theme/app_colors.dart").read_text()
        for key, name in (("deep_purple", "deepPurple"), ("royal_purple", "royalPurple"), ("brand_pink", "brandPink"),
                          ("berry", "berry"), ("ink", "ink"), ("muted", "muted"), ("line", "line"),
                          ("pink_tint", "pinkTint")):
            self.assertIn(f"{name} = Color(0xFF{guide_render.YC[key][1:]})", dart, key)

    def test_branding_modes_and_safe_text_colours(self):
        yc = guide_render.palette(BRAND, "yc")
        self.assertEqual((yc["p"], yc["a"]), (guide_render.YC["deep_purple"], guide_render.YC["brand_pink"]))
        own = guide_render.palette(BRAND, "own")
        self.assertEqual(own["p"], "#0F5F63")
        self.assertEqual(guide_render.palette(BRAND, "mixed")["p"], own["p"])
        light = guide_render.palette({**BRAND, "colour_primary": "#FFD84D", "colour_accent": "#FFF3B0"}, "own")
        self.assertGreaterEqual(guide_render.contrast(light["p"], "#FFFFFF"), 4.5, "a light colour is darkened")
        self.assertGreaterEqual(guide_render.contrast(light["a_text"], "#FFFFFF"), 4.5)

    def test_booking_box(self):
        g = EXAMPLES["cheat_sheet"]
        b = guide_render.booking(g, BRAND, "https://app.yourcounselor.in/meera-shah", "en")
        self.assertEqual(b["url"], "https://app.yourcounselor.in/meera-shah?src=guide-burnout")
        self.assertEqual((b["offer"], b["mode"]), ("Free 15-minute session", "Online (video)"))
        self.assertEqual(b["line"], "Feeling burnt out? Let's talk it through.")
        paid = guide_render.booking(g, {**BRAND, "session_kind": "paid", "session_price": 1500, "session_minutes": 20,
                                        "session_mode": "both"}, None, "en")
        self.assertEqual(paid["offer"], "Paid 20-minute session · ₹1,500")
        self.assertTrue(paid["url"].startswith("https://wa.me/919800000000?text=Hi%2C%20I%20got%20the%20BURNOUT"),
                        "no booking page: WhatsApp")
        own_link = guide_render.booking(g, {**BRAND, "booking_url": "https://cal.example/meera"}, None, "en")
        self.assertEqual(own_link["url"], "https://cal.example/meera?src=guide-burnout")
        self.assertEqual(guide_render.booking(g, {**BRAND, "guide_message": None}, None, "hi")["line"],
                         guide_render.LABELS["hi"]["default_line"])
        self.assertEqual(guide_render.booking(g, BRAND, None, "en", message="My own line")["line"], "My own line")


@unittest.skipUnless(HAVE_ENGINE, "weasyprint (with Pango), jinja2 or segno not installed")
class RendererTests(unittest.TestCase):
    def render(self, t="cheat_sheet", guide=None, **kw):
        args = dict(guide_type=t, look="clean", branding="own", language="en",
                    booking_url="https://app.yourcounselor.in/meera-shah")
        args.update(kw)
        return guide_render.render(guide or EXAMPLES[t], BRAND, **args)

    def test_every_type_in_every_look_is_two_pages(self):
        started = time.monotonic()
        for t in TYPES:
            for look in guide_render.LOOKS:
                pdf, pages = self.render(t, look=look)
                self.assertTrue(pdf.startswith(b"%PDF"))
                self.assertEqual(pages, 2, f"{t} / {look}")
        self.assertLess((time.monotonic() - started) / 20, 6, "a second or two each")

    def test_every_layout_keeps_room_to_spare(self):
        """Text measures a little differently between machines, and AI text varies: render() redraws a guide more
        compactly when needed. The examples must fit in 2 pages in the designed layout here, and still fit (with the
        compact steps) with 12 mm less room at the bottom of every page."""
        from unittest import mock
        real = guide_render.html
        for t, g in [*((t, EXAMPLES[t]) for t in TYPES), ("cheat_sheet", HINDI)]:
            lang = "hi" if g is HINDI else "en"
            for look in guide_render.LOOKS:
                args = dict(guide_type=t, look=look, branding="own", language=lang,
                            booking_url="https://app.yourcounselor.in/meera-shah")
                self.assertIn("margin: 13mm 14mm 15mm 14mm", real(g, BRAND, **args))

                def squeezed(*a, **kw):
                    page = real(*a, **kw)
                    return re.sub(r"(@page \{\s*size: A4; margin: )(\S+ \S+ )(\d+)mm",
                                  lambda m: f"{m[1]}{m[2]}{int(m[3]) + 12}mm", page, count=1)
                with mock.patch.object(guide_render, "html", squeezed):
                    self.assertEqual(guide_render.render(g, BRAND, **args)[1], 2, f"{t} / {look} / {lang} is too tight")

    def test_compact_steps_are_used_only_when_needed(self):
        seen = []
        real = guide_render.html

        def spy(*a, **kw):
            seen.append(kw["fit"])
            return real(*a, **kw)
        from unittest import mock
        with mock.patch.object(guide_render, "html", spy):
            guide_render.render(EXAMPLES["cheat_sheet"], BRAND, guide_type="cheat_sheet", look="clean", branding="own",
                                language="en")
            self.assertEqual(seen, [0])
            seen.clear()
            g = copy.deepcopy(EXAMPLES["myth_fact"])
            for m in g["myths"]:
                m["fact"] = m["fact"] * 8
            self.assertEqual(guide_render.render(g, BRAND, guide_type="myth_fact", look="clean", branding="own",
                                                 language="en")[1] > 2, True)
            self.assertEqual(seen, [0, 1, 2], "both compact steps tried before giving up")

    def test_branding_modes(self):
        for b in guide_render.BRANDING:
            self.assertEqual(self.render("self_check", branding=b)[1], 2)
        page = guide_render.html(EXAMPLES["self_check"], BRAND, guide_type="self_check", look="notebook",
                                 branding="mixed", language="en")
        self.assertIn("YourCounselor Verified Counsellor", page)
        page = guide_render.html(EXAMPLES["self_check"], BRAND, guide_type="self_check", look="notebook",
                                 branding="yc", language="en")
        self.assertIn("A YourCounselor series", page)
        self.assertIn(guide_render.YC["deep_purple"], page)

    def test_register_text_booking_link_and_take_on_every_guide(self):
        import html as htmllib
        for t in TYPES:
            page = htmllib.unescape(guide_render.html(
                EXAMPLES[t], BRAND, guide_type=t, look="calm", branding="own", language="en",
                booking_url="https://app.yourcounselor.in/meera-shah"))
            self.assertIn(crisis.short_line("en"), page, t)
            self.assertIn("Prepared with AI assistance and reviewed by Meera Shah", page, t)
            self.assertIn("app.yourcounselor.in/meera-shah?src=guide-burnout", page, t)
            self.assertIn(EXAMPLES[t]["my_take"], page, t)
        self.assertIn('href="https://app.yourcounselor.in/meera-shah?src=guide-burnout"', guide_render.html(
            EXAMPLES["say_cards"], BRAND, guide_type="say_cards", look="bold", branding="own", language="en",
            booking_url="https://app.yourcounselor.in/meera-shah"), "a clickable booking link")

    def test_hindi_and_hinglish_render_and_regional_waits(self):
        _, pages = guide_render.render(HINDI, BRAND, guide_type="cheat_sheet", look="bold", branding="own",
                                       language="hi")
        self.assertEqual(pages, 2)
        page = guide_render.html(HINDI, BRAND, guide_type="cheat_sheet", look="clean", branding="own", language="hi")
        self.assertIn(crisis.short_line("hi"), page)
        self.assertIn("मेरी बात", page)
        self.assertEqual(self.render("myth_fact", language="hinglish")[1], 2)
        with self.assertRaises(guide_render.LanguageNotAvailable):
            self.render(language="xx")

    def test_a_guide_in_every_script_language(self):
        """Owner, 27 Dec 2026: a Marathi script's PDF came out in English. Every language a script can be written in
        prints its guide with its own headings and its own font, in 2 pages; Urdu and Arabic right to left. The crisis
        line and disclaimer stay the register's English wording for these languages (rule 8)."""
        from app.growth import guide_labels, languages
        for code in languages.EXTRA:
            with self.subTest(language=code):
                page = guide_render.html(EXAMPLES["cheat_sheet"], BRAND, guide_type="cheat_sheet", look="clean",
                                         branding="own", language=code)
                self.assertIn(guide_labels.EXTRA_LABELS[code]["my_take"], page)
                self.assertIn(crisis.short_line("en"), page)
                html_tag = f'<html lang="{code}"' + (' dir="rtl">' if languages.rtl(code) else ">")
                self.assertIn(html_tag, page)
                self.assertEqual(self.render("cheat_sheet", language=code)[1], 2)
        self.assertEqual(set(guide_labels.EXTRA_LABELS), set(languages.EXTRA))
        for code, labels in guide_labels.EXTRA_LABELS.items():
            self.assertEqual(set(labels), set(guide_render.LABELS["en"]), code)
            self.assertIn("{m}", labels["minute_session"], code)
        page = guide_render.html(EXAMPLES["cheat_sheet"], BRAND, guide_type="cheat_sheet", look="clean",
                                 branding="own", language="ta")
        for font in ("NotoSansTamil-Regular", "NotoSansBengali-Bold", "NotoSansArabic-Regular", "NotoSansGurmukhi"):
            self.assertIn(font, page)
        self.assertIn("'YC Noto Sans Tamil'", page)

    def test_a_guide_in_another_script_language_carries_its_english_meaning(self):
        script = {"keyword": "BURNOUT", "points": [{"title": p["title"]} for p in EXAMPLES["cheat_sheet"]["points"]]}
        g = {**EXAMPLES["cheat_sheet"]}
        self.assertEqual(handouts.extra_problems(g, script, language="en"), [])
        self.assertIn("meaning_en", " ".join(handouts.extra_problems(g, script, language="mr")))
        long_meaning = {**g, "meaning_en": " ".join(["word"] * 400)}
        self.assertEqual(handouts.extra_problems(long_meaning, script, language="mr"), [])
        fields = handouts.guard_fields(long_meaning, brand=BRAND, sensitive=False, language="mr")
        self.assertIn("meaning_en", fields, "the Ethics Guard reads the English meaning too")

    def test_guides_use_only_our_bundled_fonts_never_the_servers(self):
        """26 Dec 2026: the font rules were HTML-escaped (&#39;), so no bundled font loaded and the live server drew
        Hindi as empty boxes with its one basic font. Every guide, in every look and language, embeds only ours."""
        import re
        page = guide_render.html(HINDI, BRAND, guide_type="cheat_sheet", look="clean", branding="own", language="hi")
        self.assertIn("font-family: 'YC Noto Sans Devanagari'", page)
        self.assertNotIn("&#39;YC", page)
        for lang, guide in (("hi", HINDI), ("en", EXAMPLES["cheat_sheet"]), ("hinglish", EXAMPLES["cheat_sheet"])):
            for look in guide_render.LOOKS:
                from weasyprint import HTML
                page = guide_render.html(guide, BRAND, guide_type="cheat_sheet", look=look, branding="own",
                                         language=lang)
                pdf = HTML(string=page, base_url=str(guide_render.TEMPLATES),
                           url_fetcher=guide_render._local_only).write_pdf(uncompressed_pdf=True)
                fonts = set(re.findall(rb"/BaseFont\s*/[A-Z]{6}\+([A-Za-z0-9-]+)", pdf))
                self.assertTrue(fonts, (lang, look))
                self.assertTrue(all(f.startswith(b"YC-") for f in fonts), (lang, look, fonts))
                if lang == "hi":
                    self.assertTrue(any(b"Devanagari" in f for f in fonts), (look, fonts))

    def test_the_engine_reads_only_bundled_fonts_and_embedded_images(self):
        with self.assertRaises(ValueError):
            guide_render._local_only("https://example.com/x.png")
        with self.assertRaises(ValueError):
            guide_render._local_only("file:///etc/passwd")
        self.assertIsNotNone(guide_render._local_only("data:text/plain;base64,aGk="))
        font = (guide_render.FONTS / "Inter-Regular.ttf").as_uri()
        self.assertIsNotNone(guide_render._local_only(font), "bundled fonts load")

    def test_too_much_text_flows_onto_a_third_page(self):
        g = copy.deepcopy(EXAMPLES["myth_fact"])
        for m in g["myths"]:
            m["fact"] = m["fact"] * 8
        self.assertGreater(self.render("myth_fact", guide=g)[1], 2)


FULL = {"display_name": "Meera Shah", "qualification": "M.A. Counselling Psychology", "specialties": ["workplace"],
        "languages": ["en", "hinglish"], "city": "Pune", "colour_primary": "#0F5F63", "colour_accent": "#F2A65A",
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
    return {"scores": [{"key": k, "value": n} for k in ("delight", "continuity", "value_depth", "accuracy_safety")],
            "average": float(n), "pass": True, "weakest": [], "ethics_issues": [], "fix_instructions": []}


class OwnScriptGuideTests(unittest.TestCase):
    def test_the_guide_for_my_own_script_needs_4_short_points_and_my_keyword(self):
        own = {"keyword": "SUNDAY", "points": []}
        ok = {"keyword": "SUNDAY", "points": [{"title": t} for t in ("Notice it", "Name it", "Plan one thing", "Talk")]}
        self.assertEqual(handouts.extra_problems(ok, own), [])
        self.assertTrue(handouts.extra_problems({**ok, "points": ok["points"][:3]}, own))
        self.assertTrue(handouts.extra_problems({**ok, "points": [*ok["points"][:3], {"title": ""}]}, own))
        self.assertTrue(handouts.extra_problems({**ok, "points": [*ok["points"][:3], {"title": "x" * 49}]}, own))
        self.assertTrue(handouts.extra_problems({**ok, "keyword": "OTHER"}, own))
        t = handouts.OwnTopic({"title": "Sunday night dread"})
        self.assertTrue(t.sensitive)
        self.assertEqual((t.view()["own_script"], t.view()["points"]), (True, []))
        self.assertEqual(handouts.default_type(t), "cheat_sheet")


@unittest.skipUnless(HAVE_ENGINE and all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")),
                     "app dependencies missing")
class HandoutApiTests(unittest.TestCase):
    def setUp(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.growth import api, core, handouts_api, topics as topic_bank
        self.store = MemoryStore()
        self.store.set_enabled(True, "a")
        self.model = FakeModel()
        app = FastAPI()
        from tests.test_growth_scripts import FakeCredits
        self.credits = FakeCredits()
        required = api.install(app, self.store, lambda: {"id": "c1"}, lambda: {"id": "admin"}, lambda s: s)
        handouts_api.install(app, self.store, core.GrowthAI(self.model), required, credits=self.credits)
        self.client = TestClient(app)
        self.client.put("/v1/growth/brand-kit", json=FULL)
        self.client.put("/v1/growth/brand-kit/photo", json={"image": base64.b64encode(PNG).decode()})
        topic = topic_bank.bank()["WRK-001"]
        self.assertEqual([p["title"] for p in EXAMPLES["self_check"]["points"]], list(topic.points))
        self.script = {"keyword": "BURNOUT", "points": [{"title": p, "spoken": p} for p in topic.points],
                       "title": topic.title}

    def add_script(self, status="approved", language="en"):
        row = self.store.create_script("c1", {"topic_id": "WRK-001", "topic_version": 1, "hook_family": "retention",
                                              "language": language, "keyword": "BURNOUT", "script": self.script,
                                              "score": None, "guard": None, "skill_version": "1",
                                              "rules_version": "1"})
        if status == "approved":
            self.store.update_script("c1", row["id"], {"status": "approved"})
        return row["id"]

    def make(self, sid, t="self_check", keyword="BURNOUT", meaning=False, **body):
        answer = {**copy.deepcopy(EXAMPLES[t]), "keyword": keyword}
        if meaning:                     # a guide in a language beyond en/hi/hinglish carries its English meaning
            answer["meaning_en"] = " ".join(["meaning"] * 400)
        self.model.answers = [answer, api_score(9)]
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid, **body})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_needs_an_approved_script(self):
        sid = self.add_script(status="draft")
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "script_not_approved"))
        self.assertEqual(self.client.post("/v1/growth/handouts", json={"script_id": "nope"}).status_code, 404)

    def test_make_confirm_take_then_pdf_with_booking_page(self):
        sid = self.add_script()
        g = self.make(sid)                              # checklist topic → self-check by default
        self.assertEqual(g["format"], {"type": "self_check", "look": "clean", "angle": "howto"})
        self.assertEqual((g["pages"], g["take_confirmed"], g["keyword"]), (2, False, "BURNOUT"))
        self.assertTrue(g["updated_at"], "the app waits for a new version by it when its connection drops")
        self.assertEqual(self.model.calls[0]["guide_type"], "self_check")
        calls = len(self.model.calls)
        again = self.client.post("/v1/growth/handouts", json={"script_id": sid}).json()
        self.assertEqual((again["id"], len(self.model.calls)), (g["id"], calls), "the existing guide, no model call")
        pdf_url = f"/v1/growth/handouts/{g['id']}/pdf"
        take = f"/v1/growth/handouts/{g['id']}/take"
        r = self.client.put(take, json={"text": "My client Ravi Kumar, 9876543210, felt this too."})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "identifiers_detected"))
        r = self.client.put(take, json={"text": "My therapy is guaranteed to cure your burnout."})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, "guard_blocked"))
        ok = self.client.put(take, json={"text": "I see this every week. Start with one small change."}).json()
        self.assertEqual((ok["take_confirmed"], ok["my_take"]),
                         (True, "I see this every week. Start with one small change."))
        r = self.client.get(pdf_url)
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "agree_first"),
                         "the counsellor reads it and takes responsibility before the PDF opens")
        self.assertIn("responsible", r.json()["detail"]["message"])
        agreed = self.client.put(f"/v1/growth/handouts/{g['id']}/agree").json()
        self.assertTrue(agreed["responsibility_agreed"])
        self.store.set_booking_slug("c1", "meera-shah")
        from unittest import mock
        seen, real = [], guide_render.render

        def spy(h, brand, **kw):
            seen.append(kw)
            return real(h, brand, **kw)
        with mock.patch.object(guide_render, "render", spy):
            pdf = self.client.get(pdf_url)
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertIn("BURNOUT-free-guide.pdf", pdf.headers["content-disposition"])
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(seen[0]["booking_url"], "https://app.yourcounselor.in/meera-shah")
        again = self.make(g["script_id"], remake=True)
        self.assertFalse(again["responsibility_agreed"], "a remade guide is read and agreed again")
        self.assertEqual((seen[0]["guide_type"], seen[0]["branding"]), ("self_check", "own"))
        self.assertEqual(seen[0]["photo_type"], "image/png")

    def test_choices_look_change_and_languages(self):
        sid = self.add_script()
        g = self.make(sid, t="say_cards", guide_type="say_cards", look="calm", angle="story", language="hinglish")
        self.assertEqual((g["format"]["type"], g["format"]["look"], g["format"]["angle"], g["language"]),
                         ("say_cards", "calm", "story", "hinglish"))
        self.assertEqual((self.model.calls[0]["angle"], self.model.calls[0]["language"]), ("story", "hinglish"))
        calls = len(self.model.calls)
        changed = self.client.put(f"/v1/growth/handouts/{g['id']}/look", json={"look": "bold"}).json()
        self.assertEqual((changed["format"]["look"], len(self.model.calls)), ("bold", calls), "no AI call")
        bad = [({"guide_type": "poster"}, "invalid"), ({"look": "neon"}, "invalid"), ({"angle": "rant"}, "invalid"),
               ({"language": "xx"}, "invalid"), ({"language": "mr"}, "language_not_in_kit"),
               ({"language": "hi"}, "language_not_in_kit")]
        for extra, err in bad:
            r = self.client.post("/v1/growth/handouts", json={"script_id": sid, "remake": True, **extra})
            self.assertEqual((r.status_code, r.json()["detail"]["error"]), (422, err), extra)
        self.assertIn("Brand Kit", self.client.post(
            "/v1/growth/handouts", json={"script_id": sid, "remake": True, "language": "ta"}).json()["detail"]["message"])

    def test_a_guide_comes_in_its_scripts_language_and_english_is_always_offered(self):
        # Owner, 27 Dec 2026: "I made 2 scripts in Marathi and they came out well, but the PDF is in English only."
        # The guide is now written in the script's language by default (older apps send it, newer apps send nothing),
        # and English can always be chosen instead.
        from app.growth import languages
        for code in languages.EXTRA:
            with self.subTest(language=code):
                sid = self.add_script(language=code)
                g = self.make(sid, meaning=True)
                self.assertEqual(g["language"], code)
                self.assertEqual(self.model.calls[-2]["language"], code, "the AI writes it in the script's language")
                again = self.make(sid, meaning=True, remake=True, language=code)
                self.assertEqual(again["language"], code)
                self.client.put(f"/v1/growth/handouts/{g['id']}/take", json={"text": "Start with one small change."})
                self.client.put(f"/v1/growth/handouts/{g['id']}/agree")
                pdf = self.client.get(f"/v1/growth/handouts/{g['id']}/pdf")
                self.assertTrue(pdf.content.startswith(b"%PDF"), code)
        sid = self.add_script(language="mr")
        english = self.make(sid, remake=True, language="en")
        self.assertEqual(english["language"], "en", "English is always offered")
        self.client.put("/v1/growth/brand-kit", json={"languages": ["hinglish"]})
        self.assertEqual(self.make(sid, remake=True, language="en")["language"], "en",
                         "even when English isn't in the Brand Kit")
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid, "remake": True, "language": "ta"})
        self.assertEqual(r.json()["detail"]["error"], "language_not_in_kit", "another language must be one they read")

    def test_booking_line_set_changed_reset_and_kept_on_remake(self):
        sid = self.add_script()
        r = self.client.put("/v1/growth/brand-kit", json={
            "guide_message": "Feeling burnt out? Let's talk it through.", "pdf_branding": "mixed",
            "series_name": "Calm Notes by Meera", "session_kind": "paid", "session_price": 500, "session_minutes": 15,
            "session_mode": "both"})
        self.assertEqual(r.status_code, 200, r.text)
        g = self.make(sid)
        self.assertEqual((g["message"], g["message_edited"]), ("Feeling burnt out? Let's talk it through.", False))
        url = f"/v1/growth/handouts/{g['id']}/message"
        own = self.client.put(url, json={"message": "Scored 3 or more? Let's look at it together."}).json()
        self.assertEqual((own["message"], own["message_edited"]), ("Scored 3 or more? Let's look at it together.", True))
        r = self.client.put(url, json={"message": "Guaranteed cure in 3 sessions."})
        self.assertEqual(r.status_code, 422)
        again = self.make(sid, remake=True)
        self.assertEqual((again["message"], again["format"]["type"]),
                         ("Scored 3 or more? Let's look at it together.", "self_check"))
        back = self.client.put(url, json={"message": ""}).json()
        self.assertEqual((back["message"], back["message_edited"]), ("Feeling burnt out? Let's talk it through.", False))
        kit = self.client.get("/v1/growth/brand-kit").json()
        self.assertEqual(kit["options"]["guide_choices"]["pdf_branding"][0]["id"], "own")
        bad = self.client.put("/v1/growth/brand-kit", json={"session_minutes": 500})
        self.assertEqual(bad.status_code, 422)

    def test_every_ai_guide_costs_one_credit_and_the_look_and_pdf_are_free(self):
        # Owner, 26 Dec 2026: an AI script and its free guide are 1 + 1 credits.
        sid = self.add_script()
        g = self.make(sid)
        self.assertEqual(len(self.credits.held), 1, "the first guide is 1 credit")
        self.client.put(f"/v1/growth/handouts/{g['id']}/look", json={"look": "bold"})
        self.assertIn(self.client.get(f"/v1/growth/handouts/{g['id']}/pdf").status_code, (200, 409))
        self.assertEqual(len(self.credits.held), 1, "changing the look and the PDF are free")
        self.make(sid, remake=True)
        self.assertEqual(len(self.credits.held), 2)
        self.assertEqual(self.credits.settled[-1][1], True)
        self.credits.refuse = True
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid, "remake": True})
        self.assertEqual(r.status_code, 402)
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual(r.status_code, 200, "opening the existing guide never costs")

    # --- Own scripts get free guides too (owner, 26 Dec 2026: "1 PDF, from the AI or own script") -------------
    def add_own(self, keyword_chosen=True):
        from app.growth import scripts
        s = scripts.own_script(title="Sunday night dread", keyword="SUNDAY", keyword_chosen=keyword_chosen,
                               text="Do Sunday evenings feel heavy?\n\nNotice it.\n\nPlan one small thing.\n\n"
                                    "Talk to someone.", language="en")
        row = self.store.create_script("c1", {"topic_id": "OWN-000", "topic_version": 0, "hook_family": "own",
                                              "language": "en", "keyword": "SUNDAY", "script": s, "score": None,
                                              "guard": None, "skill_version": "own", "rules_version": "1"})
        self.store.update_script("c1", row["id"], {"status": "approved"})
        return row["id"]

    def test_a_guide_from_my_own_script_is_one_guide_charge_and_treated_as_sensitive(self):
        sid = self.add_own()
        g = self.make(sid, t="cheat_sheet", keyword="SUNDAY", guide_type="cheat_sheet")
        self.assertEqual(self.credits.kinds, ["guide"], "1 credit (today's free ones first)")
        sent = self.model.calls[0]
        self.assertTrue(sent["topic"]["own_script"])
        self.assertEqual(sent["topic"]["points"], [], "the guide finds its 4 points in my words")
        self.assertIn("crisis_line", sent, "counted as sensitive: nobody checked the topic")
        self.assertEqual((g["keyword"], len(g["handout"]["points"])), ("SUNDAY", 4))
        self.make(sid, t="cheat_sheet", keyword="SUNDAY", remake=True)
        self.assertEqual(self.credits.kinds, ["guide", "guide"])
        from unittest import mock
        seen, real = [], guide_render.render

        def spy(h, brand, **kw):
            seen.append(kw)
            return real(h, brand, **kw)
        self.client.put(f"/v1/growth/handouts/{g['id']}/agree")
        with mock.patch.object(guide_render, "render", spy):
            self.client.get(f"/v1/growth/handouts/{g['id']}/pdf")
        self.assertTrue(seen and seen[0]["sensitive"], "the PDF is drawn as a sensitive topic too")

    def test_my_own_script_needs_a_comment_keyword_first(self):
        sid = self.add_own(keyword_chosen=False)
        r = self.client.post("/v1/growth/handouts", json={"script_id": sid})
        self.assertEqual((r.status_code, r.json()["detail"]["error"]), (409, "keyword_first"))
        self.assertEqual(self.model.calls, [], "no AI call")

    def test_an_ai_scripts_first_guide_and_a_remake_are_guide_charges(self):
        sid = self.add_script()
        self.make(sid)
        self.assertEqual(self.credits.kinds, ["guide"])
        self.make(sid, remake=True)
        self.assertEqual(self.credits.kinds, ["guide", "guide"])

    def test_options(self):
        o = self.client.get("/v1/growth/handouts/options").json()
        self.assertEqual((len(o["types"]), len(o["looks"]), len(o["angles"])), (5, 4, 5))


URL = os.environ.get("TEST_DATABASE_URL", "")
HAVE_DB = bool(URL) and importlib.util.find_spec("psycopg") is not None


@unittest.skipUnless(HAVE_DB, "TEST_DATABASE_URL not set")
class HandoutDbTests(unittest.TestCase):
    def test_store_upsert_booking_page_and_account_deletion(self):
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
        script = store.create_script(cid, {"topic_id": "WRK-001", "topic_version": 1, "hook_family": "retention",
                                           "language": "en", "keyword": "BURNOUT", "script": {"keyword": "BURNOUT"},
                                           "score": None, "guard": None, "skill_version": "1", "rules_version": "1"})
        row = {"script_id": script["id"], "keyword": "BURNOUT", "language": "en", "handout": EXAMPLES["cheat_sheet"],
               "score": {"scores": {"delight": 9}}, "guard": {"block": False}, "pages": 2, "skill_version": "3.0",
               "rules_version": "0.1.0"}
        first = store.save_handout(cid, row)
        second = store.save_handout(cid, {**row, "pages": 3})
        self.assertEqual((second["id"], second["pages"]), (first["id"], 3), "one guide per script")
        self.assertIsNone(store.get_handout(str(uuid.uuid4()), hid=first["id"]), "only the owner")
        self.assertIsNone(store.booking_slug(cid))
        slug = f"g{cid[:8]}"
        q("insert into booking_settings (clinician_id, slug, display_name) values (%s,%s,'Dr X')", cid, slug)
        self.assertIsNone(store.booking_slug(cid), "only when booking is switched on")
        q("update booking_settings set enabled=true where clinician_id=%s", cid)
        self.assertEqual(store.booking_slug(cid), slug)
        self.assertEqual(db.delete_account(cid), "deleted")
        self.assertEqual(q("select 1 from growth_handouts where clinician_id=%s", cid), [])


if __name__ == "__main__":
    unittest.main()
