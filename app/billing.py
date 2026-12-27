"""
Pricing plans and report entitlements: the rules, with no web or database code.

  * The admin edits one configuration (the plans, currency, and how long a month and a year last). It is
    validated here and stored as a new version (db: pricing_config); the app reads it on every visit,
    so prices change without an app release.
  * Money is in minor units (paise for INR). The app never sends an amount: the server prices each
    order from the current configuration.
  * Pricing is OFF by default. While it is off, reports are generated exactly as before, free.
  * When it is on, each clinician's plan decides what they can use (FEATURES): Learn (the library;
    free for the first months), Practice (+ PDF downloads, booking page, appointments), BYOK Scale
    (+ unlimited AI-Guided Case Taking with their own Gemini key) and Scale (+ AI-Guided reports
    every month, extra ones at Scale's price). Plans are prepaid by the month or the year.
  * A report needs a credit: Scale's monthly allowance or an extra (AI-Guided only), a per-report
    purchase of that type, or an admin grant. BYOK Scale's own-key reports use no credit and never
    fall back to the platform key. A quick (direct) consult is always bought per report.
  * Outside India: a clinician whose registered mobile number is not +91 pays in US dollars, every price
    converted from ₹ at the admin's rate (usd_rate, ₹ per $1) and rounded up to the next $x.99. A rate of 0
    (the default) keeps everyone on ₹.
  * Bought by the month (owner, 26 December 2026), BYOK Scale also gets a few AI-Guided reports a month
    (byok_scale.month_reports, 2 by default; MONTH_FEATURES). Bought by the year (or given by an admin), as below.
  * Credits (owner, 26 December 2026): one wallet for all of Growth Studio. An AI script, a free-guide PDF, a
    remake, a new guide version and "Write these with AI" use 1 credit each (CREDIT_COSTS); an AI video edit 2
    credits a minute of the uploaded video (video_credits). Scale gets 4 free credits a day and BYOK Scale 2, once
    its own key is connected (India time, no carry-over: "daily" entitlements, used first). Anyone can buy:
    Learn, Practice, Launch and no plan in blocks of 50 ("growth_pack": price_others each); Scale and BYOK Scale
    at member prices (50 for price, 100 for price_100) and in top-ups of 4 ("reel_pack", 1 to 5 at a time).
    Bought credits last 365 days. Launch Trial: its credits once (40 by default).
  * A single print ("print") unlocks Print / Save as PDF for one education page for a few hours
    (24 by default). It is bought from that page, not from the plans list, and gives no credits.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass

PLANS = ("per_report", "learn", "practice", "byok_scale", "scale", "print", "growth_pack", "reel_pack", "launch")
TIERS = ("learn", "practice", "launch", "byok_scale", "scale")          # bought by the month or the year (in rank order)
LISTED_PLANS = ("per_report", "launch", "learn", "practice", "byok_scale", "scale")   # the app's plans screen (ties in
#                                                                                     "order" keep this order)
ONCE_PLANS = ("launch",)       # once per account: hidden from someone who has had it, and refused if bought again
RETIRED_PLANS = ("sub_30", "sub_50", "byok")                   # kept in old orders; never sold again
PERIODS = ("month", "year")
MAX_PRINT_HOURS = 24 * 7
REPORT_TYPES = ("guided", "direct")
CREDIT_TYPES = REPORT_TYPES + ("growth", "reel")   # what a credit can pay for ("reel": before 26 Dec 2026 only)
# What each Growth Studio action uses (owner, 26 December 2026). Fixed in code: the admin edits packs and prices.
CREDIT_COSTS = {"script": 1, "remake": 1, "guide": 1, "post_texts": 1}
VIDEO_CREDITS_PER_MINUTE = 2
VIDEO_GRACE_SECONDS = 10         # a 1:10 video is charged as 1 minute
# Free Growth credits with every payment of the plan (owner, 27 Dec 2026): "recharge_credits" a month, so a yearly
# payment gives 12 times as many. They start at once and end with the period paid for.
RECHARGE_PLANS = ("learn", "practice")
MEMBER_PLANS = ("scale", "byok_scale")      # member prices, daily credits and top-ups of 4
MAX_TOPUPS = 5                   # top-ups of 4 bought together
MAX_BLOCKS = 10                  # blocks of 50 bought together (500 credits)


def video_minutes(seconds: float) -> int:
    """The minutes an AI video edit is charged for: every started minute, after a 10-second grace."""
    return max(1, math.ceil((max(0.0, float(seconds)) - VIDEO_GRACE_SECONDS) / 60))


def video_credits(seconds: float) -> int:
    return VIDEO_CREDITS_PER_MINUTE * video_minutes(seconds)
CURRENCIES = ("INR",)
MAX_PRICE = 10_000_000        # ₹1,00,000 in paise: a typo guard, not a business limit
MAX_REPORTS = 10_000
MAX_DAYS = 400
USD_RATE_RANGE = (10, 1000)   # ₹ per $1 the admin may set (0 = no dollar prices)
TEXT_LIMITS = {"name": 60, "description": 400, "feature": 120, "instructions": 1000, "badge": 30}

# What each plan unlocks. Fixed in code (the admin edits names, prices and periods, not what a plan is).
FEATURES = {
    "learn": ("library",),
    "practice": ("library", "pdf", "booking", "appointments"),
    # Credits (owner, 26 December 2026): "daily_credits" (Scale) and "byok_daily_credits" (BYOK Scale, once its own key
    # is connected) = the plan's free credits a day (India time, no carry-over). "byok_growth": scripts and free guides on their own Gemini key with
    # no credits, up to BYOK_DAILY_CAP a day. Everyone can buy credits; members (MEMBER_PLANS) at member prices.
    "byok_scale": ("library", "pdf", "booking", "appointments", "guided_own_key", "byok_growth", "byok_daily_credits"),
    "scale": ("library", "pdf", "booking", "appointments", "guided_included", "daily_credits"),
    # Launch Trial: Practice for one month, plus a few AI-Guided reports and its credits (owner, Dec 2026).
    "launch": ("library", "pdf", "booking", "appointments"),        # owner, 26 Dec 2026: no reports included
}
# Bought by the month (owner, 26 December 2026), BYOK Scale also gets its monthly AI-Guided reports on our key.
# "reel_daily" = one AI Reel Studio edit a day, India time, no carry-over (db: reel_daily_use).
MONTH_FEATURES = {
    "scale": FEATURES["scale"],
    "byok_scale": FEATURES["byok_scale"] + ("guided_included",),
}
BYOK_DAILY_CAP = 30           # own-key scripts and free guides a day on BYOK Scale: a quiet safety cap (db: byok_day_use)
# A webinar demo (app/demo.py): its demo booking page and the calendar. Growth Studio comes from its credits.
DEMO_FEATURES = frozenset({"booking", "appointments"})
ALL_FEATURES = frozenset(f for fs in (*FEATURES.values(), *MONTH_FEATURES.values()) for f in fs)


def plan_features(plan: str, period: str | None) -> frozenset:
    """What a running plan unlocks: by the month, Scale and BYOK Scale differ (MONTH_FEATURES)."""
    return frozenset(MONTH_FEATURES[plan] if period == "month" and plan in MONTH_FEATURES else FEATURES[plan])
# The order on the Plans screen (owner, 27 Dec 2026): Growth Studio first, AI-Guided Case Taking last.
FEATURE_ROWS = (("growth", "Growth Studio (reel scripts and free guides)"),
                ("booking", "Your booking page with your name and number"), ("appointments", "Appointments in the app"),
                ("pdf", "PDF downloads with your name"), ("library", "Full practice library"),
                ("guided", "AI-Guided Case Taking"))


def _tier(order: int, name: str, price_month: int, price_year: int, was_year: int = 0, **extra) -> dict:
    return {"enabled": True, "visible": True, "order": order, "name": name, "badge": "Launch offer",
            "description": "", "features": [], "sell_month": True, "sell_year": True,
            "price_month": price_month, "price_year": price_year, "was_month": 0, "was_year": was_year} | extra


DEFAULT_CONFIG: dict = {
    "enabled": False,
    "currency": "INR",
    "payment_method": "razorpay",
    "renewal": "immediate",      # a renewal of the same plan starts when the current period ends
    "month_days": 30,            # how long "a month" and "a year" of a plan last
    "year_days": 365,
    # ₹ per $1 for clinicians outside India; 0 = everyone pays in ₹. Owner, 27 Dec 2026: 50 (set in the web admin;
    # about double the ₹ price at ₹100 a dollar: ₹599 → $11.99).
    "usd_rate": 0,
    "plans": {
        "per_report": {"enabled": True, "visible": True, "order": 5,
                       "name": "Pay per report",
                       "description": "Buy a single report when you need one.",
                       "features": ["No subscription", "Credit never expires"],
                       "prices": {"guided": 19900, "direct": 9900}},
        # Final prices (owner, 27 December 2026): a yearly plan costs about 7 to 8 months; the yearly price struck
        # through is 12 monthly payments.
        "learn": _tier(1, "Learn", 59900, 399900, 718800, trial_days=90, recharge_credits=10),
        "practice": _tier(2, "Practice", 99900, 799900, 1198800, recharge_credits=20),
        "byok_scale": _tier(3, "BYOK Scale", 199900, 1499900, 2398800, month_reports=2, daily_credits=2,
                            instructions="Create a Google Gemini key at aistudio.google.com → Get API key, then paste it here. "
                                         "Make a separate key just for YourCounselor and set a monthly spend limit "
                                         "on it. Your key is checked, stored encrypted and never shown again."),
        "scale": _tier(4, "Scale", 299900, 2399900, 3598800, guided_per_month=10, extra_price=12900, daily_credits=4),
        # One month at ₹599 (was ₹2,999), once per account (owner, 26 December 2026): 4 Growth Studio credits and no
        # AI-Guided reports (single reports can be bought). The admin can change both. Switched off (owner, 27 Dec
        # 2026: the other plans are offer enough).
        "launch": {**_tier(1, "Launch Trial", 59900, 0, badge="Special launch offer", enabled=False,
                           description="One month of YourCounselor at a launch price. Once per account.",
                           sell_year=False, was_month=299900), "guided_reports": 0, "credits": 4},
        "print": {"enabled": True, "visible": True, "order": 6,
                  "name": "Print one page",
                  "description": "Print or save this page as a PDF as often as you need for 24 hours.",
                  "features": ["One page", "Print and save as PDF", "24 hours"],
                  "price": 4900, "hours": 24},
        # Credits in blocks of 50: members (Scale, BYOK Scale) 50 for `price`, 100 for `price_100`; everyone else
        # `price_others` for each 50.
        "growth_pack": {"enabled": True, "visible": True, "order": 7,
                        "name": "Credits",
                        "description": "Script 1 credit · Guide PDF 1 · AI video edit 2 a minute · Remakes 1.",
                        "features": ["Valid for 12 months"],
                        "price": 44900, "price_100": 84900, "price_others": 50000, "credits": 50, "days": 365},
        # Members' top-up: 4 credits (a script, its free guide and a 1-minute video), 1 to 5 at a time.
        "reel_pack": {"enabled": True, "visible": True, "order": 8,
                      "name": "Credits top-up",
                      "description": "4 credits: a script, its free guide and a 1-minute AI video edit.",
                      "features": ["Scale and BYOK Scale", "Valid for 12 months"],
                      "price": 3900, "credits": 4, "days": 365},
    },
}


def upgrade(cfg: dict) -> dict:
    """A configuration saved before the Learn/Practice/Scale plans: the retired plans and settings are
    dropped (their old orders and grants stay in the database), everything else is kept."""
    if not isinstance(cfg, dict):
        return cfg
    out = {k: v for k, v in cfg.items() if k not in ("rollover", "credits_version")}
    if isinstance(out.get("plans"), dict):
        out["plans"] = {k: v for k, v in out["plans"].items() if k not in RETIRED_PLANS}
    return out


CREDITS_VERSION = 2       # stored with every configuration saved since the credits wallet


def from_storage(cfg: dict) -> dict:
    """A stored configuration, before validate(). Saved before one credits wallet (owner, 26 December 2026), its packs
    meant something else (50 Growth credits for ₹1,000; one Complete reel for ₹39): they start from the new defaults,
    and the Launch Trial gives 4 credits and no reports (owner, 26 December 2026). The admin's other settings and
    prices are kept."""
    if not isinstance(cfg, dict) or cfg.get("credits_version") == CREDITS_VERSION or not isinstance(cfg.get("plans"), dict):
        return cfg
    plans = {k: v for k, v in cfg["plans"].items() if k not in ("growth_pack", "reel_pack")}
    if isinstance(plans.get("launch"), dict):
        plans["launch"] = {**{k: v for k, v in plans["launch"].items() if k != "reels"}, "guided_reports": 0, "credits": 4}
    return {**cfg, "plans": plans}


def allowance_windows(days: int) -> int:
    """Scale's reports come per month: a year is 12 allowances, a month one."""
    return max(1, round(days / 30))


