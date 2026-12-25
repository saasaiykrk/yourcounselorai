"""16 script languages (owner, 25 December 2026). Stdlib only."""
import unittest

from app.growth import guard, languages, scripts, topics


def tamil_script(meaning: str) -> dict:
    return {"language": "ta", "hook_family": "retention", "title": "Sleep", "label": "தூக்கம் 😴",
            "hooks": ["இரவில் தூக்கம் வரவில்லையா?", "இதை கேளுங்கள்.", "நான்கு விஷயங்கள்."],
            "beats": [{"beat": "H", "spoken": "இரவில் தூக்கம் வரவில்லையா? இதை கேளுங்கள்.", "onscreen": ""}],
            "points": [{"title": "a", "spoken": "முதலில், ஒரே நேரத்தில் படுங்கள்."}],
            "caption": {"first_line": "Comment SLEEP", "body": "", "hashtags": []}, "keyword": "SLEEP",
            "end_card": "Comment SLEEP", "meaning_en": meaning}


class LanguageListTests(unittest.TestCase):
    def test_sixteen_languages_core_first(self):
        self.assertEqual(len(languages.ALL), 16)
        self.assertEqual(list(languages.ALL)[:3], ["en", "hi", "hinglish"])
        for code in ("mr", "gu", "bn", "ta", "te", "kn", "ml", "pa", "ur", "or", "de", "fr", "ar"):
            self.assertTrue(languages.is_extra(code), code)
        self.assertTrue(languages.rtl("ar") and languages.rtl("ur") and not languages.rtl("ta"))
        self.assertEqual(languages.whisper("hinglish"), "hi")

    def test_a_pasted_script_language_is_recognised_from_its_letters(self):
        self.assertEqual(languages.detect("இரவில் தூக்கம் வரவில்லையா?"), "ta")
        self.assertEqual(languages.detect("શું તમને ઊંઘ નથી આવતી?"), "gu")
        self.assertEqual(languages.detect("क्या आपको नींद नहीं आती?"), "hi")
        self.assertEqual(languages.detect("کیا آپ کو نیند نہیں آتی؟"), "ur")
        self.assertEqual(languages.detect("Can't sleep at night?"), "en")
        self.assertEqual(scripts.own_language("இரவில் தூக்கம்", None), "ta")
        self.assertEqual(scripts.own_language("इरवील", "mr"), "mr", "the counsellor's own choice wins")

    def test_every_topic_can_be_written_in_the_extra_languages(self):
        t = next(iter(topics.bank().values()))
        self.assertTrue(topics.writable(t, "ta") and topics.writable(t, "de") and topics.writable(t, "en"))
        self.assertFalse(topics.writable(t, "klingon"))


class EnglishMeaningTests(unittest.TestCase):
    """The Ethics Guard's phrase lists don't read Tamil, so a Tamil script carries its English meaning, checked too."""

    def test_the_guard_reads_the_english_meaning(self):
        bad = tamil_script("Can't sleep at night? Listen. A client of mine was cured in a week.")
        result = guard.check("script", scripts.guard_fields(bad))
        self.assertIn("2.testimonial", [f.rule for f in result.blocks])
        self.assertEqual([f.field for f in result.blocks if f.rule == "2.testimonial"], ["meaning_en"])

    def test_a_script_in_an_extra_language_needs_its_english_meaning(self):
        t = next(iter(topics.bank().values()))
        problems = scripts.extra_problems(tamil_script(""), t, [], "retention", "ta")
        self.assertTrue(any("meaning_en" in p for p in problems))
        ok = tamil_script(" ".join(["Can't sleep at night? Listen to this. First, go to bed at the same time."] * 3))
        self.assertFalse(any("meaning_en" in p for p in scripts.extra_problems(ok, t, [], "retention", "ta")))

    def test_core_languages_need_no_english_meaning(self):
        t = next(iter(topics.bank().values()))
        s = {**tamil_script(""), "language": "hi"}
        self.assertFalse(any("meaning_en" in p for p in scripts.extra_problems(s, t, [], "retention", "hi")))
        self.assertNotIn("meaning_en", scripts.guard_fields({**s, "meaning_en": None}))

    def test_an_edit_drops_the_stale_english_meaning(self):
        old = tamil_script("Can't sleep at night? Listen to this.")
        self.assertFalse(scripts.spoken_changed(old, dict(old)))
        new = scripts.apply_edits(old, {"hooks": ["புதிய வரி", "இரண்டு", "மூன்று"]})
        self.assertTrue(scripts.spoken_changed(old, new))


if __name__ == "__main__":
    unittest.main()
