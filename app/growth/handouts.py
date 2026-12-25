"""
Growth Studio, step 6: free guides, version 2 (owner, 13 December 2026). An approved script's topic and 4 points become
a 2-page guide in the type, look, angle and language the counsellor picks, in their branding, ending with their own
"My take" and their booking box. Pure helpers here; endpoints in handouts_api.py; PDF in guide_render.py.
"""
from __future__ import annotations

from . import crisis, guide_render

ANGLES = {"howto": "Straight how-to", "story": "Story first", "science": "Science first", "myth": "Myth-busting",
          "someone_you_care": "For someone you care about"}
TAKE_MAX = 260
# What the counsellor agrees to before the PDF opens (once per guide; a remake asks again).
RESPONSIBILITY = ("Please read this guide before you share it. It was written with AI. You share it from your own "
                  "account, so you are responsible for every word in it, and you can change anything you want "
                  "before sharing.")
MESSAGE_MAX = 220


def default_type(topic) -> str:
    return guide_render.TYPE_FOR_TOOL.get(getattr(topic, "tool_type", ""), "cheat_sheet")


def options() -> dict:
    """The choices the app shows."""
    return {"types": [{"id": t, "name": guide_render.TYPE_NAMES[t]} for t in guide_render.TYPES],
            "looks": [{"id": k, "name": guide_render.LOOK_NAMES[k]} for k in guide_render.LOOKS],
            "angles": [{"id": k, "name": v} for k, v in ANGLES.items()],
            "languages": [{"id": k, "name": v["name"], "available": v["on"]} for k, v in guide_render.LANGUAGES.items()]}


def generation_inputs(topic, script: dict, language: str, guide_type: str, angle: str,
                      country: str | None = None) -> dict:
    return {"topic": topic.view(), "script": script, "language": language, "guide_type": guide_type, "angle": angle,
            **({"crisis_line": crisis.short_line(language, country)} if topic.sensitive else {})}


def _texts(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in _texts(v)]
    return []


def guard_fields(g: dict, *, brand: dict, sensitive: bool, language: str, message: str | None = None) -> dict:
    """The guide's parts, named for the Ethics Guard. `next_step_panel` and `disclaimer` are exactly what the PDF
    prints: the booking line and the crisis line from the register (on every guide), and the register's disclaimer."""
    lang = language if language in ("en", "hi", "hinglish") else "en"
    skip = {"keyword"}
    fields = {k: "\n".join(_texts(v)) for k, v in g.items() if k not in skip and not k.startswith("_")
              and k not in ("format", "take_confirmed", "cta_edited", "cta_draft", "cta_body")}
    line = message or brand.get("guide_message") or guide_render.LABELS[lang]["default_line"]
    fields["next_step_panel"] = f"{line} {crisis.short_line(lang, brand.get('country'))}"
    fields["disclaimer"] = crisis.disclaimer(brand.get("display_name", ""), lang, brand.get("country"))
    return fields


def _norm(title) -> str:
    return str(title or "").strip().rstrip(".").strip().lower()


def extra_problems(g: dict, script: dict, same_language: bool = True) -> list[str]:
    """The guide continues the reel: the same keyword and the same 4 point titles, in order (P1-06). A guide in
    another language than its script carries the same 4 points translated, so only their number is checked."""
    out = []
    titles = " | ".join(p.get("title", "") for p in script.get("points") or [])
    if not same_language:
        if len(g.get("points") or []) != len(script.get("points") or []):
            out.append(f"points must be the script's 4 points, in order, in the guide's language: {titles}")
    elif [_norm(p.get("title")) for p in g.get("points") or []] != [_norm(p.get("title")) for p in script.get("points") or []]:
        out.append(f"points[].title must be exactly the script's 4 point titles, in order: {titles}")
    if g.get("keyword") != script.get("keyword"):
        out.append(f"keyword must be {script.get('keyword')}.")
    return out


def page_fix(pages: int) -> str | None:
    if pages > guide_render.PAGES:
        return (f"The guide printed on {pages} pages; it must fit exactly 2. Shorten the longest fields by about a "
                "third: idea, example.text, get_help.first_session, and the type's longest lines.")
    return None


def sources(g: dict) -> list[str]:
    """Sources the AI named (myth vs fact). The counsellor checks each one before sharing."""
    return [m["source"].strip() for m in g.get("myths") or [] if str(m.get("source") or "").strip()]
