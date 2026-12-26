"""Pricing configuration rules (no database): validation, prices from the server's config only,
what the app is shown, and the audit diff."""
import copy
import unittest

from app import billing


def cfg(**changes):
    c = copy.deepcopy(billing.DEFAULT_CONFIG)
    c.update(changes)
    return c


class ConfigTests(unittest.TestCase):
    def test_defaults_are_valid_and_pricing_is_off(self):
        c = billing.validate({})
        self.assertFalse(c["enabled"])
        self.assertEqual(c["currency"], "INR")

    def test_invalid_values_are_all_reported(self):
        bad = cfg(enabled=True)
        bad["plans"]["practice"].update(price_month=-1, was_year=599900)       # old price not above the price
        bad["plans"]["scale"].update(guided_per_month=0)
        bad["plans"]["per_report"]["prices"]["guided"] = 50          # under ₹1
        bad["plans"]["byok_scale"]["name"] = " "
        bad["plans"]["learn"]["trial_days"] = -1
        bad["year_days"] = 0
        with self.assertRaises(billing.ConfigError) as cm:
            billing.validate(bad)
        text = " | ".join(cm.exception.problems)
        for part in ("practice.price_month", "practice.was_year", "scale.guided_per_month", "per_report.prices.guided",
                     "byok_scale.name", "learn.trial_days", "year_days"):
            self.assertIn(part, text)

    def test_unknown_or_wrongly_typed_settings_are_refused(self):
        for bad in ({"plans": {"gold": {}}}, {"enabled": "yes"}, {"currency": "USD"},
                    {"plans": {"scale": {"price_year": 199.5}}}, {"plans": {"scale": {"price_month": True}}},
                    {"plans": {"scale": {"discount": 10}}}, {"plans": {"learn": {"sell_month": False, "sell_year": False}}}):
            with self.assertRaises(billing.ConfigError, msg=bad):
                billing.validate(bad)

    def test_free_is_allowed_but_pricing_on_with_every_plan_off_is_not(self):
        c = cfg(enabled=True)
        c["plans"]["per_report"]["prices"]["direct"] = 0
        billing.validate(c)
        for p in billing.PLANS:
            c["plans"][p]["enabled"] = False
        with self.assertRaises(billing.ConfigError):
            billing.validate(c)

    def test_a_configuration_saved_before_the_new_plans_still_loads(self):
        old = {"enabled": True, "rollover": True, "currency": "INR",
               "plans": {"per_report": {"prices": {"guided": 14900, "direct": 9900}},
                         "sub_30": {"price": 199900}, "sub_50": {}, "byok": {"fee": 0}}}
        c = billing.validate(old)
        self.assertEqual(c["plans"]["per_report"]["prices"]["guided"], 14900, "the per-report prices are kept")
        self.assertEqual(c["plans"]["scale"]["price_year"], 1999900, "new plans start at the defaults")
        self.assertNotIn("rollover", c)

    def test_the_default_plans_are_the_launch_prices(self):
        p = billing.validate({})["plans"]
        self.assertEqual([p[n]["name"] for n in billing.TIERS],
                         ["Learn", "Practice", "Launch Trial", "BYOK Scale", "Scale"])
        self.assertEqual({n: (p[n]["price_month"], p[n]["price_year"], p[n]["was_year"]) for n in billing.TIERS},
                         {"learn": (59900, 499900, 0), "practice": (99900, 599900, 999900), "launch": (59900, 0, 0),
                          "byok_scale": (199900, 1499900, 1999900), "scale": (299900, 1999900, 2999900)})
        self.assertEqual((p["learn"]["trial_days"], p["scale"]["guided_per_month"], p["scale"]["extra_price"]),
                         (90, 10, 12900))
        self.assertEqual(p["per_report"]["prices"], {"guided": 19900, "direct": 9900}, "per report unchanged")
        self.assertEqual((p["print"]["price"], p["print"]["hours"]), (4900, 24), "single print unchanged")

    def test_what_each_plan_unlocks(self):
        self.assertEqual(billing.FEATURES["learn"], ("library", "reel_packs"))  # reels: every plan
        self.assertNotIn("guided_own_key", billing.FEATURES["practice"])
        self.assertIn("guided_own_key", billing.FEATURES["byok_scale"])
        self.assertIn("guided_included", billing.FEATURES["scale"])
        for t in ("practice", "byok_scale", "scale"):
            self.assertTrue({"library", "pdf", "booking", "appointments"} <= set(billing.FEATURES[t]), t)

    def test_diff_names_each_changed_value(self):
        a = billing.validate({})
        b = copy.deepcopy(a)
        b["plans"]["scale"]["price_year"] = 2499900
        b["enabled"] = True
        self.assertEqual(billing.diff(a, b), {"enabled": [False, True], "plans.scale.price_year": [1999900, 2499900]})
        b["plans"]["practice"]["enabled"] = False
        self.assertEqual(billing.newly_disabled(a, b), ["practice"])


