"""
Growth Studio, step 1: the Brand Kit (growth-studio-kit/phase-1/P1-01-brand-kit.md).

The counsellor's own identity, typed once and used by every later generator (scripts, handouts, lead page, Google
drafts). Everything here is entered by the counsellor; nothing is ever filled in by AI (qualification, registration
number and offer above all). Saving may be partial (the wizard saves page by page); `missing()` says what is still
needed, and `require complete` gates every other Growth Studio feature.

Pure functions only (no database, no web framework), so they are tested with the standard library.
"""
from __future__ import annotations

import re
from collections.abc import Callable

# The specialty list from growth-studio-kit/data/specialties.json (names only; the topic banks that hang off them
# come with the topic-bank step).
SPECIALTIES: dict[str, str] = {
    "clinical": "Clinical psychology",
    "counselling": "Counselling psychology",
    "child_adolescent": "Child & adolescent",
    "relationship": "Relationship & couples",
    "career": "Career counselling",
    "school": "School counselling",
    "workplace": "Workplace & corporate (EAP)",
    "addiction": "Addiction & recovery",
}
from .crisis import COUNTRIES  # noqa: E402  (crisis lines by country; India is the default)
from .languages import NAMES as LANGUAGES  # 16 languages (owner, 25 Dec 2026); see languages.py
TONES = {"warm": "Warm", "professional": "Professional", "casual": "Friendly-casual"}

# Six calm presets (primary, accent); every primary carries white text at WCAG AA (4.5:1) or better.
COLOUR_PRESETS = [
    {"name": "Royal purple", "primary": "#6A11BA", "accent": "#E83C7D"},
    {"name": "Deep teal", "primary": "#0F5F63", "accent": "#F2A65A"},
    {"name": "Ocean blue", "primary": "#1D4E89", "accent": "#7FB7BE"},
    {"name": "Forest green", "primary": "#2F6B3A", "accent": "#E9C46A"},
    {"name": "Plum", "primary": "#6B2D5C", "accent": "#F28482"},
    {"name": "Slate", "primary": "#34495E", "accent": "#5DADE2"},
]

TEXT_LIMITS = {          # field -> (min, max) characters; min 0 = optional
    "display_name": (2, 80),
    "qualification": (2, 120),
    "registration_no": (0, 40),
    "city": (2, 60),
    "offer": (3, 120),
    "guide_message": (0, 220),   # the line in the booking box on every free guide; a guide can have its own instead
    "series_name": (0, 40),      # the name of their guide series, e.g. "Calm Notes by Meera"
}
# Free guides v2 (owner, 13 December 2026): how guides are branded and the session offered in the booking box.
CHOICE_FIELDS = {
    "pdf_branding": {"own": "My brand (my colours)", "yc": "YourCounselor series", "mixed": "My colours + YourCounselor Verified"},
    "session_kind": {"free": "Free", "paid": "Paid"},
    "session_mode": {"online": "Online (video)", "in_person": "In person", "both": "Online or in person"},
}
INT_FIELDS = {"session_minutes": (10, 90), "session_price": (0, 100000)}   # minutes; rupees
URL_FIELDS = ("booking_url", "website_url", "facebook_url", "youtube_url", "google_maps_url")
LIST_FIELDS = ("must_say", "never_say")
LIST_MAX_ITEMS, LIST_ITEM_MAX = 10, 60
REQUIRED = ("display_name", "qualification", "specialties", "languages", "city", "colour_primary",
            "colour_accent", "whatsapp", "offer", "tone")
FIELDS = (*TEXT_LIMITS, *CHOICE_FIELDS, *INT_FIELDS, "country", "specialties", "languages", "colour_primary", "colour_accent", "whatsapp", "tone",
          "instagram_handle", *URL_FIELDS, *LIST_FIELDS)
LABELS = {"display_name": "Display name", "qualification": "Qualification", "specialties": "Specialties",
          "languages": "Languages", "country": "Country", "city": "City", "colour_primary": "Brand colour", "colour_accent": "Accent colour",
          "whatsapp": "WhatsApp number", "offer": "Offer",
          "guide_message": "Line in the booking box", "series_name": "Guide series name",
          "pdf_branding": "Guide branding", "session_kind": "Session", "session_minutes": "Session length",
          "session_price": "Session price", "session_mode": "Where", "tone": "Tone", "photo": "Photo"}

# Offers are a call to action, never a promise about outcomes (rules/ethics-guard.md section 3). The full Ethics
# Guard (step P1-12) checks generated content; this covers the one line the counsellor writes here.
_OFFER_BLOCKED = re.compile(
    r"\b(cure[sd]?|guarantee[sd]?|guaranteed|permanent(ly)? (fix|cure)|100\s?%|no\.?\s?1|best (psychologist|counsel+or|therapist))\b"
    r"|100\s?%", re.I)
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_HANDLE = re.compile(r"^[A-Za-z0-9._]{1,30}$")
_URL = re.compile(r"^https://[^\s<>\"']{4,290}$")


class BrandKitError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__(problems[0])
        self.problems = problems


def contrast_ratio(hex_a: str, hex_b: str) -> float:
    """WCAG contrast ratio between two #RRGGBB colours (1 to 21)."""
    def lum(h: str) -> float:
        def ch(v: int) -> float:
            c = v / 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)
    hi, lo = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _handle(raw: str) -> str:
    """'@meera.shah', 'instagram.com/meera.shah/' or 'https://www.instagram.com/meera.shah' -> 'meera.shah'."""
    h = raw.strip()
    h = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", h, flags=re.I)
    return h.strip("/").lstrip("@").split("?")[0]


