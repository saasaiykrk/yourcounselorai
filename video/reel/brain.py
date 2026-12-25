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

from . import icons, vibes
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


def preset_for(name: str | None) -> tuple[Preset, vibes.Vibe]:
    """A vibe (vibes.py) or one of the first six style names; both give a Preset and the Vibe."""
    v = vibes.get(name)
    if name in PRESETS:
        return PRESETS[name], v
    return Preset(v.key, v.caption, v.components, punch=v.punch), v


# Words that make a promise or a claim: never on screen as a headline (the guard checks the rest).
CLAIMS = re.compile(r"\b(guarantee\w*|cure[sd]?|curing|permanent\w*|instant\w*|proven|miracle\w*|best|"
                    r"number one|no\.? ?1|#1|always works|never fails?|100 ?%|forever|overnight|secret formula)\b",
                    re.I)
HEADLINE_WORDS, HEADLINE_CHARS = 5, 32
SCENE_MIN, SCENE_MAX, SCENE_GAP = 1.4, 2.6, 1.6      # seconds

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
    scenes: list[dict] = field(default_factory=list)             # {"from_word","to_word","icon","headline"}
    topic: str = ""                                              # the stage title
    filled: int = 0                                              # items the free planner added

    def to_json(self) -> dict:
        return {"caption_style": self.caption_style, "emphasis": sorted(self.emphasis), "graphics": self.graphics,
                "punch": self.punch, "post_caption": self.post_caption, "source": self.source,
                "dropped": self.dropped, "scenes": self.scenes, "topic": self.topic, "filled": self.filled}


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
    """Every word was said (the AI may shorten or reorder a phrase, never add a word)."""
    toks = [norm(t) for t in text.split() if norm(t)]
    said = set(spoken.split())
    return bool(toks) and all(t in said for t in toks)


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
    for sc in raw.get("scenes", []) or []:
        if not isinstance(sc, dict):
            dropped += 1
            continue
        a, b = sc.get("from_word"), sc.get("to_word")
        head, icon = sc.get("headline"), icons.find(sc.get("icon") if isinstance(sc.get("icon"), str) else None)
        ok = (isinstance(a, int) and isinstance(b, int) and 0 <= a <= b < n and icon is not None
              and icon not in {x["icon"] for x in plan.scenes}             # never the same icon twice in a reel
              and headline_ok(head, numbers))
        if ok:
            plan.scenes.append({"from_word": a, "to_word": b, "icon": icon, "headline": head.strip()})
        else:
            dropped += 1
    topic = raw.get("topic")
    plan.topic = topic.strip() if isinstance(topic, str) and headline_ok(topic, numbers, words=7, chars=44) else ""
    return plan, dropped


def headline_ok(text, numbers: set, words: int = HEADLINE_WORDS, chars: int = HEADLINE_CHARS) -> bool:
    """A short label (not necessarily the exact words said): short, no claims, no numbers that were not said."""
    if not isinstance(text, str) or not text.strip():
        return False
    t = text.strip()
    if len(t) > chars or len(t.split()) > words or CLAIMS.search(t):
        return False
    return all(float(x) in numbers for x in re.findall(r"\d+(?:\.\d+)?", t))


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
    scenes = []
    for sc in plan.scenes:
        if guard({"on_screen": sc["headline"]}):
            scenes.append(sc)
        else:
            plan.dropped += 1
    plan.scenes = scenes
    if plan.topic and not guard({"on_screen": plan.topic}):
        plan.topic = ""
        plan.dropped += 1
    if plan.post_caption and not guard({"caption": plan.post_caption}):
        plan.post_caption = ""
        plan.dropped += 1
    return plan


def _span(edl: EDL, a: int, b: int) -> tuple[float, float] | None:
    s = edl.to_output_time(edl.words[a].start)
    e = edl.to_output_time(edl.words[b].end)
    return None if s is None or e is None else (s, e)


def _busy(plan: Plan, edl: EDL) -> list[tuple[float, float]]:
    out = []
    for g in plan.graphics:
        sp = _span(edl, g["from_word"], g["to_word"])
        if sp:
            out.append((sp[0], min(sp[1] + 0.3, sp[0] + 5.0)))
    for sc in plan.scenes:
        sp = _span(edl, sc["from_word"], sc["to_word"])
        if sp:
            out.append((sp[0] - SCENE_GAP, sp[0] + SCENE_MAX + SCENE_GAP))
    return out


def scene_target(v: vibes.Vibe, intensity: str, duration: float) -> int:
    return max(1, round(v.scenes_per_minute * vibes.INTENSITY_SCALE[intensity] * max(duration, 15) / 60))


