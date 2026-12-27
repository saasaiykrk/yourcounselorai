"""Webinar demo codes: the rules without a database (app/demo.py). Standard library only."""
import unittest
from datetime import datetime, timedelta, timezone

from app import demo

UTC = timezone.utc
NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def code(**kw):
    return {"enabled": True, "starts_at": NOW - timedelta(hours=1), "ends_at": NOW + timedelta(hours=5),
            "max_signups": 3, "daily_limit": None} | kw


class DemoRulesTests(unittest.TestCase):
    def test_a_code_is_open_only_while_on_in_its_window_and_within_its_limits(self):
        self.assertTrue(demo.open_now(code(), NOW, 0, 0))
        self.assertTrue(demo.open_now(code(), NOW, 2, 2))
        self.assertFalse(demo.open_now(code(), NOW, 3, 0), "the sign-up limit is reached")
        self.assertFalse(demo.open_now(code(daily_limit=2), NOW, 2, 2), "today's limit is reached")
        self.assertTrue(demo.open_now(code(daily_limit=2), NOW, 2, 1), "yesterday's sign-ups don't count today")
        self.assertFalse(demo.open_now(code(enabled=False), NOW, 0, 0), "switched off")
        self.assertFalse(demo.open_now(code(starts_at=NOW + timedelta(minutes=1)), NOW, 0, 0), "not started")
        self.assertFalse(demo.open_now(code(ends_at=NOW), NOW, 0, 0), "ended")

    def test_the_admins_form_is_checked_and_tidied(self):
        d = demo.validate_code({"code": " webinar27 ", "max_signups": 100, "starts_at": "2026-12-28T10:00:00+05:30",
                                "ends_at": "2026-12-28T22:00:00+05:30"})
        self.assertEqual(d["code"], "WEBINAR27")
        self.assertEqual((d["credits"], d["hours"], d["enabled"], d["daily_limit"], d["label"]), (4, 24, True, None, ""))
        self.assertEqual(d["starts_at"], datetime(2026, 12, 28, 4, 30, tzinfo=UTC))
        one = demo.validate_code({"code": "A-1B", "max_signups": 1, "daily_limit": 1, "starts_at": "2026-12-28T10:00Z",
                                  "ends_at": "2026-12-29T10:00Z", "credits": 0, "hours": 48, "enabled": False})
        self.assertEqual((one["max_signups"], one["daily_limit"], one["credits"], one["hours"]), (1, 1, 0, 48))
        for bad, why in (({"code": "ab"}, "code"), ({"code": "with space"}, "code"), ({"max_signups": 0}, "max_signups"),
                         ({"daily_limit": 0}, "daily_limit"), ({"credits": 101}, "credits"), ({"hours": 0}, "hours"),
                         ({"hours": 169}, "hours"), ({"ends_at": "2026-12-28T09:00Z"}, "ends_at"),
                         ({"starts_at": "tomorrow"}, "starts_at")):
            with self.subTest(why), self.assertRaises(demo.DemoError) as e:
                demo.validate_code({"code": "WEB27", "max_signups": 5, "starts_at": "2026-12-28T10:00Z",
                                    "ends_at": "2026-12-28T20:00Z", **bad})
            self.assertIn(why, e.exception.message)

    def test_codes_typed_by_counsellors_are_matched_without_case_or_spaces(self):
        self.assertEqual(demo.normal_code("  webinar27 "), "WEBINAR27")
        self.assertIsNone(demo.normal_code("x"))
        self.assertIsNone(demo.normal_code("drop table;"))

    def test_demo_links_are_kept_for_demos(self):
        self.assertTrue(demo.is_demo_slug("demo-7f3k2a"))
        self.assertFalse(demo.is_demo_slug("dr-demo"))
        self.assertFalse(demo.is_demo_slug("demos"))

    def test_what_the_app_is_told(self):
        later = NOW + timedelta(hours=3)
        self.assertIsNone(demo.view(None, False))
        self.assertEqual(demo.view({"ends_at": later, "paid_at": None, "active": True, "slug": "demo-abc123"}, False),
                         {"active": True, "ends_at": later.isoformat(), "ended": False, "paid": False,
                          "booking_slug": "demo-abc123"})
        ended = demo.view({"ends_at": NOW, "paid_at": None, "active": False, "slug": None}, False)
        self.assertEqual((ended["active"], ended["ended"]), (False, True), "no plan: the account waits for one")
        self.assertFalse(demo.view({"ends_at": NOW, "paid_at": NOW, "active": False, "slug": None}, False)["ended"],
                         "a plan was bought")
        self.assertFalse(demo.view({"ends_at": NOW, "paid_at": None, "active": False, "slug": None}, True)["ended"],
                         "a plan given another way (an admin) also unlocks it")


if __name__ == "__main__":
    unittest.main()
