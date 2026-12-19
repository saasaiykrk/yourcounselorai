"""Icon library for scenes: a curated set of Noto Emoji images (Apache-2.0, see assets/icons/NOTICE.md). The AI (or
the rule planner) names an idea in a word or two ("pen", "goal", "sleep"); `find` turns that into an icon file. No
match means no icon: a scene is never filled with a random picture."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parent / "assets" / "icons"

# Everyday words → the icon that shows them best (code points). Checked before the Unicode names.
SYNONYMS: dict[str, str] = {
    "write": "270f", "writing": "270f", "pen": "1f58a", "pencil": "270f", "journal": "1f4d4", "diary": "1f4d4",
    "notes": "1f4dd", "note": "1f4dd", "list": "1f4cb", "plan": "1f5d3", "planning": "1f5d3", "schedule": "1f4c5",
    "book": "1f4d6", "read": "1f4d6", "reading": "1f4d6", "learn": "1f4da", "study": "1f4da", "exam": "1f4dd",
    "goal": "1f3af", "goals": "1f3af", "target": "1f3af", "focus": "1f3af", "aim": "1f3af",
    "win": "1f3c6", "success": "1f3c6", "achieve": "1f3c6", "achievement": "1f3c6", "trophy": "1f3c6",
    "secret": "1f511", "key": "1f511", "solution": "1f511", "unlock": "1f513", "answer": "1f511",
    "lock": "1f512", "stuck": "1f512", "safe": "1f6e1", "protect": "1f6e1", "boundary": "1f6e1",
    "boundaries": "1f6e1", "idea": "1f4a1", "ideas": "1f4a1", "insight": "1f4a1", "tip": "1f4a1", "tips": "1f4a1",
    "brain": "1f9e0", "mind": "1f9e0", "think": "1f914", "thinking": "1f914", "thoughts": "1f4ad", "thought": "1f4ad",
    "overthinking": "1f92f", "confused": "1f615", "confusion": "1f615", "question": "2753", "why": "2753",
    "love": "2764", "heart": "2764", "care": "1f497", "kindness": "1f497", "compassion": "1fac2", "self-love": "1f496",
    "heartbreak": "1f494", "breakup": "1f494", "hurt": "1f494", "grief": "1f622", "loss": "1f494",
    "sad": "1f622", "sadness": "1f622", "cry": "1f62d", "crying": "1f62d", "tears": "1f62d", "lonely": "1f614",
    "loneliness": "1f614", "alone": "1f614", "happy": "1f60a", "happiness": "1f60a", "joy": "1f604", "smile": "1f642",
    "calm": "1f60c", "peace": "262e", "relax": "1f60c", "relaxed": "1f60c", "angry": "1f620", "anger": "1f620",
    "fear": "1f628", "scared": "1f628", "afraid": "1f628", "worry": "1f61f", "worried": "1f61f", "anxiety": "1f630",
    "anxious": "1f630", "panic": "1f631", "stress": "1f62b", "stressed": "1f62b", "tired": "1f62b",
    "exhausted": "1f629", "burnout": "1faab", "energy": "26a1", "motivation": "1f525", "motivated": "1f525",
    "shame": "1f633", "embarrassed": "1f633", "guilt": "1f61e", "proud": "1f929", "confidence": "1f60e",
    "confident": "1f60e", "strong": "1f4aa", "strength": "1f4aa", "resilience": "1f4aa", "courage": "1f981",
    "sleep": "1f634", "rest": "1f6cc", "night": "1f319", "bed": "1f6cf", "morning": "2600", "sun": "2600",
    "breathe": "1fac1", "breathing": "1fac1", "breath": "1fac1", "meditate": "1f9d8", "meditation": "1f9d8",
    "mindfulness": "1f9d8", "yoga": "1f9d8", "walk": "1f6b6", "exercise": "1f3c3", "run": "1f3c3", "move": "1f3c3",
    "water": "1f4a7", "food": "1f957", "eat": "1f957", "diet": "1f957", "tea": "1f375", "coffee": "2615",
    "phone": "1f4f1", "screen": "1f4f1", "social": "1f4f1", "scroll": "1f4f1", "message": "1f4ac", "talk": "1f4ac",
    "speak": "1f4ac", "communication": "1f4ac", "listen": "1f442", "listening": "1f442", "call": "1f4de",
    "family": "1f46a", "parents": "1f46a", "parenting": "1f46a", "child": "1f9d2", "children": "1f9d2",
    "kids": "1f9d2", "baby": "1f476", "mother": "1f469", "father": "1f468", "couple": "1f46b",
    "relationship": "1f46b", "relationships": "1f46b", "partner": "1f46b", "marriage": "1f46b", "friend": "1f46d",
    "friends": "1f46d", "friendship": "1f46d", "people": "1f465", "team": "1f465", "community": "1f465",
    "support": "1f91d", "help": "1f91d", "trust": "1f91d", "together": "1f91d", "hug": "1fac2", "connection": "1f91d",
    "therapy": "1f6cb", "counselling": "1f6cb", "counseling": "1f6cb", "session": "1f6cb", "therapist": "1f6cb",
    "growth": "1f331", "grow": "1f331", "change": "1f504", "habit": "1f501", "habits": "1f501", "routine": "1f501",
    "progress": "1f4c8", "improve": "1f4c8", "decline": "1f4c9", "data": "1f4ca", "money": "1f4b0", "work": "1f4bb",
    "job": "1f4bb", "career": "1f4bb", "office": "1f3e2", "school": "1f3eb", "student": "1f393", "students": "1f393",
    "home": "1f3e0", "house": "1f3e0", "time": "23f0", "late": "23f3", "wait": "23f3", "patience": "1f422",
    "slow": "1f422", "fast": "1f680", "launch": "1f680", "journey": "1f9ed", "path": "1f9ed",
    "direction": "1f9ed", "search": "1f50d", "find": "1f50e", "look": "1f440", "notice": "1f440", "see": "1f441",
    "warning": "26a0", "danger": "26a0", "mistake": "274c", "wrong": "274c", "no": "1f6ab", "stop": "26d4",
    "yes": "2705", "right": "2705", "correct": "2705", "done": "2705", "check": "2714", "tools": "1f9f0",
    "fix": "1f527", "build": "1f9f1", "puzzle": "1f9e9", "balance": "2696", "fair": "2696", "gift": "1f381",
    "celebrate": "1f389", "party": "1f389", "music": "1f3b5", "art": "1f3a8", "creative": "1f3a8", "nature": "1f33f",
    "hope": "1f308", "light": "1f506", "spark": "2728", "magic": "2728", "star": "2b50", "best": "1f31f",
    "fire": "1f525", "explode": "1f4a5", "storm": "26c8", "rain": "1f327", "cold": "2744", "wave": "1f30a",
    "world": "1f30d", "india": "1f30f", "health": "1fa7a", "doctor": "1fa7a", "science": "1f52c", "research": "1f52c",
    "body": "1f9cd", "eyes": "1f440", "hands": "1f450", "pray": "1f64f", "thanks": "1f64f", "gratitude": "1f64f",
    "clap": "1f44f", "like": "1f44d", "ok": "1f44c", "hello": "1f44b", "bye": "1f44b", "mirror": "1fa9e",
    "self": "1fa9e", "identity": "1fa9e", "mask": "1f3ad", "pretend": "1f3ad", "battery": "1f50b", "drained": "1faab",
    "silence": "1f910", "quiet": "1f92b", "shy": "1f97a", "bored": "1f971", "sick": "1f912", "pain": "1f915",
    "announcement": "1f4e3", "share": "1f4e4", "save": "1f516", "follow": "1f514", "comment": "1f4ac",
    "number": "1f4af", "hundred": "1f4af", "rocket": "1f680", "bridge": "1f309", "mountain": "26f0", "climb": "26f0",
    "flower": "1f338", "plant": "1fab4", "tree": "1f333", "butterfly": "1f98b", "transformation": "1f98b",
}
EXCLUDE_WORDS = {"face", "with", "and", "of", "the", "sign", "symbol", "squared", "black", "white", "heavy",
                 "large", "small", "medium"}


@lru_cache(maxsize=1)
def names() -> dict[str, str]:
    return json.loads((DIR / "names.json").read_text())


def path(code: str) -> Path | None:
    p = DIR / f"{code}.png"
    return p if p.exists() else None


def find(keyword: str | None) -> str | None:
    """Code point (hex) of the best icon for a word or short phrase, or None."""
    if not keyword:
        return None
    words = [w for w in re.findall(r"[a-z\-]+", keyword.lower()) if w]
    table = names()
    for w in words + [w.rstrip("s") for w in words]:
        if w in SYNONYMS and SYNONYMS[w] in table:
            return SYNONYMS[w]
    for w in words:
        if w in EXCLUDE_WORDS or len(w) < 3:
            continue
        hits = [c for c, n in table.items() if w in n.split()]
        if hits:
            return min(hits, key=lambda c: len(table[c]))
    return None


def vocabulary() -> list[str]:
    """Words the AI may use for icons (it may also use other plain words; unknown ones show no icon)."""
    return sorted(SYNONYMS)