def clean(fields: dict, normalize_phone: Callable[[str], str | None]) -> dict:
    """Checks and normalises the fields the counsellor sent (any subset of FIELDS). Raises BrandKitError with
    every problem. Empty strings and empty lists clear a field."""
    problems: list[str] = []
    out: dict = {}
    for k, v in fields.items():
        if k not in FIELDS:
            problems.append(f"{k}: not a Brand Kit field")
            continue
        if v is None or v == "" or v == []:
            out[k] = None
            continue
        if k in TEXT_LIMITS:
            if not isinstance(v, str):
                problems.append(f"{LABELS.get(k, k)}: must be text")
                continue
            v = " ".join(v.split())
            lo, hi = TEXT_LIMITS[k]
            if not lo <= len(v) <= hi:
                problems.append(f"{LABELS.get(k, k)}: {lo}–{hi} characters" if lo else f"{k}: at most {hi} characters")
                continue
            if k in ("offer", "guide_message") and _OFFER_BLOCKED.search(v):
                problems.append(f"{LABELS[k]}: no promises about results (such as \"cure\", \"guaranteed\" or \"100%\"). "
                                "Offer something you do, for example \"Free 15-minute discovery call\".")
                continue
            out[k] = v
        elif k in CHOICE_FIELDS:
            if v not in CHOICE_FIELDS[k]:
                problems.append(f"{LABELS[k]}: choose " + ", ".join(CHOICE_FIELDS[k].values())); continue
            out[k] = v
        elif k in INT_FIELDS:
            lo, hi = INT_FIELDS[k]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                problems.append(f"{LABELS[k]}: a whole number from {lo} to {hi}"); continue
            out[k] = v
        elif k == "specialties":
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                problems.append("Specialties: a list"); continue
            v = list(dict.fromkeys(v))
            if not 1 <= len(v) <= 3 or any(x not in SPECIALTIES for x in v):
                problems.append("Specialties: choose 1 to 3 from the list"); continue
            out[k] = v
        elif k == "country":       # owner, 25 Dec 2026: crisis lines for the counsellor's country (India if unset)
            if v not in COUNTRIES:
                problems.append("Country: choose from the list"); continue
            out[k] = v
        elif k == "languages":
            if not isinstance(v, list) or not v or any(x not in LANGUAGES for x in v):
                problems.append("Languages: choose from the list"); continue
            out[k] = [x for x in LANGUAGES if x in v]
        elif k in ("colour_primary", "colour_accent"):
            if not isinstance(v, str) or not _HEX.match(v):
                problems.append(f"{LABELS[k]}: a colour like #6A11BA"); continue
            out[k] = v.upper()
        elif k == "whatsapp":
            phone = normalize_phone(v) if isinstance(v, str) else None
            if not phone:
                problems.append("WhatsApp number: not a phone number"); continue
            out[k] = phone
        elif k == "tone":
            if v not in TONES:
                problems.append("Tone: warm, professional or casual"); continue
            out[k] = v
        elif k == "instagram_handle":
            h = _handle(v) if isinstance(v, str) else ""
            if not _HANDLE.match(h):
                problems.append("Instagram: your handle, like meera.shah"); continue
            out[k] = h
        elif k in URL_FIELDS:
            if not isinstance(v, str) or not _URL.match(v.strip()):
                problems.append(f"{k.replace('_url', '').replace('_', ' ').capitalize()} link: must start with https://")
                continue
            out[k] = v.strip()
        elif k in LIST_FIELDS:
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                problems.append(f"{k}: a list"); continue
            items = [" ".join(x.split()) for x in v if x.strip()]
            if len(items) > LIST_MAX_ITEMS or any(len(x) > LIST_ITEM_MAX for x in items):
                problems.append(f"{k.replace('_', ' ').capitalize()}: up to {LIST_MAX_ITEMS} items of "
                                f"{LIST_ITEM_MAX} characters"); continue
            out[k] = items or None
    if problems:
        raise BrandKitError(problems)
    return out


def merge(kit: dict, changes: dict) -> dict:
    """The stored kit with the cleaned changes applied (None removes a field)."""
    merged = {**kit, **changes}
    return {k: v for k, v in merged.items() if v is not None}


def missing(kit: dict, has_photo: bool) -> list[str]:
    """Required fields still empty, in wizard order; ["photo"] when there is no photo yet."""
    gaps = [k for k in REQUIRED if not kit.get(k)]
    return gaps + ([] if has_photo else ["photo"])


def warnings(kit: dict) -> list[str]:
    """Non-blocking advice shown in the wizard."""
    out = []
    p = kit.get("colour_primary")
    if p and contrast_ratio(p, "#FFFFFF") < 4.5:
        out.append("Your brand colour is light: white text on it will be hard to read. Choose a darker shade.")
    return out


def options() -> dict:
    """The choices the app shows (one source for app, web panel and server)."""
    return {"specialties": [{"id": k, "name": v} for k, v in SPECIALTIES.items()],
            "languages": [{"id": k, "name": v} for k, v in LANGUAGES.items()],
            "countries": [{"id": k, "name": v} for k, v in COUNTRIES.items()],
            "tones": [{"id": k, "name": v} for k, v in TONES.items()],
            "colour_presets": COLOUR_PRESETS, "required": [*REQUIRED, "photo"], "labels": LABELS,
            "guide_choices": {k: [{"id": i, "name": n} for i, n in v.items()] for k, v in CHOICE_FIELDS.items()}}