class ConfigError(ValueError):
    """A configuration the admin may not save; .problems lists every reason."""
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


MIN_CHARGE = 100              # Razorpay's smallest payment: ₹1


def _money(problems: list, where: str, v) -> None:
    if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > MAX_PRICE or 0 < v < MIN_CHARGE:
        problems.append(f"{where}: 0 (free) or a whole number of paise from {MIN_CHARGE} to {MAX_PRICE}")


def _positive(problems: list, where: str, v, top: int) -> None:
    if not isinstance(v, int) or isinstance(v, bool) or v < 1 or v > top:
        problems.append(f"{where}: a whole number from 1 to {top}")


def _text(problems: list, where: str, v, limit: int, required: bool = True) -> None:
    if not isinstance(v, str) or (required and not v.strip()) or len(v) > limit:
        problems.append(f"{where}: {'required, ' if required else ''}at most {limit} characters")


# The default before Gemini keys (26 Dec 2026). Settings saved with it get the new default text.
OLD_BYOK_INSTRUCTIONS = ("Create a key at console.anthropic.com → API keys, then paste it here. Your key is checked, "
                         "stored encrypted and never shown again.")


def validate(cfg: dict) -> dict:
    """Returns the normalised configuration, or raises ConfigError listing every problem."""
    problems: list[str] = []
    if not isinstance(cfg, dict):
        raise ConfigError(["configuration must be an object"])
    cfg = upgrade(cfg)
    out = copy.deepcopy(DEFAULT_CONFIG)
    unknown = set(cfg) - set(out)
    if unknown:
        problems.append("unknown settings: " + ", ".join(sorted(unknown)))
    if "enabled" in cfg and not isinstance(cfg["enabled"], bool):
        problems.append("enabled: true or false")
    if cfg.get("currency", "INR") not in CURRENCIES:
        problems.append("currency: INR")
    if cfg.get("payment_method", "razorpay") != "razorpay":
        problems.append("payment_method: razorpay")
    if cfg.get("renewal", "immediate") not in ("immediate",):
        problems.append("renewal: immediate")
    for k in ("month_days", "year_days"):
        if k in cfg:
            _positive(problems, k, cfg[k], MAX_DAYS)
    if "usd_rate" in cfg:
        r = cfg["usd_rate"]
        if isinstance(r, bool) or not isinstance(r, (int, float)) or (r != 0 and not
                                                                      USD_RATE_RANGE[0] <= r <= USD_RATE_RANGE[1]):
            problems.append(f"usd_rate: 0 (no dollar prices) or ₹ per $1 from {USD_RATE_RANGE[0]} to "
                            f"{USD_RATE_RANGE[1]}")
    plans = cfg.get("plans", {})
    if not isinstance(plans, dict) or set(plans) - set(PLANS):
        problems.append("plans: only " + ", ".join(PLANS))
        plans = {}
    for name in PLANS:
        p = plans.get(name, {})
        if not isinstance(p, dict):
            problems.append(f"{name}: must be an object")
            continue
        base = out["plans"][name]
        extra = set(p) - set(base)
        if extra:
            problems.append(f"{name}: unknown settings " + ", ".join(sorted(extra)))
        merged = {**base, **{k: v for k, v in p.items() if k in base}}
        for flag in ("enabled", "visible") + (("sell_month", "sell_year") if name in TIERS else ()):
            if not isinstance(merged[flag], bool):
                problems.append(f"{name}.{flag}: true or false")
        _positive(problems, f"{name}.order", merged["order"], 99)
        _text(problems, f"{name}.name", merged["name"], TEXT_LIMITS["name"])
        _text(problems, f"{name}.description", merged["description"], TEXT_LIMITS["description"], required=False)
        if not isinstance(merged["features"], list) or len(merged["features"]) > 8:
            problems.append(f"{name}.features: at most 8")
        else:
            for i, f in enumerate(merged["features"]):
                _text(problems, f"{name}.features[{i}]", f, TEXT_LIMITS["feature"])
        if name == "per_report":
            prices = merged["prices"]
            if not isinstance(prices, dict) or set(prices) != set(REPORT_TYPES):
                problems.append("per_report.prices: guided and direct")
            else:
                for t in REPORT_TYPES:
                    _money(problems, f"per_report.prices.{t}", prices[t])
        elif name == "print":
            _money(problems, "print.price", merged["price"])
            _positive(problems, "print.hours", merged["hours"], MAX_PRINT_HOURS)
        elif name in ("growth_pack", "reel_pack"):
            _money(problems, f"{name}.price", merged["price"])
            for k in ("price_100", "price_others"):
                if k in merged:
                    _money(problems, f"{name}.{k}", merged[k])
            _positive(problems, f"{name}.credits", merged["credits"], MAX_REPORTS)
            _positive(problems, f"{name}.days", merged["days"], MAX_DAYS)
        else:
            _text(problems, f"{name}.badge", merged["badge"], TEXT_LIMITS["badge"], required=False)
            for k in ("price_month", "price_year", "was_month", "was_year"):
                _money(problems, f"{name}.{k}", merged[k])
            for per in PERIODS:
                was, price = merged[f"was_{per}"], merged[f"price_{per}"]
                if isinstance(was, int) and isinstance(price, int) and was and was <= price:
                    problems.append(f"{name}.was_{per}: the old price must be more than the price (or 0 for none)")
            if merged["enabled"] and merged["sell_month"] is False and merged["sell_year"] is False:
                problems.append(f"{name}: sell it by the month or the year (or switch the plan off)")
            if name == "learn":
                if not isinstance(merged["trial_days"], int) or isinstance(merged["trial_days"], bool) \
                        or not 0 <= merged["trial_days"] <= MAX_DAYS:
                    problems.append(f"learn.trial_days: a whole number from 0 (no free months) to {MAX_DAYS}")
            elif name == "scale":
                _positive(problems, "scale.guided_per_month", merged["guided_per_month"], MAX_REPORTS)
                _money(problems, "scale.extra_price", merged["extra_price"])
            elif name == "launch":
                if merged["sell_year"]:
                    problems.append("launch: one month only (switch off Sell yearly)")
                for k in ("guided_reports", "credits"):
                    v = merged[k]
                    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= MAX_REPORTS:
                        problems.append(f"launch.{k}: a whole number from 0 to {MAX_REPORTS}")
            elif name == "byok_scale":
                if merged["instructions"] == OLD_BYOK_INSTRUCTIONS:     # the old default, never an admin's own text
                    merged["instructions"] = DEFAULT_CONFIG["plans"]["byok_scale"]["instructions"]
                v = merged["month_reports"]
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= MAX_REPORTS:
                    problems.append(f"byok_scale.month_reports: a whole number from 0 to {MAX_REPORTS}")
                _text(problems, "byok_scale.instructions", merged["instructions"], TEXT_LIMITS["instructions"],
                      required=False)
            if name in RECHARGE_PLANS:
                v = merged["recharge_credits"]
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= MAX_REPORTS:
                    problems.append(f"{name}.recharge_credits: a whole number from 0 to {MAX_REPORTS}")
            if name in MEMBER_PLANS:
                v = merged["daily_credits"]
                if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 100:
                    problems.append(f"{name}.daily_credits: a whole number from 0 to 100")
        out["plans"][name] = merged
    for k in ("enabled", "currency", "payment_method", "renewal", "month_days", "year_days", "usd_rate"):
        if k in cfg:
            out[k] = cfg[k]
    if out["enabled"] and not any(out["plans"][n]["enabled"] for n in PLANS):
        problems.append("pricing is on but every plan is off: switch one plan on, or pricing off")
    if problems:
        raise ConfigError(problems)
    out["credits_version"] = CREDITS_VERSION
    return out


