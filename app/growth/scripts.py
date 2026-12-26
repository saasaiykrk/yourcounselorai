"""
Growth Studio, step 5: the script engine (growth-studio-kit/phase-1/P1-04). One confirmed topic becomes a reel
script in the counsellor's voice and language: 3 hooks, 4 beats (hook, proof, process, call to action), the 4 points,
one comment keyword, caption, pinned comment, DM reply and end card.

Pure helpers here (no database, no web framework); the endpoints are in scripts_api.py and the model calls go
through core.GrowthAI (cleaner, Ethics Guard, grader loop).
"""
from __future__ import annotations

import re

from . import core, crisis, languages

LENGTHS = (30, 50)                # seconds (kit: 30-50)
DAILY_LIMIT = 30                  # new AI scripts per counsellor per day (BYOK Scale's cap is the same 30)
_EDITABLE_TEXT = ("title", "label", "retention_notes", "guide_name", "pinned_comment", "dm_reply", "filming_notes",
                  "end_card")


def generation_inputs(topic, *, hook_family: str, language: str, length_seconds: int, personal_line: str | None,
                      taken_keywords: list[str], country: str | None = None) -> dict:
    families = {f["id"]: f for f in core.data("hook-families")["families"]}
    return {"topic": topic.view(), "hook_family": hook_family, "hook_family_guide": families[hook_family],
            "language": language, "language_name": languages.NAMES.get(language, language),
            "length_seconds": length_seconds, "personal_line": personal_line or None,
            "taken_keywords": taken_keywords, **core.crisis_inputs(language, topic.sensitive, country)}


def guard_fields(s: dict) -> dict:
    """The script's parts, named for the Ethics Guard (caption and end card carry the crisis line when sensitive)."""
    cap = s.get("caption") or {}
    return {"hook": "\n".join(s.get("hooks") or []),
            "spoken": "\n".join(b.get("spoken", "") for b in s.get("beats") or []) + "\n" +
                      "\n".join(p.get("spoken", "") for p in s.get("points") or []),
            "on_screen": "\n".join([s.get("label", ""), *(b.get("onscreen", "") for b in s.get("beats") or [])]),
            "caption": "\n".join([cap.get("first_line", ""), cap.get("body", ""), " ".join(cap.get("hashtags") or [])]),
            "end_card": s.get("end_card", ""), "pinned_comment": s.get("pinned_comment", ""),
            "dm_reply": s.get("dm_reply", ""), "title": s.get("title", ""),
            # Languages beyond en/hi/hinglish: the guard's phrase lists read the English meaning too.
            **({"meaning_en": s["meaning_en"]} if isinstance(s.get("meaning_en"), str) and s["meaning_en"].strip()
               else {})}


