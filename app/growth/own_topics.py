"""
"Your own topic" (owner, 27 December 2026): besides Today's 5, a counsellor types any topic (gaslighting, Monday blues,
political stress, a news story, a trend), chooses Psychology or General / trending and a style, and gets the same
structure as a bank topic: 4 points to edit and confirm, then the script, then (for most styles) the free guide.

The styles, which of them come with a free guide, and the sensitive-topic words live in
app/growth/rules/data/own-topic.json (owner-approved Growth rules). The topic itself is never stored on its own: it
travels with the script (script["own_topic"], under the reserved topic id OWN_TOPIC_ID), so no new table is needed.

Safety (CLAUDE.md "Growth Studio"): the identifier cleaner refuses client details in everything the counsellor types;
every script and guide passes the Ethics Guard; a sensitive topic needs a second confirmation, gets the crisis line
and gentle hooks only, and never a funny style. The facts of a news story come only from the counsellor (the AI
doesn't know today's news), and on politics the AI never takes a side: a view is the counsellor's own words.

Pure functions (no database, no web framework), tested with the standard library.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import core

OWN_TOPIC_ID = "MINE-000"          # the reserved topic id of every script written from the counsellor's own topic
LIMITS = {"title": 80, "facts": 1500, "view": 600, "audience": 160, "pain": 200}
POINT_MAX = 48                     # as topic-bank points: they fit the reel, the teleprompter and the guide


@lru_cache(maxsize=1)
def rules() -> dict:
    return core.data("own-topic")


def styles() -> dict[str, dict]:
    return {s["id"]: s for s in rules()["styles"]}


def options() -> dict:
    """What the app shows: the two kinds and each kind's styles (whether the style comes with a free guide)."""
    return {"kinds": [{"id": k["id"], "name": k["name"],
                       "styles": [{"id": s["id"], "name": s["name"], "guide": s["guide"],
                                   "needs_facts": bool(s.get("needs_facts")), "needs_view": bool(s.get("needs_view"))}
                                  for s in rules()["styles"] if s["kind"] == k["id"]]}
                      for k in rules()["kinds"]],
            "limits": LIMITS, "point_max": POINT_MAX}


def is_mine(row: dict) -> bool:
    return row.get("topic_id") == OWN_TOPIC_ID


def looks_sensitive(*texts: str) -> bool:
    """Plain-code check (as well as the AI's own judgement): suicide, self-harm, abuse, violence, death, grief and
    eating disorders, in English, Hindi and Hinglish."""
    text = " ".join(t for t in texts if t).lower()
    for w in rules()["sensitive_words"]:
        if re.search(r"(?<!\w)" + re.escape(w.lower()), text):
            return True
    return False


def style_for(kind: str, style: str, sensitive: bool) -> tuple[str, str | None]:
    """(the style used, a message when it was changed). Humour is switched off for sensitive topics."""
    s = styles()[style]
    if sensitive and s["humour"]:
        return rules()["humour_off_instead"][kind], rules()["humour_off_message"]
    return style, None


def hook_families(style: str, sensitive: bool) -> tuple[str, ...]:
    families = {f["id"]: f for f in core.data("hook-families")["families"]}
    hooks = [h for h in styles()[style]["hooks"] if h in families]
    if sensitive:
        hooks = [h for h in hooks if families[h]["sensitive_ok"]] or ["storytelling", "retention"]
    return tuple(hooks)


def request_problems(title: str, kind: str, style: str, facts: str, view: str) -> list[str]:
    """What the counsellor must fix before the AI is asked (plain words for the app)."""
    out = []
    st = styles().get(style)
    if not 3 <= len(title.strip()) <= LIMITS["title"]:
        out.append(f"Type your topic in 3 to {LIMITS['title']} characters.")
    if kind not in {k["id"] for k in rules()["kinds"]}:
        out.append("Choose Psychology or General / trending.")
    elif st is None or st["kind"] != kind:
        out.append("Choose a style from the list.")
    if len(facts) > LIMITS["facts"]:
        out.append(f"The facts can be up to {LIMITS['facts']} characters.")
    if len(view) > LIMITS["view"]:
        out.append(f"Your view can be up to {LIMITS['view']} characters.")
    if st is not None and st.get("needs_facts") and len(facts.strip()) < 20:
        out.append("Paste the news facts (a headline and a few lines). The AI doesn't know today's news, so it uses "
                   "only what you give it.")
    if st is not None and st.get("needs_view") and len(view.strip()) < 10:
        out.append("Write your view in a line or two. The AI never adds an opinion of its own.")
    return out