class PriceTests(unittest.TestCase):
    def setUp(self):
        self.c = billing.validate(cfg(enabled=True))

    def test_complete_reels_are_bought_in_any_quantity(self):
        p = billing.price_for(self.c, "reel_pack", None, quantity=10)
        self.assertEqual((p.amount, p.credits, p.report_type, p.quantity), (39000, 10, "reel", 10))
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "reel_pack", None, quantity=51)
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "per_report", "guided", quantity=2)
        self.assertTrue(all("reel_packs" in billing.FEATURES[t] for t in billing.TIERS), "every plan")

    def test_prices_come_from_the_configuration(self):
        p = billing.price_for(self.c, "per_report", "guided")
        self.assertEqual((p.amount, p.credits, p.days, p.report_type), (19900, 1, None, "guided"))
        p = billing.price_for(self.c, "practice", None, period="year")
        self.assertEqual((p.amount, p.credits, p.days, p.period), (599900, 0, 365, "year"))
        p = billing.price_for(self.c, "practice", None, period="month")
        self.assertEqual((p.amount, p.days), (99900, 30))
        self.c["plans"]["practice"]["price_year"] = 549900
        self.assertEqual(billing.price_for(self.c, "practice", None, period="year").amount, 549900)

    def test_scale_reports_come_each_month_and_extras_at_scales_price(self):
        self.assertEqual(billing.price_for(self.c, "scale", None, period="month").credits, 10)
        self.assertEqual(billing.price_for(self.c, "scale", None, period="year").credits, 120, "12 months of 10")
        self.assertEqual((billing.allowance_windows(30), billing.allowance_windows(365)), (1, 12))
        p = billing.price_for(self.c, "scale_extra", None)
        self.assertEqual((p.amount, p.credits, p.report_type, p.days), (12900, 1, "guided", None))
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "scale_extra", "direct")

    def test_what_cannot_be_bought(self):
        off = billing.validate({})
        for args, kw, c in ((("scale", None), {"period": "year"}, off), (("per_report", None), {}, self.c),
                            (("per_report", "x"), {}, self.c), (("scale", "guided"), {"period": "year"}, self.c),
                            (("scale", None), {}, self.c), (("scale", None), {"period": "week"}, self.c),
                            (("per_report", "guided"), {"period": "month"}, self.c),
                            (("gold", None), {}, self.c), (("sub_30", None), {}, self.c), (("byok", None), {}, self.c)):
            with self.assertRaises(billing.NotPurchasable, msg=(args, kw)):
                billing.price_for(c, *args, **kw)
        self.c["plans"]["scale"]["sell_month"] = False
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "scale", None, period="month")
        self.c["plans"]["scale"]["enabled"] = False
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "scale", None, period="year")

    def test_a_single_print_is_one_page_for_the_admins_hours(self):
        p = billing.price_for(self.c, "print", None, item="cbt")
        self.assertEqual((p.amount, p.credits, p.days, p.item, p.report_type), (4900, 0, None, "cbt", None))
        self.assertEqual(self.c["plans"]["print"]["hours"], 24)
        for item in (None, ""):
            with self.assertRaises(billing.NotPurchasable, msg=item):
                billing.price_for(self.c, "print", None, item=item)
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "print", "guided", item="cbt")
        with self.assertRaises(billing.NotPurchasable, msg="a page is only for a single print"):
            billing.price_for(self.c, "per_report", "guided", item="cbt")
        self.c["plans"]["print"]["enabled"] = False
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "print", None, item="cbt")

    def test_single_print_settings_are_checked(self):
        for bad in ({"price": -1}, {"hours": 0}, {"hours": 24 * 8}):
            c = cfg()
            c["plans"]["print"].update(bad)
            with self.assertRaises(billing.ConfigError, msg=bad):
                billing.validate(c)
        old = copy.deepcopy(billing.DEFAULT_CONFIG)
        del old["plans"]["print"]
        self.assertEqual(billing.validate(old)["plans"]["print"]["price"], 4900, "saved configs from before get the default")

    def test_a_growth_pack_is_fifty_growth_credits_for_a_thousand_rupees_for_a_year(self):
        p = billing.price_for(self.c, "growth_pack", None)
        self.assertEqual((p.amount, p.credits, p.days, p.report_type, p.item), (100000, 50, 365, "growth", None))
        self.assertEqual(billing.price_for(self.c, "growth_pack", "growth").amount, 100000)
        for bad in ({"report_type": "guided"}, {"item": "cbt"}, {"period": "month"}):
            with self.assertRaises(billing.NotPurchasable, msg=bad):
                billing.price_for(self.c, "growth_pack", bad.get("report_type"), item=bad.get("item"),
                                  period=bad.get("period"))
        self.c["plans"]["growth_pack"]["enabled"] = False
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "growth_pack", None)

    def test_growth_pack_settings_are_checked_and_old_configs_get_the_default(self):
        for bad in ({"price": -1}, {"credits": 0}, {"days": 0}, {"days": 401}):
            c = cfg()
            c["plans"]["growth_pack"].update(bad)
            with self.assertRaises(billing.ConfigError, msg=bad):
                billing.validate(c)
        old = copy.deepcopy(billing.DEFAULT_CONFIG)
        del old["plans"]["growth_pack"]
        self.assertEqual(billing.validate(old)["plans"]["growth_pack"]["credits"], 50)

    def test_who_gets_growth_studio(self):
        self.assertNotIn("growth_packs", billing.FEATURES["learn"], "Learn has no Growth Studio")
        self.assertEqual({t for t in billing.TIERS if "growth_packs" in billing.FEATURES[t]},
                         {"practice", "launch", "byok_scale", "scale"})
        # Daily pack (owner, 26 Dec 2026): Scale 1 script + 1 more guide PDF + 1 reel edit; BYOK Scale its own key.
        self.assertEqual({t for t in billing.TIERS if "growth_daily" in billing.FEATURES[t]}, {"scale"})
        self.assertEqual({t for t in billing.TIERS if "pdf_daily" in billing.FEATURES[t]}, {"scale"})
        self.assertEqual({t for t in billing.TIERS if "byok_growth" in billing.FEATURES[t]}, {"byok_scale"})
        self.assertEqual({t for t in billing.TIERS if "reel_daily" in billing.FEATURES[t]}, {"byok_scale", "scale"})
        view = {p["id"]: p for p in billing.public_plans(self.c)["plans"]}
        self.assertEqual(view["scale"]["table"]["growth"], "Every day: 1 script, 1 extra guide PDF, 1 AI reel edit · 50 for ₹1,000")
        self.assertEqual(view["byok_scale"]["table"]["growth"], "Scripts and free guides on your own Gemini key · 1 AI reel edit a day")
        self.assertEqual(view["practice"]["table"]["growth"], "Buy 50 for ₹1,000")
        self.assertIsNone(view["learn"]["table"]["growth"])
        self.assertNotIn("growth_pack", view, "bought from Growth Studio, not the plans list")
        usd = billing.in_currency({**self.c, "usd_rate": 85}, "USD")
        self.assertEqual(usd["plans"]["growth_pack"]["price"], 1199)

    def test_launch_trial_is_one_month_with_reports_and_reels(self):
        p = self.c["plans"]["launch"]
        self.assertEqual((p["price_month"], p["was_month"], p["sell_month"], p["sell_year"]), (59900, 299900, True, False))
        self.assertEqual((p["guided_reports"], p["reels"]), (2, 10))
        view = {v["id"]: v for v in billing.public_plans(self.c)["plans"]}["launch"]
        self.assertEqual((view["periods"], view["once"], view["badge"]), (["month"], True, "Special launch offer"))
        self.assertEqual(view["table"]["guided"], "2 reports included")
        self.assertEqual(view["table"]["growth"], "10 Complete reels included")
        self.assertIn("guided_included", billing.FEATURES["launch"])
        self.assertNotIn("growth_daily", billing.FEATURES["launch"])
        price = billing.price_for(self.c, "launch", None, period="month")
        self.assertEqual((price.amount, price.days, price.credits), (59900, 30, 0))
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "launch", None, period="year")
        bad = {"plans": {"launch": {"sell_year": True}}}
        with self.assertRaises(billing.ConfigError) as e:
            billing.validate(bad)
        self.assertIn("launch: one month only (switch off Sell yearly)", e.exception.problems)
        with self.assertRaises(billing.ConfigError):
            billing.validate({"plans": {"launch": {"reels": -1}}})
        self.assertEqual(billing.validate({"plans": {"launch": {"reels": 30}}})["plans"]["launch"]["reels"], 30)
        usd = billing.in_currency({**self.c, "usd_rate": 85}, "USD")["plans"]["launch"]
        self.assertEqual((usd["price_month"], usd["was_month"]), (799, 3599))

    def test_monthly_scale_and_byok_scale(self):
        # Owner, 26 December 2026: bought by the month, Scale (₹2,999) gives 10 AI-Guided reports a month; BYOK Scale
        # (₹1,999) gives 2 AI-Guided reports a month. The daily pack is the same monthly and yearly.
        p = self.c["plans"]
        self.assertEqual((p["scale"]["price_month"], p["byok_scale"]["price_month"]), (299900, 199900))
        self.assertEqual(p["byok_scale"]["month_reports"], 2)
        self.assertEqual(billing.plan_features("scale", "year"), frozenset(billing.FEATURES["scale"]))
        self.assertEqual(billing.plan_features("byok_scale", "year"), frozenset(billing.FEATURES["byok_scale"]))
        self.assertEqual(billing.plan_features("scale", "admin"), frozenset(billing.FEATURES["scale"]))
        sm = billing.plan_features("scale", "month")
        self.assertTrue({"guided_included", "growth_daily", "reel_daily"} <= sm)
        bm = billing.plan_features("byok_scale", "month")
        self.assertTrue({"guided_own_key", "guided_included", "reel_daily"} <= bm)
        self.assertNotIn("growth_daily", bm, "BYOK Scale writes on its own key, not a free script of ours")
        self.assertIn("byok_growth", bm)
        self.assertNotIn("reel_daily", billing.plan_features("practice", "month"))
        self.assertIn("reel_daily", billing.ALL_FEATURES)
        self.assertEqual(billing.price_for(self.c, "scale", None, period="month").credits, 10)
        self.assertEqual(billing.price_for(self.c, "byok_scale", None, period="month").credits, 2)
        self.assertEqual(billing.price_for(self.c, "byok_scale", None, period="year").credits, 0)
        views = {v["id"]: v for v in billing.public_plans(self.c)["plans"]}
        self.assertEqual(views["scale"]["month_table"]["growth"], "Every day: 1 script, 1 extra guide PDF, 1 AI reel edit · 50 for ₹1,000")
        self.assertEqual(views["scale"]["month_table"]["guided"], "10 per month · extra ₹129 each")
        self.assertEqual(views["scale"]["table"]["growth"], "Every day: 1 script, 1 extra guide PDF, 1 AI reel edit · 50 for ₹1,000", "yearly the same")
        self.assertEqual(views["byok_scale"]["month_table"]["growth"], "Scripts and free guides on your own Gemini key · 1 AI reel edit a day")
        self.assertEqual(views["byok_scale"]["month_table"]["guided"],
                         "2 per month, or unlimited with your own AI key")
        self.assertEqual(views["byok_scale"]["table"]["guided"], "Unlimited, with your own AI key")
        self.assertNotIn("month_table", views["practice"])
        with self.assertRaises(billing.ConfigError):
            billing.validate({"plans": {"byok_scale": {"month_reports": -1}}})
        self.assertEqual(billing.validate({"plans": {"byok_scale": {"month_reports": 0}}})["plans"]["byok_scale"]
                         ["month_reports"], 0)

    def test_app_sees_only_enabled_visible_plans_in_order(self):
        self.c["plans"]["practice"]["visible"] = False
        self.c["plans"]["per_report"]["order"] = 0
        view = billing.public_plans(self.c)
        self.assertEqual([p["id"] for p in view["plans"]], ["per_report", "launch", "learn", "byok_scale", "scale"])
        scale = view["plans"][4]
        self.assertEqual(scale, {**scale, "kind": "tier", "badge": "Launch offer", "price_year": 1999900,
                                 "was_year": 2999900, "price_month": 299900, "periods": ["month", "year"]})
        self.assertEqual(scale["table"]["guided"], "10 per month · extra ₹129 each")
        self.assertEqual(view["plans"][3]["table"]["guided"], "Unlimited, with your own AI key")
        learn = view["plans"][2]
        self.assertEqual((learn["trial_days"], learn["table"]["library"], learn["table"]["pdf"]), (90, "Included", None))
        self.assertEqual([r["label"] for r in view["rows"]][0], "Full practice library")
        self.assertNotIn("print", [p["id"] for p in view["plans"]], "bought from the page, not the plans list")

    def test_rupees_use_indian_grouping(self):
        self.assertEqual([billing.rupees(v) for v in (12900, 499900, 1999900, 10000000, 12950)],
                         ["₹129", "₹4,999", "₹19,999", "₹1,00,000", "₹129.50"])


if __name__ == "__main__":
    unittest.main()