def diff(old: dict, new: dict, prefix: str = "") -> dict:
    """{"plans.sub_30.price": [old, new], ...} — what an admin changed, for the audit log."""
    out = {}
    for k in sorted(set(old) | set(new)):
        a, b, path = old.get(k), new.get(k), f"{prefix}{k}"
        if isinstance(a, dict) and isinstance(b, dict):
            out.update(diff(a, b, path + "."))
        elif a != b:
            out[path] = [a, b]
    return out


def newly_disabled(old: dict, new: dict) -> list[str]:
    """Plans switched off (or pricing switched off) by this change."""
    return [n for n in PLANS if old["plans"][n]["enabled"] and not new["plans"][n]["enabled"]]


# --- what the app sees ---------------------------------------------------------------
def rupees(paise: int) -> str:
    """₹12,999 style (Indian digit grouping), whole rupees unless there are paise."""
    r, p = divmod(int(paise), 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join(([head] if head else []) + groups) + "," + tail
    return f"₹{s}" + (f".{p:02d}" if p else "")


def money(amount: int, currency: str) -> str:
    """₹12,999 or $11.99 (whole units unless there are paise / cents)."""
    if currency == "USD":
        d, c = divmod(int(amount), 100)
        return f"${d:,}" + (f".{c:02d}" if c else "")
    return rupees(amount)


# --- dollar prices outside India ------------------------------------------------------------
def usd_price(paise: int, rate: float) -> int:
    """A ₹ price in US cents at `rate` rupees per dollar, rounded up to the next $x.99 (₹999 at 85: $11.99).
    Free stays free."""
    if not paise:
        return 0
    return math.ceil(paise / 100 / rate) * 100 - 1


def currency_for(cfg: dict, mobile: str | None, country: str | None = None) -> str:
    """Dollars for a clinician outside India, once the admin has set a rate. The country chosen at sign-up decides
    (owner, 27 Dec 2026); accounts without one go by the mobile number's country code."""
    if not cfg.get("usd_rate"):
        return cfg["currency"]
    if country:
        return cfg["currency"] if country == "IN" else "USD"
    if mobile and not mobile.startswith("+91"):
        return "USD"
    return cfg["currency"]


def in_currency(cfg: dict, currency: str) -> dict:
    """The configuration with every price in `currency` (the stored one is not changed). A struck-through
    price that would not stay above the converted price is dropped."""
    if currency == cfg["currency"]:
        return cfg
    rate = cfg["usd_rate"]
    out = copy.deepcopy(cfg)
    out["currency"] = currency
    for name, p in out["plans"].items():
        if name == "per_report":
            p["prices"] = {t: usd_price(v, rate) for t, v in p["prices"].items()}
        elif name in ("print", "growth_pack", "reel_pack"):
            for k in ("price", "price_100", "price_others"):
                if k in p:
                    p[k] = usd_price(p[k], rate)
        elif name in TIERS:
            for per in PERIODS:
                p[f"price_{per}"] = usd_price(p[f"price_{per}"], rate)
                was = usd_price(p[f"was_{per}"], rate)
                p[f"was_{per}"] = was if was > p[f"price_{per}"] else 0
            if "extra_price" in p:
                p["extra_price"] = usd_price(p["extra_price"], rate)
    return out


def feature_text(cfg: dict, plan: str, key: str, period: str | None = None) -> str | None:
    """One cell of the plans table: what this plan gives for this row, or None for "Not included". `period`
    "month": what Scale and BYOK Scale give when bought by the month."""
    have = plan_features(plan, period)
    if plan == "launch" and key == "guided":
        n = cfg["plans"]["launch"]["guided_reports"]
        return f"{n} report{'s' if n != 1 else ''} included" if n else None
    if key == "growth":
        g = cfg["plans"]["growth_pack"]
        if plan in MEMBER_PLANS:
            n = cfg["plans"][plan]["daily_credits"]
            daily = f"{n} free credit{'s' if n != 1 else ''} a day" if n else ""
            buy = (f"buy 100 for {money(g['price_100'], cfg['currency'])}" if g["enabled"] else "")
            if "byok_growth" in have:
                parts = ["Scripts and free guides on your own Gemini key", daily, buy]
            else:
                parts = [daily, buy]
            text = " · ".join(p for p in parts if p)
            return text[:1].upper() + text[1:] if text else None
        n = cfg["plans"]["launch"]["credits"] if plan == "launch" else 0
        r = cfg["plans"][plan]["recharge_credits"] if plan in RECHARGE_PLANS else 0
        buy = f"buy 50 for {money(g['price_others'], cfg['currency'])}" if g["enabled"] else ""
        text = " · ".join(p for p in (f"{n} credits included" if n else "",
                                      f"{r} free credits a month with your plan" if r else "", buy) if p)
        return text[:1].upper() + text[1:] if text else None
    if key != "guided":
        return "Included" if key in have else None
    if "guided_own_key" in have and "guided_included" in have:
        n = cfg["plans"]["byok_scale"]["month_reports"]
        return (f"{n} per month, or unlimited with your own AI key" if n else "Unlimited, with your own AI key")
    if "guided_own_key" in have:
        return "Unlimited, with your own AI key"
    if "guided_included" in have:
        p = cfg["plans"]["scale"]
        return f"{p['guided_per_month']} per month · extra {money(p['extra_price'], cfg['currency'])} each"
    return None


def public_plans(cfg: dict) -> dict:
    """Enabled, visible plans in display order, and the comparison table. Prices in minor units."""
    plans = []
    for name in sorted(LISTED_PLANS, key=lambda n: cfg["plans"][n]["order"]):
        p = cfg["plans"][name]
        if not (p["enabled"] and p["visible"]):
            continue
        row = {"id": name, "kind": "per_report" if name == "per_report" else "tier", "name": p["name"],
               "description": p["description"], "features": list(p["features"]), "order": p["order"]}
        if name == "per_report":
            row["prices"] = dict(p["prices"])
        else:
            row.update(badge=p["badge"], includes=list(FEATURES[name]),
                       periods=[per for per in PERIODS if p[f"sell_{per}"]],
                       **{k: p[k] for k in ("price_month", "price_year", "was_month", "was_year")},
                       table={k: feature_text(cfg, name, k) for k, _ in FEATURE_ROWS})
            if name == "learn":
                row["trial_days"] = p["trial_days"]
            if name == "scale":
                row.update(guided_per_month=p["guided_per_month"], extra_price=p["extra_price"])
            if name == "byok_scale":
                row.update(instructions=p["instructions"], month_reports=p["month_reports"])
            if name in MONTH_FEATURES:            # what it gives when bought by the month
                row.update(month_includes=sorted(plan_features(name, "month")),
                           month_table={k: feature_text(cfg, name, k, "month") for k, _ in FEATURE_ROWS})
            if name == "launch":
                row.update(guided_reports=p["guided_reports"], credits=p["credits"], once=True)
            if name in MEMBER_PLANS:
                row["daily_credits"] = p["daily_credits"]
            if name in RECHARGE_PLANS:
                row["recharge_credits"] = p["recharge_credits"]
        plans.append(row)
    return {"enabled": cfg["enabled"], "currency": cfg["currency"], "plans": plans,
            "rows": [{"key": k, "label": label} for k, label in FEATURE_ROWS],
            "month_days": cfg["month_days"], "year_days": cfg["year_days"]}


@dataclass(frozen=True)
class Price:
    plan: str
    report_type: str | None
    amount: int
    currency: str
    credits: int                 # credits granted on payment (Scale: every month's reports together)
    days: int | None             # validity; None = no expiry
    item: str | None = None      # single print: the education page (slug)
    period: str | None = None    # a plan: month · year
    quantity: int = 1            # top-ups of 4, or blocks of 50, bought together


class NotPurchasable(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


MAX_QUANTITY = 50


def price_for(cfg: dict, plan: str, report_type: str | None, item: str | None = None,
              period: str | None = None, quantity: int = 1, member: bool = False) -> Price:
    """What a new order costs and grants, from the current configuration only. "scale_extra" is one
    more AI-Guided report for someone on Scale (the caller checks they are). `member`: on Scale or BYOK Scale now
    (member prices and top-ups)."""
    if not cfg["enabled"]:
        raise NotPurchasable("pricing is switched off")
    if plan == "scale_extra":
        p = cfg["plans"]["scale"]
        if not p["enabled"]:
            raise NotPurchasable("this plan is not available")
        if report_type not in (None, "guided") or item is not None or period is not None:
            raise NotPurchasable("an extra report is one AI-Guided report")
        return Price(plan, "guided", p["extra_price"], cfg["currency"], 1, None)
    if plan not in PLANS:
        raise NotPurchasable("unknown plan")
    p = cfg["plans"][plan]
    if not p["enabled"]:
        raise NotPurchasable("this plan is not available")
    if plan in TIERS:
        if report_type is not None or item is not None:
            raise NotPurchasable("a plan is bought by the month or the year")
        if period not in PERIODS or not p[f"sell_{period}"]:
            raise NotPurchasable("choose monthly or yearly")
        days = cfg[f"{period}_days"]
        credits = (p["guided_per_month"] * allowance_windows(days) if plan == "scale" else
                   p["month_reports"] if plan == "byok_scale" and period == "month" else 0)
        return Price(plan, None, p[f"price_{period}"], cfg["currency"], credits, days, period=period)
    if period is not None:
        raise NotPurchasable("only a plan has a period")
    if plan == "print":
        if report_type is not None or not item:
            raise NotPurchasable("choose the page to print")
        return Price(plan, None, p["price"], cfg["currency"], 0, None, item)
    if plan == "growth_pack":
        if report_type not in (None, "growth") or item is not None:
            raise NotPurchasable("credits are bought as credits")
        if not 1 <= quantity <= MAX_BLOCKS:
            raise NotPurchasable(f"buy between {p['credits']} and {p['credits'] * MAX_BLOCKS} credits at a time")
        return Price(plan, "growth", block_price(cfg, quantity, member), cfg["currency"], p["credits"] * quantity,
                     p["days"], quantity=quantity)
    if plan == "reel_pack":
        if report_type not in (None, "growth") or item is not None:
            raise NotPurchasable("credits are bought as credits")
        if not member:
            raise NotPurchasable("top-ups are part of Scale and BYOK Scale: buy credits in 50s")
        if not 1 <= quantity <= MAX_TOPUPS:
            raise NotPurchasable(f"buy between 1 and {MAX_TOPUPS} top-ups at a time")
        return Price(plan, "growth", p["price"] * quantity, cfg["currency"], p["credits"] * quantity, p["days"],
                     quantity=quantity)
    if quantity != 1:
        raise NotPurchasable("only credits can be bought in a quantity")
    if item is not None:
        raise NotPurchasable("a page is only for a single print")
    if report_type not in REPORT_TYPES:
        raise NotPurchasable("choose guided or direct")
    return Price(plan, report_type, p["prices"][report_type], cfg["currency"], 1, None)


def block_price(cfg: dict, blocks: int, member: bool) -> int:
    """`blocks` of 50 credits: members pay the 100-pack price for each pair and the 50 price for one left over;
    everyone else `price_others` for each block."""
    g = cfg["plans"]["growth_pack"]
    if member:
        return (blocks // 2) * g["price_100"] + (blocks % 2) * g["price"]
    return blocks * g["price_others"]


class NoCredit(Exception):
    """No usable credit for this report type."""


class AlreadyCharged(Exception):
    """This request was already generated and charged: it is not generated or charged again."""


class InProgress(Exception):
    """The same request is being generated right now."""
