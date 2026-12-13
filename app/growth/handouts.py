"""
Growth Studio, step 6: the free guide (growth-studio-kit/phase-1/P1-06). The approved script's topic and 4 points become a
3-page "Mind Manual" PDF the counsellor shares with people who comment the keyword. Pure helpers here; endpoints in
handouts_api.py; PDF in handout_pdf.py.
"""
from __future__ import annotations

from . import crisis, handout_pdf

PAGES = 3                     # the Mind Manual is always 3 pages (owner's format, 13 December 2026)


def generation_inputs(topic, script: dict, language: str) -> dict:
    return {"topic": topic.view(), "script": script, "language": language,
            **({"crisis_line": crisis.short_line(language)} if topic.sensitive else {})}


def guard_fields(h: dict, *, brand: dict, sensitive: bool, language: str) -> dict:
    """The guide's parts, named for the Ethics Guard. The next-step panel and the disclaimer are exactly what the PDF
    prints (the panel gets the crisis line from the register on a sensitive topic)."""
    hero = h.get("hero") or {}
    tool = h.get("tool") or {}

    def lines(*xs):
        return "\n".join(str(x) for x in xs if x)
    return {
        "title": lines(h.get("title"), h.get("promise"), h.get("category"), h.get("audience")),
        "hero": lines(hero.get("left_label"), *(i.get("label") for i in hero.get("items") or []),
                      hero.get("bridge_title"), hero.get("bridge_sub"), hero.get("right_label"),
                      hero.get("right_caption")),
        "concept": lines(*(h.get("concept") or {}).values()),
        "why_now": lines(*(h.get("why_now") or {}).values()),
        "points": "\n".join(f"{p.get('title', '')} Why: {p.get('why', '')} Try: {p.get('try', '')}"
                            for p in h.get("points") or []),
        "takeaway": h.get("takeaway", ""),
        "science": "\n".join(f"{s.get('claim', '')} {s.get('evidence', '')} {s.get('reference', '')}"
                             for s in h.get("science") or []),
        "shows_up": "\n".join(f"{s.get('label', '')}: {s.get('text', '')}" for s in h.get("shows_up") or []),
        "spot": lines(*(h.get("spot") or {}).get("items") or [], (h.get("spot") or {}).get("write_in_title"),
                      (h.get("spot") or {}).get("note")),
        "core_tool": lines(tool.get("name"), tool.get("intro"), " | ".join(tool.get("columns") or []),
                           " | ".join(tool.get("example") or []), tool.get("footnote")),
        "quick_win": (h.get("quick_win") or {}).get("text", ""),
        "worked_example": lines(*(h.get("worked_example") or {}).values()),
        "pocket_card": lines((h.get("pocket_card") or {}).get("title"), *(h.get("pocket_card") or {}).get("steps") or [],
                             (h.get("pocket_card") or {}).get("say")),
        "get_help": lines(*(h.get("get_help") or {}).get("signs") or [], (h.get("get_help") or {}).get("first_session")),
        "myths": "\n".join(f"Myth: {m.get('myth', '')} Fact: {m.get('fact', '')}" for m in h.get("myths") or []),
        "reflect": lines(*h.get("reflect") or []),
        "next_step_panel": handout_pdf.panel_body(h, sensitive, language, brand) if h.get("cta_body") else "",
        "disclaimer": crisis.disclaimer(brand.get("display_name", ""), language)}


def _norm(title) -> str:
    return str(title or "").strip().rstrip(".").strip().lower()


def extra_problems(h: dict, script: dict) -> list[str]:
    """The guide continues the reel: the same keyword and the same 4 point titles, in order (P1-06); the tool's
    example row fills every column."""
    out = []
    if [_norm(p.get("title")) for p in h.get("points") or []] != [_norm(p.get("title")) for p in script.get("points") or []]:
        out.append("points[].title must be exactly the script's 4 point titles, in order: " +
                   " | ".join(p.get("title", "") for p in script.get("points") or []))
    if h.get("keyword") != script.get("keyword"):
        out.append(f"keyword must be {script.get('keyword')}.")
    tool = h.get("tool") or {}
    if len(tool.get("example") or []) != len(tool.get("columns") or []):
        out.append("tool.example must have one cell for each of tool.columns.")
    return out


def page_fix(pages: int) -> str | None:
    if pages > PAGES:
        return (f"The guide printed on {pages} pages; it must fit exactly 3. Shorten the longest fields: concept.text "
                "to 70 words, science evidence to 2 lines each, worked_example.text to 50 words, get_help.first_session "
                "to one sentence.")
    return None