def points_problems(points: list[str]) -> list[str]:
    if len(points) != 4 or not all(isinstance(p, str) and p.strip() for p in points):
        return ["Keep exactly 4 points, none of them empty."]
    long = [p for p in points if len(p.strip()) > POINT_MAX]
    if long:
        return [f"Keep each point under {POINT_MAX} characters."]
    if len({p.strip().lower() for p in points}) < 4:
        return ["The 4 points must be different."]
    return []


def suggest_inputs(title: str, kind: str, style: str, facts: str, view: str, language: str,
                   specialties: list[str]) -> dict:
    st = styles()[style]
    return {"topic": title.strip(), "kind": kind, "style": style, "style_name": st["name"], "style_how": st["how"],
            "facts": facts.strip() or None, "view": view.strip() or None, "language": language,
            "counsellor_specialties": specialties, "point_max": POINT_MAX}


def topic(t: dict):
    """The stored own topic (script["own_topic"]) as a topic-bank Topic, so the script engine, the Ethics Guard and
    the guide work the same as for bank topics."""
    from .topics import Topic
    return Topic(id=OWN_TOPIC_ID, specialty_id="own", pillar=t["kind"], title=t["title"],
                 audience=t.get("audience") or "", pain=t.get("pain") or "", points=tuple(t["points"]),
                 tool_type=t.get("tool_type") or "checklist", keyword_suggestion=t.get("keyword_suggestion") or "",
                 sensitive=bool(t["sensitive"]), hook_families=hook_families(t["style"], bool(t["sensitive"])),
                 languages=("en", "hi", "hinglish"), status="active", version=0)


def engine_inputs(t: dict) -> dict:
    """What the script engine reads about an own topic, besides topic.view() (skill: script-engine, "Own topic")."""
    st = styles()[t["style"]]
    return {"own_topic": {"kind": t["kind"], "style": t["style"], "style_name": st["name"], "style_how": st["how"],
                          "facts": t.get("facts") or None, "view": t.get("view") or None, "guide": st["guide"],
                          "humour": st["humour"]}}


def stored(*, title: str, kind: str, style: str, facts: str, view: str, points: list[str], sensitive: bool,
           audience: str = "", pain: str = "", tool_type: str = "", keyword_suggestion: str = "") -> dict:
    return {"title": title.strip()[:LIMITS["title"]], "kind": kind, "style": style,
            "facts": facts.strip()[:LIMITS["facts"]], "view": view.strip()[:LIMITS["view"]],
            "points": [p.strip() for p in points], "sensitive": bool(sensitive),
            "audience": audience.strip()[:LIMITS["audience"]], "pain": pain.strip()[:LIMITS["pain"]],
            "tool_type": tool_type if tool_type in ("template", "checklist", "worksheet", "script", "tracker", "plan")
            else "checklist",
            "keyword_suggestion": keyword_suggestion if re.fullmatch(r"[A-Z]{3,10}", keyword_suggestion or "") else "",
            "guide": styles()[style]["guide"]}


ANGLE_FOR_STYLE = {"story": "story", "story_time": "story", "myth": "myth", "someone_you_care": "someone_you_care",
                   "insight": "science", "behind_it": "science"}


def guide_angle(t: dict) -> str:
    """The free guide's angle follows the style the counsellor chose (they can change it)."""
    return ANGLE_FOR_STYLE.get(t.get("style", ""), "howto")


def guard_text(t: dict) -> str:
    """Everything the counsellor typed or confirmed, for the identifier cleaner."""
    return "\n".join([t.get("title", ""), t.get("facts", ""), t.get("view", ""), *t.get("points", []),
                      t.get("audience", ""), t.get("pain", "")])
