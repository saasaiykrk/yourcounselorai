"""The AI editor brain (handover §8, §14–16): decides which words to emphasise, where graphics help, which caption
style and how much movement, from the meaning of what was said.

Two planners give the same plan shape:
- `rule_plan`: deterministic, free, always available (questions, numbers, lists, hook, emphasis).
- `ai_plan`: the admin's active model (Gemini) via the Growth Studio skill `reel-editor`; its answer refers to WORD
  INDEXES, never times, and is validated: every on-screen word must have been spoken, every number must have been
  said, components must suit the preset, density follows the intensity. Anything failing is dropped; if the AI is
  unavailable or unusable, the rule plan is used.
Every on-screen text and the post caption then pass the Ethics Guard (a callable; app/growth/guard.py in production).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from .edl import EDL, norm
from .graphics import COMPONENTS, FULL_SCREEN, TEXT_FIELDS

INTENSITIES = ("natural", "dynamic", "viral")
END_CARD_SECONDS = 2.5
PER_MINUTE = {"natural": 2, "dynamic": 4, "viral": 7}          # graphics per minute, at most
PUNCH = {"natural": 1.0, "dynamic": 1.06, "viral": 1.10}       # jump-cut zoom on every other segment


@dataclass(frozen=True)
class Preset:
    name: str
    caption: str
    components: tuple[str, ...]
    hook_title: bool = True
    punch: bool = True


PRESETS: dict[str, Preset] = {
    "clean_expert": Preset("clean_expert", "highlight",
                           ("title", "keyword", "steps", "definition", "question", "counter", "progress")),
    "calm_counsellor": Preset("calm_counsellor", "luxury", ("title", "quote", "steps", "question"), punch=False),
    "dynamic_viral": Preset("dynamic_viral", "pop", ("title", "keyword", "counter", "progress", "steps",
                                                      "comparison", "question", "callout")),
    "motion_graphics": Preset("motion_graphics", "boxed", ("title", "counter", "progress", "steps", "comparison",
                                                           "definition", "callout", "keyword")),
    "minimal_luxury": Preset("minimal_luxury", "luxury", ("title", "quote"), punch=False),
    "documentary": Preset("documentary", "documentary", ("title", "definition", "counter", "progress", "callout")),
}

STOP = set("""a an the and or but if of to in on at for with from by is are was were be been being it its this that
these those i you he she we they me my your our their them his her as so not no do does did have has had can could
will would should just very really also than then there here what when where which who whom why how all any some
more most much many such only own same too into over out up down off about again once because while""".split())
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
                "eighty": 80, "ninety": 90, "hundred": 100}
ORDINALS = {"first": 1, "firstly": 1, "second": 2, "secondly": 2, "third": 3, "thirdly": 3, "fourth": 4,
            "fifth": 5, "finally": 9, "lastly": 9}


@dataclass
class Plan:
    caption_style: str
    emphasis: set[int] = field(default_factory=set)              # word indexes
    graphics: list[dict] = field(default_factory=list)           # {"component","from_word","to_word","props"}
    punch: float = 1.0
    post_caption: str = ""
    source: str = "rules"                                        # rules | ai
    dropped: int = 0                                             # AI items rejected by validation or the guard

    def to_json(self) -> dict:
        return {"caption_style": self.caption_style, "emphasis": sorted(self.emphasis), "graphics": self.graphics,
                "punch": self.punch, "post_caption": self.post_caption, "source": self.source,
                "dropped": self.dropped}


def sentences(edl: EDL) -> list[list[int]]:
    """Kept word indexes grouped into sentences (punctuation or a pause over 0.6 s)."""
    index = {id(w): i for i, w in enumerate(edl.words)}
    out, cur, last_end = [], [], None
    for w, s, e in edl.kept_words():
        if cur and last_end is not None and s - last_end > 0.6:
            out.append(cur)
            cur = []
        cur.append(index[id(w)])
        last_end = e
        if w.text.rstrip()[-1:] in ".?!।":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _num(token: str) -> float | None:
    t = norm(token).rstrip("%")
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return float(t)
    return float(NUMBER_WORDS[t]) if t in NUMBER_WORDS else None


def _text(edl: EDL, a: int, b: int) -> str:
    return " ".join(w.text for w in edl.words[a:b + 1]).strip(" ,;:")


def _clean(text: str) -> str:
    return text.strip().strip(" ,;:.!").strip()


def rule_plan(edl: EDL, preset: Preset, intensity: str) -> Plan:
    plan = Plan(preset.caption, punch=PUNCH[intensity] if preset.punch else 1.0)
    sents = sentences(edl)
    allowed = set(preset.components)
    for k, sent in enumerate(sents):
        content = [i for i in sent if norm(edl.words[i].text) not in STOP and len(norm(edl.words[i].text)) >= 5]
        if content and (intensity != "natural" or k % 2 == 0):
            plan.emphasis.add(max(content, key=lambda i: len(edl.words[i].text)))
    if not sents:
        return plan
    words = edl.words
    used: set[int] = set()

    def add(component, a, b, props):
        if component in allowed and not (set(range(a, b + 1)) & used):
            plan.graphics.append({"component": component, "from_word": a, "to_word": b, "props": props})
            used.update(range(a, b + 1))

    sent_of = {i: k for k, sent in enumerate(sents) for i in sent}
    # Lists first: "first … second … third …" → numbered steps, each shown when it is said.
    marks = [i for sent in sents for i in sent if norm(words[i].text) in ORDINALS]
    if len(marks) >= 2:
        items = [_clean(" ".join(words[x].text for x in sents[sent_of[mk]] if x > mk
                                 and norm(words[x].text) not in STOP)[:28]) for mk in marks[:5]]
        if all(items):
            add("steps", marks[0], sents[sent_of[marks[min(4, len(marks) - 1)]]][-1],
                {"items": items, "times_words": marks[:5]})
    for k, sent in enumerate(sents):
        a, b = sent[0], sent[-1]
        if words[b].text.rstrip().endswith("?") and len(sent) <= 10:
            add("question", a, b, {"text": _clean(_text(edl, a, b))})   # an opening question is the hook
            continue
        if k == 0 and preset.hook_title and intensity != "natural":
            first = sent[:6]
            add("title", first[0], first[-1], {"text": _clean(_text(edl, first[0], first[-1]))})
            continue
        for j, i in enumerate(sent):
            v = _num(words[i].text)
            if v is None or v == 0:
                continue
            nxt = norm(words[sent[j + 1]].text) if j + 1 < len(sent) else ""
            if words[i].text.endswith("%") or nxt in ("percent", "per", "%"):
                add("progress", i, min(b, sent[min(j + 1, len(sent) - 1)]), {"value": v, "label": f"{v:g}%"})
            elif v >= 2:
                label = " ".join(words[x].text for x in sent[j + 1:j + 3]) if j + 1 < len(sent) else ""
                add("counter", i, min(b, i + 2), {"value": v, "label": _clean(label)})
            break
    return plan


# --- validation of an AI plan ------------------------------------------------------------------------------
def _spoken(text: str, spoken: str) -> bool:
    toks = [norm(t) for t in text.split() if norm(t)]
    return bool(toks) and " ".join(toks) in spoken


def validate(raw: dict, edl: EDL, preset: Preset, intensity: str, duration: float) -> tuple[Plan, int]:
    n = len(edl.words)
    spoken = " " + " ".join(norm(w.text) for w in edl.words if norm(w.text)) + " "
    numbers = {_num(w.text) for w in edl.words} - {None}
    plan = Plan(preset.caption, punch=PUNCH[intensity] if preset.punch else 1.0, source="ai")
    dropped = 0
    plan.emphasis = {int(i) for i in raw.get("emphasis", []) if isinstance(i, int) and 0 <= i < n}
    limit = max(1, round(PER_MINUTE[intensity] * max(duration, 15) / 60))
    for g in raw.get("graphics", [])[: limit * 2]:
        comp, props = g.get("component"), g.get("props") or {}
        a, b = g.get("from_word"), g.get("to_word")
        ok = (comp in COMPONENTS and comp in preset.components and isinstance(a, int) and isinstance(b, int)
              and 0 <= a <= b < n and len(plan.graphics) < limit)
        if ok:
            for f in TEXT_FIELDS.get(comp, []):
                vals = props.get(f)
                vals = vals if isinstance(vals, list) else [vals]
                if any(not isinstance(v, str) or not _spoken(v, spoken) for v in vals):
                    ok = False
            if comp in ("counter", "progress"):
                try:
                    ok = ok and float(props.get("value")) in numbers      # only numbers that were said
                except (TypeError, ValueError):
                    ok = False
        if ok:
            plan.graphics.append({"component": comp, "from_word": a, "to_word": b, "props": props})
        else:
            dropped += 1
    cap = raw.get("post_caption")
    plan.post_caption = cap.strip()[:600] if isinstance(cap, str) else ""
    return plan, dropped


def _guarded(plan: Plan, guard: Callable[[dict], bool] | None) -> Plan:
    if guard is None:
        return plan
    kept = []
    for g in plan.graphics:
        texts = []
        for f in TEXT_FIELDS.get(g["component"], []):
            v = g["props"].get(f)
            texts += v if isinstance(v, list) else ([v] if v else [])
        if not texts or guard({"on_screen": " · ".join(map(str, texts))}):
            kept.append(g)
        else:
            plan.dropped += 1
    plan.graphics = kept
    if plan.post_caption and not guard({"caption": plan.post_caption}):
        plan.post_caption = ""
        plan.dropped += 1
    return plan


def make_plan(edl: EDL, preset_name: str = "clean_expert", intensity: str = "dynamic", *,
              ai: Callable[[dict], dict] | None = None, guard: Callable[[dict], bool] | None = None) -> Plan:
    preset = PRESETS.get(preset_name, PRESETS["clean_expert"])
    if intensity not in INTENSITIES:
        intensity = "dynamic"
    duration = edl.output_duration()
    plan = None
    if ai is not None and edl.words:
        sents = sentences(edl)
        try:
            raw = ai({"words": [[i, edl.words[i].text] for s in sents for i in s],
                      "sentences": [[s[0], s[-1]] for s in sents], "preset": preset.name, "intensity": intensity,
                      "components": list(preset.components), "max_graphics": max(1, round(
                          PER_MINUTE[intensity] * max(duration, 15) / 60)), "duration_seconds": round(duration)})
            plan, dropped = validate(raw or {}, edl, preset, intensity, duration)
            plan.dropped = dropped
        except Exception:                      # the model failed: the free planner takes over
            plan = None
    if plan is None or (not plan.graphics and not plan.emphasis):
        plan = rule_plan(edl, preset, intensity)
    return _guarded(plan, guard)


def timed_graphics(plan: Plan, edl: EDL, end_card: dict | None = None) -> list[dict]:
    """Plan items in output time. A graphic shows from its first word to its last (at least 1.6 s, at most 5 s);
    full-screen cards at most 3 s. The end card follows the last word for END_CARD_SECONDS."""
    out = []
    dur = edl.output_duration()
    for g in plan.graphics:
        s = edl.to_output_time(edl.words[g["from_word"]].start)
        e = edl.to_output_time(edl.words[g["to_word"]].end)
        if s is None or e is None:
            continue
        cap = 3.0 if g["component"] in FULL_SCREEN else 5.0
        e = min(max(e + 0.3, s + 1.6), s + cap, dur)
        props = dict(g["props"])
        if "times_words" in props:
            props["times"] = [edl.to_output_time(edl.words[i].start) or s for i in props.pop("times_words")]
        out.append({"component": g["component"], "start": round(s, 2), "end": round(e, 2), "props": props})
    if end_card:                                   # after the last word: render.py holds the final frame
        out.append({"component": "end_card", "start": round(dur, 2), "end": round(dur + END_CARD_SECONDS, 2),
                    "props": end_card})
    return out


def zooms(plan: Plan, edl: EDL) -> list[float]:
    """Punch in on every other kept segment that lasts at least 1.2 s (jump cuts feel intentional)."""
    if plan.punch <= 1.0:
        return [1.0] * len(edl.keeps())
    out, alt = [], False
    for s, e in edl.keeps():
        if e - s >= 1.2:
            out.append(plan.punch if alt else 1.0)
            alt = not alt
        else:
            out.append(1.0)
    return out
