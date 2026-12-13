"""
Growth Studio, step 6: the free guide (growth-studio-kit/phase-1/P1-06). The approved script's 4th point becomes a
branded 2-3 page PDF the counsellor shares with people who comment the keyword. Pure helpers here; endpoints in
handouts_api.py; PDF in handout_pdf.py.
"""
from __future__ import annotations

from . import crisis, handout_pdf

MIN_PAGES, MAX_PAGES = 2, 3


def generation_inputs(topic, script: dict, language: str) -> dict:
    return {"topic": topic.view(), "script": script, "language": language,
            **({"crisis_line": crisis.short_line(language)} if topic.sensitive else {})}


def guard_fields(h: dict, *, brand: dict, sensitive: bool, language: str) -> dict:
    """The guide's parts, named for the Ethics Guard. The next-step panel and the disclaimer are exactly what the PDF
    prints (the panel gets the crisis line from the register on a sensitive topic)."""
    ct = h.get("core_tool") or {}
    tool = [ct.get("heading", ""), ct.get("intro", ""), ct.get("text", ""), *(ct.get("items") or []),
            *(" ".join(map(str, r)) for r in ct.get("rows") or []),
            *(i for g in ct.get("groups") or [] for i in [g.get("title", ""), *(g.get("items") or [])])]
    return {"title": "\n".join([h.get("title", ""), h.get("promise", "")]),
            "why_now": " ".join(str(v) for v in (h.get("why_now") or {}).values()),
            "points": "\n".join(" ".join([p.get("title", ""), p.get("why", ""), p.get("how", ""), p.get("example", "")])
                                for p in h.get("points") or []),
            "core_tool": "\n".join(t for t in tool if t),
            "worked_example": "\n".join(" ".join(map(str, r)) for r in (h.get("worked_example") or {}).get("rows") or []),
            "plan": "\n".join(str(d.get("task", "")) for d in h.get("plan7") or []),
            "faq": "\n".join(f"{q.get('q', '')} {q.get('a', '')}" for q in h.get("faq") or []),
            "quick_win": h.get("quick_win", ""), "mistakes": "\n".join(h.get("mistakes") or []),
            "next_step_panel": handout_pdf.panel_body(h, sensitive, language) if h.get("cta_body") else "",
            "disclaimer": crisis.disclaimer(brand.get("display_name", ""), language)}


def extra_problems(h: dict, script: dict) -> list[str]:
    """The guide continues the reel: the same keyword and the same 4 point titles, in order (P1-06)."""
    out = []
    want = [str(p.get("title", "")).strip().lower() for p in script.get("points") or []]
    got = [str(p.get("title", "")).strip().lower() for p in h.get("points") or []]
    if got != want:
        out.append("points[].title must be exactly the script's 4 point titles, in order: " +
                   " | ".join(p.get("title", "") for p in script.get("points") or []))
    if h.get("keyword") != script.get("keyword"):
        out.append(f"keyword must be {script.get('keyword')}.")
    return out


def page_fix(pages: int) -> str | None:
    if pages > MAX_PAGES:
        return (f"The guide printed on {pages} pages; it must fit 2-3. Shorten: FAQ answers to one sentence, "
                "the worked example to 5 rows, intro text to one line (about 900 words in total).")
    if pages < MIN_PAGES:
        return "The guide printed on 1 page; it must fill 2-3. Make the core tool and the worked example fuller."
    return None
