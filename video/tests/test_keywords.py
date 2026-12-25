"""Key words only captions: our rules give the same words as the owner's video kit (its golden answers)."""
import json
import unittest
from pathlib import Path

from video.reel.keywords import important

GOLDEN = json.loads((Path(__file__).parent / "keyword_golden.json").read_text(encoding="utf-8"))


class KeywordTests(unittest.TestCase):
    def test_same_words_as_the_kit(self):
        for case in GOLDEN["words"]:
            with self.subTest(case["name"]):
                ws = case["words"]
                got = important([w["w"] for w in ws], [w["s"] for w in ws], [w["e"] for w in ws])
                self.assertEqual(sorted(got), case["important"])

    def test_empty(self):
        self.assertEqual(important([], [], []), set())


if __name__ == "__main__":
    unittest.main()


class KeyCaptionTests(unittest.TestCase):
    """The caption file shows only the key phrases, larger and in the accent colour."""

    def test_only_key_phrases_are_drawn(self):
        import re

        from video.reel import captions
        from video.reel.edl import plan
        from video.reel.transcribe import Word
        ws = GOLDEN["words"][0]["words"]
        words = [Word(w["w"], w["s"], w["e"]) for w in ws]
        edl = plan(words, 22.0)
        lines = [l for l in captions.ass(edl, "clean", key_only=True).splitlines() if ",Cap," in l]
        shown = [re.sub(r"{[^}]*}", "", l.split(",,", 2)[-1].split(",,", 1)[-1]) for l in lines]
        every = captions.ass(edl, "clean").count(",Cap,")
        self.assertTrue(0 < len(lines) < every, (len(lines), every))
        self.assertTrue(all("\\fscx130" in l for l in lines))
        self.assertNotIn("weakness.", " ".join(shown), "punctuation is dropped")
        self.assertTrue(any("anxiety" in x for x in shown))
