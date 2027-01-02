import unittest

from app.history_view import GUIDED_LABEL, guided_preview


class GuidedPreview(unittest.TestCase):
    def test_snapshot_case_shows_type_and_the_clinicians_words(self):
        text = "\n".join([GUIDED_LABEL, "Case type (as identified): Unresolved grief", "<case_snapshot>",
                          '{"age": "45"}', "</case_snapshot>", "<case_text>",
                          "Female 45 , holding feelings since lost of father", "</case_text>"])
        self.assertEqual(guided_preview(text), "Unresolved grief · Female 45 , holding feelings since lost of father")

    def test_older_guided_case_uses_the_summary(self):
        text = "\n".join([GUIDED_LABEL, "Case summary: 34F, panic attacks", "", "Facts provided by the clinician:"])
        self.assertEqual(guided_preview(text), "34F, panic attacks")

    def test_no_type_no_text_still_reads_plainly(self):
        self.assertEqual(guided_preview(GUIDED_LABEL + "\nCase summary: (not provided)"), "Guided consultation")

    def test_a_cut_off_case_text_still_shows(self):
        self.assertEqual(guided_preview(GUIDED_LABEL + "\n<case_text>\nA long case that was cut"), "A long case that was cut")

    def test_long_preview_is_shortened(self):
        out = guided_preview(GUIDED_LABEL + "\n<case_text>\n" + "word " * 100 + "\n</case_text>")
        self.assertLessEqual(len(out), 160)
        self.assertTrue(out.endswith("…"))

    def test_ordinary_consult_is_left_alone(self):
        self.assertIsNone(guided_preview("A 6 year old boy came"))


if __name__ == "__main__":
    unittest.main()
