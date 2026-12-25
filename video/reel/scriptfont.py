"""The caption font for a writing system (owner, 25 December 2026: 16 languages). Our usual fonts draw Latin letters
only; Hindi, Tamil, Arabic and the rest switch to their free Noto font, bundled in app/growth/fonts (libass reads that
folder, so nothing is fetched)."""
from __future__ import annotations

import re

# (letters, font family) — the first writing system found in the text decides.
FONTS = (
    (re.compile(r"[\u0900-\u097F]"), "Noto Sans Devanagari"),   # Hindi, Marathi
    (re.compile(r"[\u0980-\u09FF]"), "Noto Sans Bengali"),
    (re.compile(r"[\u0A00-\u0A7F]"), "Noto Sans Gurmukhi"),     # Punjabi
    (re.compile(r"[\u0A80-\u0AFF]"), "Noto Sans Gujarati"),
    (re.compile(r"[\u0B00-\u0B7F]"), "Noto Sans Oriya"),        # Odia
    (re.compile(r"[\u0B80-\u0BFF]"), "Noto Sans Tamil"),
    (re.compile(r"[\u0C00-\u0C7F]"), "Noto Sans Telugu"),
    (re.compile(r"[\u0C80-\u0CFF]"), "Noto Sans Kannada"),
    (re.compile(r"[\u0D00-\u0D7F]"), "Noto Sans Malayalam"),
    (re.compile(r"[\u0600-\u06FF\u0750-\u077F]"), "Noto Sans Arabic"),   # Urdu, Arabic
)


def font_for(text: str) -> str | None:
    """The Noto font that draws this text, or None when our usual (Latin) fonts can."""
    for letters, family in FONTS:
        if letters.search(text):
            return family
    return None
