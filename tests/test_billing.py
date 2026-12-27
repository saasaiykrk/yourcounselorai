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
        self.assertEqual(c["plans"]["scale"]["price_year"], 2399900, "new plans start at the defaults")
        self.assertNotIn("rollover", c)

    def test_the_default_plans_are_the_launch_prices(self):
        p = billing.validate({})["plans"]
        self.assertEqual([p[n]["name"] for n in billing.TIERS],
                         ["Learn", "Practice", "Launch Trial", "BYOK Scale", "Scale"])
        self.assertEqual({n: (p[n]["price_month"], p[n]["price_year"], p[n]["was_year"]) for n in billing.TIERS},
                         # Final prices (owner, 27 Dec 2026); the yearly price struck through is 12 monthly payments.
                         {"learn": (59900, 399900, 718800), "practice": (99900, 799900, 1198800),
                          "launch": (59900, 0, 0), "byok_scale": (199900, 1499900, 2398800),
                          "scale": (299900, 2399900, 3598800)})
        self.assertEqual((p["learn"]["trial_days"], p["scale"]["guided_per_month"], p["scale"]["extra_price"]),
                         (90, 10, 12900))
        self.assertEqual(p["per_report"]["prices"], {"guided": 19900, "direct": 9900}, "per report unchanged")
        self.assertEqual((p["print"]["price"], p["print"]["hours"]), (4900, 24), "single print unchanged")

    def test_what_each_plan_unlocks(self):
        self.assertEqual(billing.FEATURES["learn"], ("library",))       # credits can be bought on every plan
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
        self.assertEqual(billing.diff(a, b), {"enabled": [False, True], "plans.scale.price_year": [2399900, 2499900]})
        b["plans"]["practice"]["enabled"] = False
        self.assertEqual(billing.newly_disabled(a, b), ["practice"])