def rule_scenes(edl: EDL, plan: Plan, target: int) -> int:
    """Free planner: an icon scene on sentences that name something we have a clear picture for. The headline is
    the speaker's own key words. Adds scenes until `target`, never over a graphic or too close to another scene."""
    added = 0
    words = edl.words
    sents = sentences(edl)
    candidates = []
    for k, sent in enumerate(sents):
        # The sentence's main idea first: writing words ("write", "note", "list") only when nothing else matches,
        # so a reel isn't all pencils (owner, 25 Dec 2026).
        keyed = [i for i in sent if norm(words[i].text) in icons.SYNONYMS and norm(words[i].text) not in STOP]
        for i in sorted(keyed, key=lambda x: norm(words[x].text) in WEAK_ICON_WORDS):
            pos = sent.index(i)                       # the run of content words around the key word
            a = b = pos
            while a > 0 and pos - a < 2 and norm(words[sent[a - 1]].text) not in STOP \
                    and not words[sent[a - 1]].text.rstrip()[-1:] in ",.?!":
                a -= 1
            while b + 1 < len(sent) and b - a < 2 and norm(words[sent[b + 1]].text) not in STOP \
                    and not words[sent[b]].text.rstrip()[-1:] in ",.?!":
                b += 1
            head = " ".join(_clean(words[x].text).rstrip("?") for x in sent[a:b + 1]
                            if _num(words[x].text) is None)
            if head and len(head) <= HEADLINE_CHARS and not CLAIMS.search(head):
                candidates.append((k, i, sent[-1], head))
            break
    if not candidates:
        return 0
    stride = max(1, len(candidates) // max(1, target))       # spread scenes over the whole reel
    order = candidates[::stride] + [c for j, c in enumerate(candidates) if j % stride]
    for k, i, last, head in order:
        if len(plan.scenes) >= target:
            break
        if icons.find(norm(words[i].text)) in {x["icon"] for x in plan.scenes}:
            continue                                         # never the same icon twice in a reel
        sp = _span(edl, i, last)
        if sp is None or k == 0:                             # leave the opening line to the hook
            continue
        if any(a < sp[0] + SCENE_MAX and sp[0] < b for a, b in _busy(plan, edl)):
            continue
        plan.scenes.append({"from_word": i, "to_word": last, "icon": icons.find(norm(words[i].text)),
                            "headline": head})
        added += 1
    plan.scenes.sort(key=lambda sc: sc["from_word"])
    return added


WEAK_ICON_WORDS = {"write", "writing", "pen", "pencil", "note", "notes", "list", "journal", "diary", "read",
                   "reading", "book"}


def rule_topic(edl: EDL) -> str:
    """The opening line when it is short (often the hook), else its first key words."""
    sents = sentences(edl)
    if not sents:
        return ""
    first = _clean(_text(edl, sents[0][0], sents[0][-1]))
    if len(first) > 40:
        content = [i for i in sents[0] if norm(edl.words[i].text) not in STOP]
        first = _clean(" ".join(edl.words[i].text for i in content[:4]))
    return first if len(first) <= 44 and not CLAIMS.search(first) else ""


def make_plan(edl: EDL, preset_name: str = "clean_expert", intensity: str = "dynamic", *,
              ai: Callable[[dict], dict] | None = None, guard: Callable[[dict], bool] | None = None,
              notes: str = "", stage: bool = False) -> Plan:
    preset, vibe = preset_for(preset_name)
    if stage:                                  # the stage title already shows the hook: no title/question/keyword
        preset = Preset(preset.name, preset.caption, tuple(c for c in preset.components
                                                           if c not in ("title", "question", "keyword")),
                        hook_title=False, punch=preset.punch)
    if intensity not in INTENSITIES:
        intensity = "dynamic"
    duration = edl.output_duration()
    target = scene_target(vibe, intensity, duration)
    plan = None
    if ai is not None and edl.words:
        sents = sentences(edl)
        try:
            raw = ai({"words": [[i, edl.words[i].text] for s in sents for i in s],
                      "sentences": [[s[0], s[-1]] for s in sents], "preset": preset.name, "vibe": vibe.label,
                      "intensity": intensity, "components": list(preset.components), "max_graphics": max(1, round(
                          PER_MINUTE[intensity] * max(duration, 15) / 60)), "scenes_wanted": target,
                      "icon_words": icons.vocabulary(), "duration_seconds": round(duration),
                      "notes": (notes or "")[:500]})
            plan, dropped = validate(raw or {}, edl, preset, intensity, duration)
            plan.dropped = dropped
        except Exception:                      # the model failed: the free planner takes over
            plan = None
    if plan is None or (not plan.graphics and not plan.emphasis and not plan.scenes):
        plan = rule_plan(edl, preset, intensity)
    # Scenes must not sit on a graphic: AI scenes that overlap one are dropped.
    kept = []
    for sc in sorted(plan.scenes, key=lambda x: x["from_word"]):
        sp = _span(edl, sc["from_word"], sc["to_word"])
        trial = Plan(plan.caption_style, graphics=plan.graphics, scenes=kept)
        if sp and len(kept) < target and not any(a < sp[0] + SCENE_MAX and sp[0] < b for a, b in _busy(trial, edl)):
            kept.append(sc)
        else:
            plan.dropped += 1
    plan.scenes = kept
    if plan.source == "ai" and not plan.graphics:  # the AI's graphics were all unusable: the free planner fills in
        free = rule_plan(edl, preset, intensity)
        scene_spans = [sp for sc in kept if (sp := _span(edl, sc["from_word"], sc["to_word"]))]
        for g in free.graphics:
            sp = _span(edl, g["from_word"], g["to_word"])
            if sp and not any(a - 0.5 < sp[1] + 0.3 and sp[0] < a + SCENE_MAX + 0.5 for a, _ in scene_spans):
                plan.graphics.append(g)
                plan.filled += 1
    if len(plan.scenes) < target:
        plan.filled += rule_scenes(edl, plan, target)
    if not plan.topic:
        plan.topic = rule_topic(edl)
    return _guarded(plan, guard)


def timed_scenes(plan: Plan, edl: EDL) -> list[dict]:
    """Scenes in output time: from the key word, SCENE_MIN to SCENE_MAX seconds."""
    out, dur = [], edl.output_duration()
    for sc in plan.scenes:
        sp = _span(edl, sc["from_word"], sc["to_word"])
        if sp is None:
            continue
        s = sp[0]
        e = min(max(sp[1] + 0.2, s + SCENE_MIN), s + SCENE_MAX, dur)
        if e - s >= 0.8:
            out.append({"start": round(s, 2), "end": round(e, 2), "icon": sc["icon"], "headline": sc["headline"]})
    return out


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
