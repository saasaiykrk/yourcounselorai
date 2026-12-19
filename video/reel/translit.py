"""Hinglish captions: Hindi speech written in Roman letters, the way people type it ("aap kaise ho"). Whisper writes
Hindi in Devanagari; this turns each word into simple, readable Roman spelling (no accents), dropping the silent
final "a" as everyday Hinglish does. Words already in Roman letters stay as they are."""
from __future__ import annotations

import re

VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai",
          "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
SIGNS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
         "ॉ": "o", "ॅ": "e"}
CONS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
        "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
        "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
        "ष": "sh", "स": "s", "ह": "h", "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f"}
NUKTA, VIRAMA = "\u093c", "\u094d"
MARKS = {"ं": "n", "ँ": "n", "ः": "h"}
DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}
DEV = re.compile(r"[\u0900-\u097F]")
COMMON = {"है": "hai", "हैं": "hain", "में": "mein", "मैं": "main", "नहीं": "nahi", "क्या": "kya", "और": "aur",
          "हम": "hum", "तुम": "tum", "आप": "aap", "यह": "yeh", "वह": "voh", "कि": "ki", "को": "ko", "से": "se",
          "पर": "par", "भी": "bhi", "तो": "to", "ही": "hi", "था": "tha", "थी": "thi", "हो": "ho", "एक": "ek"}


def word(text: str) -> str:
    if not DEV.search(text):
        return text
    core = text.strip("।,.?!\"'")
    tail = text[len(text.rstrip("।,.?!\"'")):].replace("।", ".")
    if core in COMMON:
        return COMMON[core] + tail
    units: list[list[str]] = []                  # [consonant or vowel letter, vowel sound, kind]
    chars = list(core)
    i = 0
    while i < len(chars):
        c = chars[i]
        if i + 1 < len(chars) and chars[i + 1] == NUKTA:
            c, i = c + NUKTA, i + 1
        if c in CONS:
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            if nxt in SIGNS:
                units.append([CONS[c], SIGNS[nxt], "sign"])
                i += 1
            elif nxt == VIRAMA:
                units.append([CONS[c], "", "none"])
                i += 1
            else:
                units.append([CONS[c], "a", "inherent"])
        elif c in VOWELS:
            units.append(["", VOWELS[c], "sign"])
        elif c in MARKS and units:
            units[-1][1] += MARKS[c]
        elif c in DIGITS:
            units.append([DIGITS[c], "", "none"])
        elif c not in SIGNS and c != VIRAMA:
            units.append([c, "", "none"])
        i += 1
    if units and units[-1][2] == "inherent" and len(units) > 1:
        units[-1][1] = ""                            # silent final "a"
    for j in range(1, len(units) - 1):               # silent middle "a": sochate → sochte, apanee → apni
        if units[j][2] == "inherent" and units[j - 1][1] and units[j + 1][1] and units[j + 1][0]:
            units[j][1] = ""
    out = [c + v for c, v, _ in units]
    if out and len(units) > 1:
        last = out[-1]
        out[-1] = last[:-2] + "a" if last.endswith("aa") else last[:-2] + "i" if last.endswith("ee") else last
    return "".join(out) + tail


def words(items):
    """Transcribed words (transcribe.Word) with their text romanised."""
    from dataclasses import replace
    return [replace(w, text=word(w.text)) for w in items]