class PriceTests(unittest.TestCase):
    def setUp(self):
        self.c = billing.validate(cfg(enabled=True))

    def test_members_top_up_four_credits_at_a_time_up_to_five(self):
        # Owner, 26 Dec 2026: Scale and BYOK Scale buy 4 credits for ₹39, 1 to 5 at a time; others buy in 50s.
        p = billing.price_for(self.c, "reel_pack", None, quantity=5, member=True)
        self.assertEqual((p.amount, p.credits, p.report_type, p.quantity, p.days), (19500, 20, "growth", 5, 365))
        self.assertEqual(billing.price_for(self.c, "reel_pack", None, member=True).amount, 3900)
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "reel_pack", None, quantity=6, member=True)
        with self.assertRaises(billing.NotPurchasable) as e:
            billing.price_for(self.c, "reel_pack", None)
        self.assertIn("50s", e.exception.detail)
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "per_report", "guided", quantity=2)

    def test_prices_come_from_the_configuration(self):
        p = billing.price_for(self.c, "per_report", "guided")
        self.assertEqual((p.amount, p.credits, p.days, p.report_type), (19900, 1, None, "guided"))
        p = billing.price_for(self.c, "practice", None, period="year")
        self.assertEqual((p.amount, p.credits, p.days, p.period), (799900, 0, 365, "year"))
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

    def test_credits_in_fifties_cost_less_for_members_and_last_a_year(self):
        # Owner, 26 Dec 2026: everyone ₹500 for each 50 (100 = ₹1,000); Scale / BYOK Scale 50 = ₹449, 100 = ₹849.
        p = billing.price_for(self.c, "growth_pack", None)
        self.assertEqual((p.amount, p.credits, p.days, p.report_type, p.item), (50000, 50, 365, "growth", None))
        self.assertEqual(billing.price_for(self.c, "growth_pack", "growth", quantity=2).amount, 100000)
        self.assertEqual(billing.price_for(self.c, "growth_pack", None, quantity=3).credits, 150)
        self.assertEqual(billing.price_for(self.c, "growth_pack", None, member=True).amount, 44900)
        self.assertEqual(billing.price_for(self.c, "growth_pack", None, quantity=2, member=True).amount, 84900)
        self.assertEqual(billing.price_for(self.c, "growth_pack", None, quantity=3, member=True).amount, 84900 + 44900)
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "growth_pack", None, quantity=11)
        for bad in ({"report_type": "guided"}, {"item": "cbt"}, {"period": "month"}):
            with self.assertRaises(billing.NotPurchasable, msg=bad):
                billing.price_for(self.c, "growth_pack", bad.get("report_type"), item=bad.get("item"),
                                  period=bad.get("period"))
        self.c["plans"]["growth_pack"]["enabled"] = False
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "growth_pack", None)

    def test_growth_pack_settings_are_checked_and_old_configs_get_the_default(self):
        for bad in ({"price": -1}, {"credits": 0}, {"days": 0}, {"days": 401}, {"price_100": -1}, {"price_others": 50}):
            c = cfg()
            c["plans"]["growth_pack"].update(bad)
            with self.assertRaises(billing.ConfigError, msg=bad):
                billing.validate(c)
        old = copy.deepcopy(billing.DEFAULT_CONFIG)
        del old["plans"]["growth_pack"]
        self.assertEqual(billing.validate(old)["plans"]["growth_pack"]["credits"], 50)

    def test_the_country_chosen_at_sign_up_decides_rupees_or_dollars(self):
        # Owner, 27 Dec 2026: India → ₹, any other country → $, whatever the mobile number; no country (older
        # accounts) → the mobile number's country code; no dollar rate → everyone in ₹.
        cfg = {**self.c, "usd_rate": 50}
        self.assertEqual(billing.currency_for(cfg, "+447911123456", "IN"), "INR")
        self.assertEqual(billing.currency_for(cfg, "+919876543210", "AE"), "USD")
        self.assertEqual(billing.currency_for(cfg, "+447911123456", None), "USD")
        self.assertEqual(billing.currency_for(cfg, "+919876543210", None), "INR")
        self.assertEqual(billing.currency_for({**self.c, "usd_rate": 0}, "+447911123456", "GB"), "INR")

    def test_who_gets_growth_studio(self):
        # Credits (owner, 26 Dec 2026): Scale 4 free a day, BYOK Scale 2 (once its key is connected) and its own key
        # for scripts and guides; everyone can buy credits.
        self.assertEqual({t for t in billing.TIERS if "daily_credits" in billing.FEATURES[t]}, {"scale"})
        self.assertEqual({t for t in billing.TIERS if "byok_daily_credits" in billing.FEATURES[t]}, {"byok_scale"})
        self.assertEqual({t for t in billing.TIERS if "byok_growth" in billing.FEATURES[t]}, {"byok_scale"})
        self.assertEqual((self.c["plans"]["scale"]["daily_credits"], self.c["plans"]["byok_scale"]["daily_credits"]),
                         (4, 2))
        view = {p["id"]: p for p in billing.public_plans(self.c)["plans"]}
        self.assertEqual(view["scale"]["table"]["growth"], "4 free credits a day · buy 100 for ₹849")
        self.assertEqual(view["byok_scale"]["table"]["growth"],
                         "Scripts and free guides on your own Gemini key · 2 free credits a day · buy 100 for ₹849")
        self.assertEqual(view["practice"]["table"]["growth"], "20 free credits a month with your plan · buy 50 for ₹500")
        self.assertEqual(view["learn"]["table"]["growth"], "10 free credits a month with your plan · buy 50 for ₹500")
        self.assertEqual((view["scale"]["daily_credits"], view["byok_scale"]["daily_credits"]), (4, 2))
        self.assertNotIn("growth_pack", view, "bought from Growth Studio, not the plans list")
        usd = billing.in_currency({**self.c, "usd_rate": 85}, "USD")
        self.assertEqual((usd["plans"]["growth_pack"]["price"], usd["plans"]["growth_pack"]["price_100"],
                          usd["plans"]["growth_pack"]["price_others"]), (599, 999, 599))
        with self.assertRaises(billing.ConfigError):
            billing.validate({"plans": {"scale": {"daily_credits": -1}}})

    def test_what_each_action_uses(self):
        self.assertEqual(billing.CREDIT_COSTS, {"script": 1, "remake": 1, "guide": 1, "post_texts": 1})
        # 2 credits a minute of the uploaded video, every started minute after a 10-second grace.
        for seconds, credits in ((0, 2), (30, 2), (60, 2), (70, 2), (71, 4), (130, 4), (131, 6), (160, 6),
                                 (180, 6), (190, 6), (191, 8), (600, 20)):
            self.assertEqual(billing.video_credits(seconds), credits, seconds)

    def test_settings_saved_before_the_credits_wallet_get_the_new_packs(self):
        # The live settings of 23 Dec 2026: 50 Growth credits for ₹1,000 and a ₹39 Complete reel, Launch's 10 reels.
        old = {"enabled": True, "plans": {"growth_pack": {"price": 100000, "credits": 50, "days": 365},
                                          "reel_pack": {"price": 3900, "credits": 1, "days": 90},
                                          "launch": {"reels": 10, "guided_reports": 2},
                                          "scale": {"price_year": 1999900}}}
        c = billing.validate(billing.from_storage(old))
        self.assertEqual((c["plans"]["growth_pack"]["price"], c["plans"]["growth_pack"]["price_others"]), (44900, 50000))
        self.assertEqual((c["plans"]["reel_pack"]["credits"], c["plans"]["reel_pack"]["days"]), (4, 365))
        self.assertEqual((c["plans"]["launch"]["credits"], c["plans"]["launch"]["guided_reports"]), (4, 0))
        self.assertEqual(c["plans"]["scale"]["price_year"], 1999900, "the admin's prices are kept")
        self.assertEqual(c["credits_version"], billing.CREDITS_VERSION)
        saved = billing.validate(billing.from_storage({**c, "plans": {**c["plans"], "growth_pack": {
            **c["plans"]["growth_pack"], "price": 45900}}}))
        self.assertEqual(saved["plans"]["growth_pack"]["price"], 45900, "saved since: the admin's packs are kept")

    def test_launch_trial_is_one_month_with_four_credits_and_no_reports(self):
        self.c["plans"]["launch"]["enabled"] = True        # switched off by default (owner, 27 Dec 2026)
        p = self.c["plans"]["launch"]
        self.assertEqual((p["price_month"], p["was_month"], p["sell_month"], p["sell_year"]), (59900, 299900, True, False))
        self.assertEqual((p["guided_reports"], p["credits"]), (0, 4), "owner, 26 Dec 2026")
        view = {v["id"]: v for v in billing.public_plans(self.c)["plans"]}["launch"]
        self.assertEqual((view["periods"], view["once"], view["badge"]), (["month"], True, "Special launch offer"))
        self.assertIsNone(view["table"]["guided"], "single reports are bought")
        self.assertEqual(view["table"]["growth"], "4 credits included · buy 50 for ₹500")
        self.assertNotIn("guided_included", billing.FEATURES["launch"])
        self.assertNotIn("daily_credits", billing.FEATURES["launch"])
        price = billing.price_for(self.c, "launch", None, period="month")
        self.assertEqual((price.amount, price.days, price.credits), (59900, 30, 0))
        with self.assertRaises(billing.NotPurchasable):
            billing.price_for(self.c, "launch", None, period="year")
        bad = {"plans": {"launch": {"sell_year": True}}}
        with self.assertRaises(billing.ConfigError) as e:
            billing.validate(bad)
        self.assertIn("launch: one month only (switch off Sell yearly)", e.exception.problems)
        with self.assertRaises(billing.ConfigError):
            billing.validate({"plans": {"launch": {"credits": -1}}})
        self.assertEqual(billing.validate({"plans": {"launch": {"credits": 60}}})["plans"]["launch"]["credits"], 60)
        usd = billing.in_currency({**self.c, "usd_rate": 85}, "USD")["plans"]["launch"]
        self.assertEqual((usd["price_month"], usd["was_month"]), (799, 3599))

    def test_monthly_scale_and_byok_scale(self):
        # Owner, 26 December 2026: bought by the month, Scale (₹2,999) gives 10 AI-Guided reports a month; BYOK Scale
        # (₹1,999) gives 2 AI-Guided reports a month. Daily credits are the same monthly and yearly.
        p = self.c["plans"]
        self.assertEqual((p["scale"]["price_month"], p["byok_scale"]["price_month"]), (299900, 199900))
        self.assertEqual(p["byok_scale"]["month_reports"], 2)
        self.assertEqual(billing.plan_features("scale", "year"), frozenset(billing.FEATURES["scale"]))
        self.assertEqual(billing.plan_features("byok_scale", "year"), frozenset(billing.FEATURES["byok_scale"]))
        self.assertEqual(billing.plan_features("scale", "admin"), frozenset(billing.FEATURES["scale"]))
        sm = billing.plan_features("scale", "month")
        self.assertTrue({"guided_included", "daily_credits"} <= sm)
        bm = billing.plan_features("byok_scale", "month")
        self.assertTrue({"guided_own_key", "guided_included", "byok_daily_credits"} <= bm)
        self.assertNotIn("daily_credits", bm, "BYOK Scale writes on its own key; its own daily credits")
        self.assertIn("byok_growth", bm)
        self.assertNotIn("daily_credits", billing.plan_features("practice", "month"))
        self.assertEqual(billing.price_for(self.c, "scale", None, period="month").credits, 10)
        self.assertEqual(billing.price_for(self.c, "byok_scale", None, period="month").credits, 2)
        self.assertEqual(billing.price_for(self.c, "byok_scale", None, period="year").credits, 0)
        views = {v["id"]: v for v in billing.public_plans(self.c)["plans"]}
        self.assertEqual(views["scale"]["month_table"]["growth"], "4 free credits a day · buy 100 for ₹849")
        self.assertEqual(views["scale"]["month_table"]["guided"], "10 per month · extra ₹129 each")
        self.assertEqual(views["scale"]["table"]["growth"], "4 free credits a day · buy 100 for ₹849", "yearly the same")
        self.assertEqual(views["byok_scale"]["month_table"]["growth"],
                         "Scripts and free guides on your own Gemini key · 2 free credits a day · buy 100 for ₹849")
        self.assertEqual(views["byok_scale"]["month_table"]["guided"],
                         "2 per month, or unlimited with your own AI key")
        self.assertEqual(views["byok_scale"]["table"]["guided"], "Unlimited, with your own AI key")
        self.assertNotIn("month_table", views["practice"])
        with self.assertRaises(billing.ConfigError):
            billing.validate({"plans": {"byok_scale": {"month_reports": -1}}})
        self.assertEqual(billing.validate({"plans": {"byok_scale": {"month_reports": 0}}})["plans"]["byok_scale"]
                         ["month_reports"], 0)

    def test_app_sees_only_enabled_visible_plans_in_order(self):
        self.c["plans"]["launch"]["enabled"] = True        # switched off by default (owner, 27 Dec 2026)
        self.c["plans"]["practice"]["visible"] = False
        self.c["plans"]["per_report"]["order"] = 0
        view = billing.public_plans(self.c)
        self.assertEqual([p["id"] for p in view["plans"]], ["per_report", "launch", "learn", "byok_scale", "scale"])
        scale = view["plans"][4]
        self.assertEqual(scale, {**scale, "kind": "tier", "badge": "Launch offer", "price_year": 2399900,
                                 "was_year": 3598800, "price_month": 299900, "periods": ["month", "year"]})
        self.assertEqual(scale["table"]["guided"], "10 per month · extra ₹129 each")
        self.assertEqual(view["plans"][3]["table"]["guided"], "Unlimited, with your own AI key")
        learn = view["plans"][2]
        self.assertEqual((learn["trial_days"], learn["table"]["library"], learn["table"]["pdf"]), (90, "Included", None))
        # Owner, 27 Dec 2026: Growth Studio first, AI-Guided Case Taking last.
        self.assertEqual([r["key"] for r in view["rows"]], ["growth", "booking", "appointments", "pdf", "library",
                                                            "guided"])
        self.assertNotIn("print", [p["id"] for p in view["plans"]], "bought from the page, not the plans list")

    def test_rupees_use_indian_grouping(self):
        self.assertEqual([billing.rupees(v) for v in (12900, 499900, 1999900, 10000000, 12950)],
                         ["₹129", "₹4,999", "₹19,999", "₹1,00,000", "₹129.50"])


if __name__ == "__main__":
    unittest.main()
