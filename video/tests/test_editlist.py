"""Edit lists (owner, 24 Dec 2026): the counsellor's own shot list, read by plain code (no AI, no tokens).
Run: python -m unittest video.tests.test_editlist -v"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from video.reel import editlist, graphics
from video.reel.edl import EDL
from video.reel.transcribe import Word
from video.tests.test_reel import FakeTranscriber, make_clip

LIST = """# spoken words | type | what appears | search words or image prompt | backup | seconds
Do situations sochiye|TEXT|Two plain dark cards side by side, empty|None|None|3
aapko pakka pata hai|TEXT|Left card: SHOCK, 100%|None|None|3
Zyada stress kis mein hoga?|FACE|Cards disappear. Slow zoom in. Hold through the pause|None|None|3
Interview ke baad HR|STOCK|Empty chair in a waiting area|empty waiting room chairs office|lobby|3
kam socha karo|TEXT|The words KAM SOCHO are written, then crossed out|None|None|3
Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist|None|None|4
2016 mein University College London|TEXT|Small source line at the bottom: de Berker et al., 2016, Nature Communications|None|None|6
Do baatein aur|FACE|Face only. No music, no effects|None|None|9
Tele MANAS, 14416|TEXT|Clean card: findahelpline.com. Below it: India, Tele MANAS 14416, free, 24x7. Keep it for 6 seconds|None|None|6
Confident log kya sach|TEXT|End screen: empty space on the right for the next video, title "Confidence aata kahan se hai?"|None|None|15
"""

SAID = ("Do situation sochiye. Aapko pakkaa pataa hai. Zyaada stress kis mein hoga? Interview ke baad HR. Log kehte "
        "hain kam socha karo. Main psychologist hun. 2016 mein University College London ne dekha. Do baaten aur. "
        "Tele MANAS 14416. Confident log kya sach mein darte nahi?").split()


def words(tokens, gap=0.4):
    return [Word(t, i * gap, i * gap + 0.3, 0.95) for i, t in enumerate(tokens)]


class ParseTests(unittest.TestCase):
    def test_rows_types_and_limits(self):
        rows = editlist.parse(LIST)
        self.assertEqual([r.kind for r in rows][:4], ["TEXT", "TEXT", "FACE", "STOCK"])
        self.assertEqual(rows[3].search, "empty waiting room chairs office")
        self.assertEqual(rows[-1].seconds, 15.0)
        with self.assertRaises(editlist.EditListError):
            editlist.parse("just some text\nwith no rows")
        with self.assertRaises(editlist.EditListError):
            editlist.parse("x" * (editlist.MAX_CHARS + 1))

    def test_spreadsheet_quotes_are_kept_where_they_belong(self):
        r = editlist.parse('"Ise hatao!"|TEXT|"""AAJ MANN NAHI HAI"" in plain white"|None|None|3')[0]
        self.assertEqual(r.spoken, "Ise hatao!")
        self.assertEqual(editlist.text_graphic(r.what, [], "", set())["props"], {"text": "AAJ MANN NAHI HAI",
                                                                                 "full": True})


class LocateTests(unittest.TestCase):
    def test_each_line_is_found_in_order_despite_hinglish_spelling(self):
        rows = editlist.parse(LIST)
        placed, missing = editlist.locate(rows, words(SAID))
        self.assertEqual(missing, [])
        firsts = [p.first for p in placed]
        self.assertEqual(firsts, sorted(firsts), "in list order")
        self.assertEqual(SAID[placed[1].first], "Aapko")

    def test_devanagari_transcripts_match_roman_lists(self):
        placed, missing = editlist.locate(editlist.parse("main psychologist hoon|FACE|Face only|None|None|3"),
                                          words(["नमस्ते", "मैं", "psychologist", "हूँ"]))
        self.assertEqual((missing, placed[0].first), ([], 1))

    def test_a_line_that_was_never_said_is_reported_not_guessed(self):
        rows = editlist.parse("bilkul alag baat hai yahan|TEXT|HELLO|None|None|3")
        placed, missing = editlist.locate(rows, words(SAID))
        self.assertEqual((placed, [r.n for r in missing]), ([], [1]))


