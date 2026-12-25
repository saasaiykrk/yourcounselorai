"""Crisis lines by the counsellor's country (owner, 25 December 2026). Stdlib only."""
import pathlib
import tempfile
import unittest

from app.growth import brand, crisis, guard

OTHER = """
## Other countries (Growth Studio content of counsellors outside India)
| Country | Code | Emergency | Crisis line | Crisis number(s) | Hours | Source to verify |
|---|---|---|---|---|---|---|
| United Kingdom | GB | **999** | Samaritans | **116 123** | 24×7, free | samaritans.org |
| Oman | OM | **9999** | — (emergency number only, see above) | — | — | moh.gov.om |

## Annual review procedure (owner)
"""


class CountryTests(unittest.TestCase):
    def setUp(self):
        self.real = crisis.REGISTER
        text = self.real.read_text(encoding="utf-8")
        tmp = pathlib.Path(tempfile.mkdtemp()) / "crisis-resources.md"
        tmp.write_text(text.replace("## Annual review procedure (owner)\n", OTHER, 1), encoding="utf-8")
        crisis.REGISTER = tmp
        self._clear()

    def tearDown(self):
        crisis.REGISTER = self.real
        self._clear()

    @staticmethod
    def _clear():
        for f in (crisis.numbers, crisis.other_countries, crisis.short_line):
            f.cache_clear()

    def test_india_is_unchanged_and_the_default(self):
        india = crisis.short_line("en")
        self.assertIn("Tele-MANAS 14416", india)
        self.assertEqual(crisis.short_line("en", "IN"), india)
        self.assertEqual(crisis.short_line("en", None), india)
        self.assertEqual(crisis.main_number(None), "14416")

    def test_a_country_in_the_register_gets_its_own_line(self):
        self.assertEqual(crisis.short_line("en", "GB"), "In crisis? Call Samaritans 116 123 or 999.")
        self.assertEqual(crisis.main_number("GB"), "116 123")
        self.assertIn("Samaritans 116 123", crisis.disclaimer("Dr. Meera", "en", "GB"))
        self.assertNotIn("Tele-MANAS", crisis.footer("en", "GB"))

    def test_emergency_only_country(self):
        self.assertEqual(crisis.short_line("en", "OM"), "In crisis? Call 9999.")
        self.assertEqual(crisis.main_number("OM"), "9999")

    def test_a_country_not_yet_in_the_register_shows_india(self):
        self.assertIn("Tele-MANAS", crisis.short_line("en", "DE"))
        self.assertEqual(crisis.country_code("DE"), "IN")

    def test_register_numbers_of_any_country_are_allowed_others_are_not(self):
        self.assertEqual(crisis.unknown_numbers("Call Samaritans 116 123 or 999 now"), [])
        self.assertEqual(crisis.unknown_numbers("Call the helpline 98765 43210"), ["98765", "43210"])

    def test_the_guard_wants_the_countrys_line_on_sensitive_content(self):
        kit = {"country": "GB", "display_name": "Dr. Meera"}
        uk = guard.check("script", {"caption": crisis.short_line("en", "GB"), "end_card": crisis.short_line("en", "GB")},
                         sensitive=True, brand=kit)
        self.assertNotIn("4.crisis_line", [f.rule for f in uk.blocks])
        india_line = guard.check("script", {"caption": crisis.short_line("en"), "end_card": crisis.short_line("en")},
                                 sensitive=True, brand=kit)
        self.assertIn("4.crisis_line", [f.rule for f in india_line.blocks], "a UK counsellor's reel needs the UK line")


class BrandKitCountryTests(unittest.TestCase):
    def test_country_is_a_choice_from_the_list(self):
        self.assertEqual(brand.clean({"country": "GB"}, lambda p: p), {"country": "GB"})
        with self.assertRaises(brand.BrandKitError):
            brand.clean({"country": "Narnia"}, lambda p: p)
        ids = [c["id"] for c in brand.options()["countries"]]
        self.assertEqual(ids[0], "IN")
        self.assertEqual(len(ids), 14)


if __name__ == "__main__":
    unittest.main()
