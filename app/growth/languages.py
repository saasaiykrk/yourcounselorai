"""
The languages Growth Studio writes scripts in (owner, 25 December 2026: "at least 10-15 top languages").

English, Hindi and Hinglish are the core languages: topic banks, Ethics Guard phrase lists, crisis wording, free guides
and key-word captions all cover them. The other languages are written by the same script engine; each such script also
carries an English meaning (`meaning_en`) that the Ethics Guard checks too, because its phrase lists don't read
Tamil, Arabic and the rest. Free guides follow the script's language too (27 December 2026; English can always be
chosen), with the same `meaning_en`. Crisis lines stay in the register's English wording for these until the owner
approves translations.

One place for the list: brand choices, script requests, reel captions and the app all read it.
"""
from __future__ import annotations

# code: (English name, own name, Whisper language code, right-to-left)
ALL: dict[str, tuple[str, str, str, bool]] = {
    "en": ("English", "English", "en", False),
    "hi": ("Hindi", "हिन्दी", "hi", False),
    "hinglish": ("Hinglish", "Hinglish", "hi", False),
    "mr": ("Marathi", "मराठी", "mr", False),
    "gu": ("Gujarati", "ગુજરાતી", "gu", False),
    "bn": ("Bengali", "বাংলা", "bn", False),
    "ta": ("Tamil", "தமிழ்", "ta", False),
    "te": ("Telugu", "తెలుగు", "te", False),
    "kn": ("Kannada", "ಕನ್ನಡ", "kn", False),
    "ml": ("Malayalam", "മലയാളം", "ml", False),
    "pa": ("Punjabi", "ਪੰਜਾਬੀ", "pa", False),
    "ur": ("Urdu", "اردو", "ur", True),
    "or": ("Odia", "ଓଡ଼ିଆ", "or", False),
    "de": ("German", "Deutsch", "de", False),
    "fr": ("French", "Français", "fr", False),
    "ar": ("Arabic", "العربية", "ar", True),
}
CORE = ("en", "hi", "hinglish")
EXTRA = tuple(c for c in ALL if c not in CORE)
NAMES = {c: v[0] for c, v in ALL.items()}

# Own pasted scripts: the writing system tells the language when the counsellor didn't choose one. Devanagari is
# read as Hindi (Marathi uses it too: the counsellor's own choice wins), Arabic script as Urdu (the Indian audience).
_SCRIPTS = (
    ("hi", "\u0900", "\u097F"), ("bn", "\u0980", "\u09FF"), ("pa", "\u0A00", "\u0A7F"), ("gu", "\u0A80", "\u0AFF"),
    ("or", "\u0B00", "\u0B7F"), ("ta", "\u0B80", "\u0BFF"), ("te", "\u0C00", "\u0C7F"), ("kn", "\u0C80", "\u0CFF"),
    ("ml", "\u0D00", "\u0D7F"), ("ur", "\u0600", "\u06FF"),
)


def is_extra(code: str | None) -> bool:
    return code in EXTRA


def whisper(code: str | None) -> str | None:
    """The speech model's language for captions (Hinglish is heard as Hindi, then written in Roman letters)."""
    return ALL[code][2] if code in ALL else None


def rtl(code: str | None) -> bool:
    return bool(code in ALL and ALL[code][3])


def detect(text: str) -> str:
    """The language of a pasted script from its letters: the writing system with the most letters, else English."""
    counts = {code: sum(lo <= ch <= hi for ch in text) for code, lo, hi in _SCRIPTS}
    best = max(counts, key=counts.get)
    return best if counts[best] else "en"


def choices() -> list[dict]:
    """For the app: every language, core first, with its own name."""
    return [{"id": c, "name": v[0], "native": v[1], "rtl": v[3], "core": c in CORE} for c, v in ALL.items()]