def extra_problems(s: dict, topic, taken_keywords: list[str], hook_family: str, language: str) -> list[str]:
    """What the schema and the guard can't see (P1-04 rules)."""
    out = []
    want = [p.strip().lower() for p in topic.points]
    got = [str((p or {}).get("title", "")).strip().lower() for p in s.get("points") or []]
    if got != want:
        out.append("The 4 points[].title must be exactly the topic's 4 points, in order: " + " | ".join(topic.points))
    if s.get("keyword") in taken_keywords:
        out.append(f"The keyword {s.get('keyword')} is already used by this counsellor; choose another.")
    if s.get("hook_family") != hook_family or s.get("language") != language:
        out.append(f"Use hook_family {hook_family} and language {language}.")
    if languages.is_extra(language):
        spoken = len(guard_fields({**s, "meaning_en": ""})["spoken"].split())
        meaning = len(str(s.get("meaning_en") or "").split())
        if meaning < max(20, spoken // 2):
            out.append("Add meaning_en: the English meaning of every hook, spoken line, on-screen text and caption, "
                       "in order (it is checked for safety).")
    kw = s.get("keyword") or ""
    first = (s.get("caption") or {}).get("first_line", "")
    if kw and kw not in first:
        out.append(f"The caption's first line must contain the keyword {kw}.")
    if kw and kw not in (s.get("end_card") or ""):
        out.append(f"The end card must show the keyword {kw}.")
    return out


_DASH = re.compile(r"\s*[–—]\s*|\s+-\s+")          # en/em dash, or a hyphen with spaces round it
_SEMI = re.compile(r"\s*;\s*(\w?)")
_COLON = re.compile(r"(?<!\d):\s+")                   # "Tip: breathe", not "10:30"


def _say(text: str) -> str:
    """One spoken line without the written punctuation that sounds robotic when read aloud."""
    t = _DASH.sub(", ", text)
    t = _SEMI.sub(lambda m: ". " + m.group(1).upper(), t)
    t = _COLON.sub(", ", t)
    t = re.sub(r"\s*,(\s*,)+", ",", t)                # no doubled commas
    t = re.sub(r"([.?!।])\s*,\s*", r"\1 ", t)          # no comma straight after a full stop
    t = re.sub(r"^\s*,\s*", "", t)
    t = re.sub(r"\s*,\s*$", "", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def speakable(s: dict) -> dict:
    """Owner, 25 December 2026: a generated script's spoken lines, made sayable by plain code: no dashes, semicolons
    or label colons left for the teleprompter (the skill asks for this too; this is the safety net). Words are
    never changed, so the Ethics Guard's check still holds. Not used on a counsellor's own pasted script."""
    out = {**s}
    if isinstance(s.get("hooks"), list):
        out["hooks"] = [_say(h) if isinstance(h, str) else h for h in s["hooks"]]
    for key in ("beats", "points"):
        if isinstance(s.get(key), list):
            out[key] = [{**x, "spoken": _say(x["spoken"])} if isinstance(x, dict) and isinstance(x.get("spoken"), str)
                        else x for x in s[key]]
    return out


def words_per_second(language: str) -> float:
    return 2.0 if language == "hi" else 2.3


def estimate_seconds(s: dict, language: str) -> int:
    words = sum(len(re.findall(r"\S+", b.get("spoken", ""))) for b in s.get("beats") or [])
    return round(words / words_per_second(language))


def apply_edits(stored: dict, edits: dict) -> dict:
    """The counsellor's edits to a draft: text fields, hooks, the beats' spoken/visual/onscreen, caption parts.
    Structure, keyword and points stay as generated (the keyword is unique per counsellor; points come from the
    confirmed topic). Returns the new script; the caller re-checks it with the schema, cleaner and guard."""
    s = {**stored}
    for k in _EDITABLE_TEXT:
        if isinstance(edits.get(k), str):
            s[k] = edits[k]
    if isinstance(edits.get("hooks"), list) and len(edits["hooks"]) == len(stored.get("hooks") or []):
        s["hooks"] = [str(h) for h in edits["hooks"]]
    if isinstance(edits.get("beats"), list) and len(edits["beats"]) == len(stored.get("beats") or []):
        s["beats"] = [{**old, **{f: str(new[f]) for f in ("spoken", "visual", "onscreen") if isinstance(new, dict)
                                  and isinstance(new.get(f), str)}}
                      for old, new in zip(stored["beats"], edits["beats"])]
    if isinstance(edits.get("caption"), dict):
        cap = {**(stored.get("caption") or {})}
        for f in ("first_line", "body"):
            if isinstance(edits["caption"].get(f), str):
                cap[f] = edits["caption"][f]
        if isinstance(edits["caption"].get("hashtags"), list):
            cap["hashtags"] = [str(h) for h in edits["caption"]["hashtags"]][:5]
        s["caption"] = cap
    return s


def spoken_changed(old: dict, new: dict) -> bool:
    """True when the counsellor changed any words the English meaning describes."""
    keep = lambda s: {k: v for k, v in guard_fields(s).items() if k != "meaning_en"}  # noqa: E731
    return keep(old) != keep(new)


def edited_text(s: dict) -> str:
    """Everything a counsellor can type into, for the identifier cleaner."""
    return "\n".join(v for v in guard_fields(s).values() if v)


def sensitive_line(topic, language: str, country: str | None = None) -> str | None:
    return crisis.short_line(language, country) if topic.sensitive else None


# --- The counsellor's own script, pasted (owner, 24 December 2026) ----------------------------------------------
# Their own words, for Reels or any other channel. Stored like a generated script so the teleprompter, the AI editor
# and the Post kit work the same, under a reserved topic id. The Ethics Guard runs and only warns (never blocks);
# the identifier cleaner still refuses client details. No topic, so no free guide.
OWN_TOPIC = "OWN-000"
OWN_HOOK = "own"
OWN_MAX_TEXT = 8000
OWN_MAX_PARTS = 40
OWN_LIMITS = {"title": 120, "caption": 2200, "pinned_comment": 500, "dm_reply": 1000}
_KEYWORD = re.compile(r"^[A-Z]{3,10}$")


def is_own(row: dict) -> bool:
    return row.get("topic_id") == OWN_TOPIC


def own_language(text: str, asked: str | None) -> str:
    if asked in languages.ALL:
        return asked
    return languages.detect(text)


def own_keyword(asked: str | None, taken: list[str]) -> tuple[str, bool]:
    """(keyword, chosen by the counsellor). A blank keyword gets a hidden placeholder the database accepts."""
    k = (asked or "").strip().upper()
    if k:
        return k, True
    import secrets
    while True:
        k = "OWN" + "".join(secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(5))
        if k not in taken:
            return k, False


def own_script(*, title: str, text: str, caption: str = "", keyword: str, keyword_chosen: bool,
               pinned_comment: str = "", dm_reply: str = "", language: str = "en") -> dict:
    """The stored script for pasted text: each paragraph (blank line between) is one teleprompter part."""
    parts = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if len(parts) > OWN_MAX_PARTS:
        parts = parts[:OWN_MAX_PARTS - 1] + ["\n\n".join(parts[OWN_MAX_PARTS - 1:])]
    first, _, rest = caption.strip().partition("\n")
    s = {"own": True, "hook_family": OWN_HOOK, "language": language, "title": title.strip(), "label": "",
         "source": None, "hooks": [],
         "beats": [{"beat": f"P{i + 1}", "seconds": "", "spoken": p, "visual": "", "onscreen": ""}
                   for i, p in enumerate(parts)],
         "points": [], "keyword": keyword, "keyword_chosen": keyword_chosen, "guide_name": "",
         "caption": {"first_line": first.strip(), "body": rest.strip(), "hashtags": []},
         "pinned_comment": pinned_comment.strip(), "dm_reply": dm_reply.strip(), "filming_notes": "", "end_card": "",
         "honesty_notes": []}
    s["estimated_seconds"] = estimate_seconds(s, language)
    return s


def own_problems(title: str, text: str, caption: str, keyword: str, pinned: str, dm: str) -> list[str]:
    out = []
    if not title.strip():
        out.append("Give your script a title.")
    if not text.strip():
        out.append("Paste your script.")
    if len(text) > OWN_MAX_TEXT:
        out.append(f"The script is too long (up to {OWN_MAX_TEXT} characters).")
    for name, v in (("title", title), ("caption", caption), ("pinned_comment", pinned), ("dm_reply", dm)):
        if len(v) > OWN_LIMITS[name]:
            out.append(f"The {name.replace('_', ' ')} is too long (up to {OWN_LIMITS[name]} characters).")
    if keyword.strip() and not _KEYWORD.match(keyword.strip().upper()):
        out.append("The keyword is one word of 3 to 10 letters (A to Z), e.g. CALM.")
    return out
