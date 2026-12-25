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
        self.assertTrue(all("\\fscx150" in l for l in lines))
        self.assertNotIn("weakness.", " ".join(shown), "punctuation is dropped")
        self.assertTrue(any("anxiety" in x for x in shown))
        self.assertTrue(all(len(x.split()) <= 2 for x in shown), shown)


class SingleKeywordTests(unittest.TestCase):
    """Owner: "only the keyword", e.g. just "gaslighting", not whole phrases."""

    def _timed(self, text):
        ws = text.split()
        return ws, [i * 0.42 for i in range(len(ws))], [i * 0.42 + 0.3 for i in range(len(ws))]

    def test_topic_word_and_strong_words_only(self):
        from video.reel.keywords import keywords
        ws, s, e = self._timed(
            "Have you ever felt confused after a fight? That could be gaslighting. Gaslighting means someone makes "
            "you doubt your own memory. First, write down what really happened. Second, talk to a friend you trust. "
            "And fourth, the most important one, trust your feelings.")
        shown = [" ".join(ws[i:j + 1]).strip(".?,") for i, j in keywords(ws, s, e)]
        self.assertIn("gaslighting", shown)
        self.assertEqual(shown, ["confused", "gaslighting", "memory", "feelings"])
        for weak in ("write", "important", "happened", "First"):
            self.assertNotIn(weak, shown)

    def test_hindi_keyword(self):
        from video.reel.keywords import keywords
        ws, s, e = self._timed("यह गैसलाइटिंग हो सकती है। गैसलाइटिंग में कोई आपकी याददाश्त पर शक कराता है।")
        shown = [ws[i] for i, _ in keywords(ws, s, e)]
        self.assertIn("गैसलाइटिंग", shown)

    def test_two_word_topic_stays_together(self):
        from video.reel.keywords import keywords
        ws, s, e = self._timed("Today we talk about self awareness and why self awareness helps your relationships.")
        shown = [" ".join(ws[i:j + 1]) for i, j in keywords(ws, s, e, topic="Self awareness")]
        self.assertIn("self awareness", shown)
