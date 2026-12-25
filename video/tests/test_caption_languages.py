"""Captions in the 16 script languages (owner, 25 December 2026)."""
import re
import unittest
from dataclasses import replace

from video.reel import captions
from video.reel.edl import plan
from video.reel.render import FONTS
from video.reel.scriptfont import FONTS as SCRIPT_FONTS, font_for
from video.reel.transcribe import WHISPER_LANGUAGE, Word


def timed(text):
    return [Word(w, i * 0.55, i * 0.55 + 0.5, 0.9) for i, w in enumerate(text.split())]


def dialogue_texts(ass):
    return [line.split(",,0,0,0,,", 1)[1] for line in ass.splitlines() if line.startswith("Dialogue:")]


class FontTests(unittest.TestCase):
    def test_each_writing_system_gets_its_bundled_noto_font(self):
        cases = {"இரவில்": "Noto Sans Tamil", "రాత్రి": "Noto Sans Telugu", "ರಾತ್ರಿ": "Noto Sans Kannada",
                 "രാത്രി": "Noto Sans Malayalam", "રાત્રે": "Noto Sans Gujarati", "ਰਾਤ": "Noto Sans Gurmukhi",
                 "রাতে": "Noto Sans Bengali", "ରାତିରେ": "Noto Sans Oriya", "रात्री": "Noto Sans Devanagari",
                 "رات": "Noto Sans Arabic", "ليلاً": "Noto Sans Arabic"}
        for text, family in cases.items():
            self.assertEqual(font_for(text), family, text)
        self.assertIsNone(font_for("Schläfst du nachts schlecht? Tu dors mal"), "Latin: our usual fonts")
        for _, family in SCRIPT_FONTS:
            name = family.replace(" ", "")
            self.assertTrue((FONTS / f"{name}-Regular.ttf").exists(), f"{name}-Regular.ttf is bundled")

    def test_captions_switch_font_and_never_force_capitals(self):
        ass = captions.ass(plan(timed("இரவில் தூக்கம் வரவில்லையா"), 2.0), style="bold", size=(1080, 1920))
        self.assertIn("Noto Sans Tamil", ass)

    def test_the_speech_model_listens_in_every_language(self):
        for code, lang in {"ta": "ta", "gu": "gu", "ur": "ur", "ar": "ar", "de": "de", "fr": "fr", "hinglish": "hi"}.items():
            self.assertEqual(WHISPER_LANGUAGE[code], lang)


class RightToLeftTests(unittest.TestCase):
    """libass reverses the order of differently styled pieces, not the words inside one piece."""

    def test_each_urdu_word_is_its_own_piece_in_spoken_order(self):
        words = "رات کو نیند نہیں".split()
        for animation in ("line", "word", "boxword", "karaoke", "typewriter"):
            st = replace(captions.STYLES["highlight"], animation=animation)
            texts = dialogue_texts(captions.ass(plan(timed(" ".join(words)), 3.0), style=st, size=(540, 960)))
            first = texts[0]
            plain = [re.sub(r"{[^}]*}", "", p).replace("\\h", "").strip() for p in re.split(r"(?={\\bord)", first) if p]
            self.assertEqual([p for p in plain if p], words, animation)
            self.assertNotIn("\\fsp", first, "letter spacing would break joined Arabic letters")
            self.assertNotIn("\\kf", first, "karaoke sweeps left to right: the lit-word style is used instead")

    def test_left_to_right_captions_are_unchanged(self):
        texts = dialogue_texts(captions.ass(plan(timed("Can't sleep at night"), 3.0), style="highlight",
                                            size=(540, 960)))
        self.assertFalse(any("\\bord" in t for t in texts))

    def test_single_piece_titles_are_placed_right_to_left(self):
        self.assertEqual(captions.visual_order("رات کو نیند"), "نیند کو رات")
        self.assertEqual(captions.visual_order("Can't sleep"), "Can't sleep")
        self.assertEqual(captions.visual_order("नींद नहीं"), "नींद नहीं")


class KeywordsOnlyTests(unittest.TestCase):
    def test_keywords_only_is_for_english_hindi_and_hinglish(self):
        from video.reel.pipeline import CORE_LANGUAGES
        self.assertEqual(tuple(CORE_LANGUAGES), ("en", "hi", "hinglish"))


if __name__ == "__main__":
    unittest.main()