class TextTests(unittest.TestCase):
    def g(self, what, allowed=frozenset({"14416"})):
        return editlist.text_graphic(what, ["Chinta", "pakke", "jawab"], "Dr Meera", set(allowed))

    def test_the_common_kinds(self):
        self.assertEqual(self.g("Small name strip, lower left: your name, Psychologist"),
                         {"component": "lower_third", "props": {"name": "Dr Meera", "role": "Psychologist"}})
        self.assertEqual(self.g("Small source line: Ruby et al., 2011, Health Psychology. 279 log")["component"],
                         "source")
        self.assertEqual(self.g("Card 3, larger: Agar thoda bura hua, toh kya maine sambhal liya?")["props"]["large"],
                         True)
        self.assertEqual(self.g("Left card: LOOK. Seedhi peeth, tez awaaz")["props"],
                         {"side": "left", "text": "LOOK", "sub": "Seedhi peeth, tez awaaz"})
        self.assertEqual(self.g("91% in large yellow numbers")["props"]["value"], "91%")
        self.assertEqual(self.g("Two questions: KYA POORA HUA? and KISSE JUDE?")["props"]["items"],
                         ["KYA POORA HUA?", "KISSE JUDE?"])
        self.assertEqual(self.g("The full line, word by word, on a plain dark background")["props"]["words"],
                         ["Chinta", "pakke", "jawab"])
        self.assertEqual(self.g('End screen: empty space on the right, title "Insult ka jawab kaise de?"')["props"],
                         {"title": "Insult ka jawab kaise de?"})

    def test_crossed_out_words(self):
        self.assertEqual(self.g("KHARAB is crossed out. Below it: THAKA HUA")["props"]["stays"], "THAKA HUA")
        self.assertEqual(self.g("1 GHANTA KAAM is crossed out. 12 BAAR SHURU stays")["props"]["text"], "1 GHANTA KAAM")
        p = self.g("STOP OVERTHINKING, then the word OVERTHINKING is crossed out")["props"]
        self.assertEqual((p["text"], p["strike"]), ("STOP OVERTHINKING", "OVERTHINKING"))
        self.assertEqual(self.g("PEHLE FEELING, PHIR KAAM. Then a line through it")["props"]["text"],
                         "PEHLE FEELING, PHIR KAAM")

    def test_charts_and_descriptions_wait_for_step_2(self):
        for what in ("Two bars: ANDAZA is short, ASLI ANUBHAV is taller", "A blank page with one empty line",
                     "A dial moves from 0% to 100%, then stops at 50%", "Tally marks: four lines and one across"):
            self.assertIsNone(self.g(what), what)

    def test_helpline_cards_show_only_register_numbers(self):
        g = self.g("Clean card: findahelpline.com. Below it: India, Tele MANAS 14416, free, 24x7. Keep it for 6 "
                   "seconds")
        self.assertEqual(g["props"]["text"], "India, Tele MANAS 14416, free, 24x7")
        self.assertEqual(g["removed"], 1, "the website is not in the crisis register")
        self.assertIsNone(self.g("Clean card: Call 98765 43210, free"), "a number outside the register: no card")


class DirectionTests(unittest.TestCase):
    def test_face_directions_graphics_and_report(self):
        rows = editlist.parse(LIST)
        w = words(SAID)
        placed, missing = editlist.locate(rows, w)
        edl = EDL(len(w) * 0.4 + 1, w, [])
        d = editlist.directions(rows, placed, missing, edl, "Dr Meera", {"14416"})
        self.assertEqual(len(d.slow_zooms), 1)
        self.assertEqual(len(d.no_music), 1)
        self.assertEqual(d.no_music, d.no_effects)
        kinds = [g["component"] for g in d.graphics]
        self.assertEqual(kinds, ["card", "crossed", "lower_third", "source", "helpline", "end_screen"])
        end = d.graphics[-1]
        self.assertAlmostEqual(end["end"] - end["start"], 15.0, delta=0.01)
        self.assertEqual(d.report["later"], {"chart": 1, "stock": 1, "image": 0, "draw": 0})
        self.assertEqual((d.report["ai_tokens"], d.report["helpline_parts_removed"]), (0, 1))
        held = editlist.keep_pauses(placed, w)
        self.assertEqual(len(held), 1, "Hold through the pause keeps that pause")

    def test_every_new_piece_draws(self):
        pl = graphics.Place(1920, 1080, 1400, 540, 800)
        b = graphics.Brand()
        for comp, props in (("source", {"text": "x", "lead": "Y"}), ("note", {"text": "x"}),
                            ("card", {"label": "1", "text": "x", "source": "y"}), ("line", {"text": "x", "full": 1}),
                            ("word_by_word", {"words": ["a", "b"], "times": [1, 1.5]}),
                            ("big_number", {"value": "91%", "colour": "yellow", "side": "x"}),
                            ("crossed", {"text": "a b", "strike": "b", "stays": "c"}),
                            ("end_screen", {"title": "Next"}), ("helpline", {"text": "Tele MANAS 14416"}),
                            ("chat", {"count": 3})):
            events = graphics.render_events([{"component": comp, "start": 1.0, "end": 3.0, "props": props}], pl, b)
            self.assertTrue(events and all(e.startswith("Dialogue:") for e in events), comp)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class EndToEndTests(unittest.TestCase):
    def test_a_video_with_an_edit_list_uses_no_ai(self):
        from video.reel.pipeline import run
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        said = words("Main psychologist hoon. Do baatein aur hain. Yeh sach hai.".split(), 0.5)
        src = tmp / "raw.mp4"
        make_clip(src, said, 6.0, "640x360")
        calls = []
        report = run(src, tmp / "job", FakeTranscriber(said), mode="full", shape="16:9", ai=lambda x: calls.append(x),
                     edit_list="Main psychologist hoon|TEXT|Small name strip, lower left: your name, Psychologist||"
                               "|3\nDo baatein aur|FACE|Slow zoom in. No music||| 3",
                     allowed_numbers={"14416"})
        self.assertEqual(calls, [], "no AI call: the list says what to do")
        self.assertTrue(report["quality"]["passed"], report["quality"])
        self.assertEqual(report["edit_list"]["done"], 2)
        plan = json.loads((tmp / "job" / "plan.json").read_text())
        self.assertEqual(plan["source"], "edit_list")
        self.assertIn("lower_third", [g["component"] for g in plan["timed"]])


if __name__ == "__main__":
    unittest.main()
