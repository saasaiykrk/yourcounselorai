"""Edit lists (owner, 24 December 2026): the counsellor's own shot list for a long video, one line per moment:

    spoken words | TYPE | what appears | search words or image prompt | backup | seconds

TYPE is TEXT, FACE, STOCK, IMAGE, DRAW or CHAT. Plain code reads the list: no AI and no tokens. Each line is found in
the recording by its spoken words (in order, tolerant of Hinglish spelling), then turned into a graphic, a slow zoom,
a quiet stretch or a held pause. The words on screen are the counsellor's own (the Ethics Guard still reads them in
the worker); crisis numbers and websites are shown only if they are in the approved register (CLAUDE.md rule 8).

Step 1 draws text, cards, source lines, notes, big numbers, crossed-out words, word-by-word lines, lists, the end
screen, the helpline card, chat bubbles and every FACE direction. Charts (bars, lines, dials...) and pictures
Charts and simple drawings (Step 2) come from charts.py; STOCK, IMAGE and other DRAW lines are listed as "later"
in the report, and the speaker stays on screen there.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from . import charts
from .translit import word as roman

TYPES = ("TEXT", "FACE", "STOCK", "IMAGE", "DRAW", "CHAT")
MAX_ROWS = 300
MAX_CHARS = 40_000
MAX_SECONDS = 20.0
SEARCH_AHEAD = 900                # words searched after the previous match
CHART = re.compile(r"\b(bars?|curve|dial|slider|scale from|clock hand|boxes|tally|arrows?|columns?|rows|dots|"
                   r"lines? (?:rise|rises|goes|go|falls|moves)|two lines|a line (?:that|goes|rises|falls)|"
                   r"heartbeat|page called|speech bubble|calendar line|circle:|two paths|two pairs|unrolls|"
                   r"returns|lights up|move under|fall off|turns the other way|becomes thick|disappear|"
                   r"numbers? side by side|two numbers|two cards|plain boxes|pointing away)\b", re.I)
DESCRIBES = re.compile(r"^(a|an|the|one|two|three|four|five|many|several)\b", re.I)


@dataclass
class Row:
    n: int                        # line number in the list (1-based)
    spoken: str
    kind: str
    what: str
    search: str = ""
    backup: str = ""
    seconds: float = 4.0


@dataclass
class Placed:
    row: Row
    first: int                    # word indexes in the recording (source words)
    last: int


@dataclass
class Directions:
    """What the pipeline does with a list: graphics in output time, slow zooms, music-free and effect-free
    stretches, pauses kept, plus the report."""
    graphics: list[dict] = field(default_factory=list)
    slow_zooms: list[tuple[float, float]] = field(default_factory=list)
    no_music: list[tuple[float, float]] = field(default_factory=list)
    no_effects: list[tuple[float, float]] = field(default_factory=list)
    report: dict = field(default_factory=dict)


class EditListError(ValueError):
    pass


def _none(v: str) -> str:
    v = v.strip()
    if len(v) > 1 and v[0] == v[-1] == '"' and v.count('"') == 2:   # a cell wrapped in quotes, not quoted words
        v = v[1:-1].strip()
    v = v.replace('""', '"')                                          # spreadsheet-style doubled quotes
    return "" if v.lower() in ("", "none", "-", "n/a") else v


def parse(text: str) -> list[Row]:
    """The list's rows. Lines starting with # and lines that aren't rows are skipped. Raises EditListError when no
    row is usable or the list is too long."""
    if len(text) > MAX_CHARS:
        raise EditListError(f"The edit list is too long (at most {MAX_CHARS:,} characters).")
    rows: list[Row] = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 3 or cells[1].upper() not in TYPES or not cells[0].strip().strip('"'):
            continue
        try:
            secs = float(cells[5]) if len(cells) > 5 and cells[5] else 4.0
        except ValueError:
            secs = 4.0
        rows.append(Row(n, cells[0].strip().strip('"').replace('""', '"'), cells[1].upper(), _none(cells[2]),
                        _none(cells[3]) if len(cells) > 3 else "", _none(cells[4]) if len(cells) > 4 else "",
                        max(1.0, min(MAX_SECONDS, secs))))
        if len(rows) > MAX_ROWS:
            raise EditListError(f"The edit list has too many lines (at most {MAX_ROWS}).")
    if not rows:
        raise EditListError("No edit lines found. Each line is: spoken words | TYPE | what appears | ... | seconds")
    return rows


# --- finding each line in the recording -------------------------------------------------------------------------

def key(token: str) -> str:
    """A spelling-tolerant key: Roman letters, lower case, long vowels and common Hinglish variants folded."""
    t = re.sub(r"[^\w]+", "", roman(token).lower())
    for a, b in (("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("w", "v"), ("ph", "f"),
                 ("z", "j"), ("q", "k"), ("y", "i")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t)


def _same(a: str, b: str) -> bool:
    return a == b or (len(a) > 2 and len(b) > 2 and SequenceMatcher(None, a, b).ratio() >= 0.75)


def _score(cue: list[str], said: list[str], at: int) -> tuple[float, int]:
    """How well `cue` matches the words from `at` (in order, a word may be skipped), and the last word used."""
    j, hits, last = at, 0, at
    for c in cue:
        for k in range(j, min(j + 3, len(said))):
            if _same(c, said[k]):
                hits, last, j = hits + 1, k, k + 1
                break
    return hits / len(cue), last


def locate(rows: list[Row], words: list) -> tuple[list[Placed], list[Row]]:
    """Each row's words in the recording, in list order. Rows not found are returned separately (nothing shown)."""
    said = [key(w.text) for w in words]
    placed, missing, pos = [], [], 0
    for r in rows:
        cue = [k for k in (key(t) for t in r.spoken.split()) if k]
        if not cue:
            missing.append(r)
            continue
        need = 1.0 if len(cue) == 1 else (0.6 if len(cue) <= 3 else 0.5)
        best = None
        for at in range(pos, min(len(said), pos + SEARCH_AHEAD)):
            if not _same(cue[0], said[at]) and (len(cue) < 3 or not _same(cue[1], said[at])):
                continue
            score, last = _score(cue, said, at)
            if score >= need and (best is None or score > best[0] + 0.15):
                best = (score, at, last)
                if score == 1.0:
                    break
        if best is None:
            missing.append(r)
            continue
        placed.append(Placed(r, best[1], best[2]))
        pos = best[2] + 1
    return placed, missing


# --- what each line becomes ---------------------------------------------------------------------------------------

_CAPS = re.compile(r"\b[A-Z0-9][A-Z0-9%'’.,!?\-]*(?![a-z])(?:\s+[A-Z0-9][A-Z0-9%'’.,!?\-]*(?![a-z]))*")


def _unquote(t: str) -> str:
    """Outer quotes only when the whole text is one quotation ("Tell me." Then be quiet keeps its quotes)."""
    t = t.strip()
    if len(t) > 1 and t[0] in "\"“" and t[-1] in "\"”" and sum(t.count(c) for c in "\"“”") == 2:
        return t[1:-1].strip()
    return t


def _quoted(s: str) -> list[str]:
    return [q.strip() for q in re.findall(r"[\"“”]([^\"“”]{1,120})[\"“”]", s) if q.strip()]


def _after(s: str, label: str) -> str:
    m = re.search(label + r"\s*:?\s*(.+)$", s, re.I)
    return m.group(1).strip().rstrip(".") if m else ""


def _clean_helpline(text: str, allowed_numbers: set[str]) -> tuple[str, int]:
    """Keeps only parts whose numbers are in the crisis register; websites aren't in it, so they go. Returns the
    text and how many parts were removed."""
    text = re.sub(r"(?i)keep it for \d+ seconds\.?", "", text)
    parts = [p.strip() for p in re.split(r"(?<=[.])\s+|\.\s*Below it:\s*", text) if p.strip()]
    kept, removed = [], 0
    for p in parts:
        p = re.sub(r"(?i)^below it:\s*", "", p).strip()
        nums = re.findall(r"\d[\d-]{2,}", p)
        sites = re.findall(r"[a-z0-9-]+\.(?:com|org|in|net|gov)\b", p, re.I)
        if sites or any(n not in allowed_numbers for n in nums):
            removed += 1
            continue
        kept.append(p.rstrip("."))
    return ". ".join(kept), removed


def is_helpline(what: str) -> bool:
    """A helpline card: it shows only numbers from the crisis register (rule 8)."""
    low = what.lower()
    return (low.startswith("clean card") or "tele manas" in low or "findahelpline" in low or "helpline" in low
            or bool(re.search(r"\d{3}[\d\s-]{4,}", what)))


def text_graphic(what: str, spoken_words: list[str], brand_name: str, allowed_numbers: set[str]) -> dict | None:
    """A TEXT line's graphic as {"component", "props"}; None when it is a chart (Step 2)."""
    w = what.strip()
    low = w.lower()
    if low.startswith("end screen"):
        m = re.search(r"title\s*[\"“](.+?)[\"”]", w)
        return {"component": "end_screen", "props": {"title": m.group(1) if m else ""}}
    if low.startswith("clean card") or "tele manas" in low or "findahelpline" in low:
        text, removed = _clean_helpline(_after(w, "clean card") or w, allowed_numbers)
        return {"component": "helpline", "props": {"text": text}, "removed": removed} if text else None
    if "name strip" in low:
        role = w.rsplit(",", 1)[-1].strip().rstrip(".") if "," in w else ""
        return {"component": "lower_third", "props": {"name": brand_name, "role": role}}
    m = re.match(r"(?i)card\s*(\d+)\s*(,\s*larger)?\s*:\s*(.+)$", w)
    if m and not CHART.search(m.group(3)):
        body, src = m.group(3).strip(), ""
        if re.search(r"(?i)small source line", body):
            body, src = re.split(r"(?i)\.?\s*small source line\s*:\s*", body, maxsplit=1)
        if "crossed out" in body.lower():
            return _crossed(body, label=m.group(1))
        props = {"label": m.group(1), "text": _unquote(body.strip()), "large": bool(m.group(2))}
        if src:
            props["source"] = src.strip().rstrip(".")
        return {"component": "card", "props": props}
    if m:
        return None
    if "source line" in low:
        src = _after(w, "source line")
        lead = w[:low.index("source line")].strip().rstrip(".").strip()
        props = {"text": src}
        if lead and not lead.lower().startswith("small"):
            props["lead"] = lead
        return {"component": "source", "props": props}
    if low.startswith("small note") or low.startswith("note:"):
        return {"component": "note", "props": {"text": _after(w, "note")}}
    if "word by word" in low:
        return {"component": "word_by_word", "props": {"words": spoken_words}}
    m = re.match(r"(?i)(left|right) card\s*:\s*(.+)$", w)
    if m:
        head, _, rest = m.group(2).partition(".")
        return {"component": "card", "props": {"side": m.group(1).lower(), "text": head.strip(),
                                               "sub": _unquote(rest.strip())}}
    if "crossed out" in low or "line through" in low:
        return _crossed(w)
    m = re.match(r"^(\d[\d,.]*%?)\s+in large\s+(\w+)\s+numbers?\.?\s*(.*)$", w, re.I)
    if m:
        return {"component": "big_number", "props": {"value": m.group(1), "colour": m.group(2).lower(),
                                                     "side": _after(m.group(3), "small")}}
    if CHART.search(w):
        return None
    m = re.match(r"(?i)(?:two|three|four|five)\s+(?:words?|questions?|labels?)(?: appear)?\s*:\s*(.+)$", w)
    if m:
        items = [re.sub(r"(?i)^and\s+", "", x).strip(" .") for x in re.split(r",\s*|(?<=\?)\s+|\s+and\s+", m.group(1))]
        items = [x for x in items if x]
        return {"component": "steps", "props": {"items": items[:5], "plain": True}}
    nums = re.findall(r"(?:^|\s)\d\.\s*([^0-9]+?)(?=\s+\d\.|$)", w)
    if len(nums) >= 2:
        return {"component": "steps", "props": {"items": [x.strip(" .") for x in nums][:5]}}
    alone = "alone" in low or "plain dark" in low or "plain white" in low
    q = _quoted(w)
    if q and not low.startswith("the line"):
        return {"component": "line", "props": {"text": q[0], "full": alone}}
    m = re.match(r"(?i)the line appears alone:\s*(.+)$", w)
    if m:
        return {"component": "line", "props": {"text": m.group(1).strip(), "full": True}}
    m = re.match(r"(?i)one line in a plain box:\s*(.+)$", w)
    if m:
        return {"component": "card", "props": {"text": _unquote(m.group(1))}}
    m = re.match(r"(?i)a plain question card:\s*(.+)$", w)
    if m:
        return {"component": "card", "props": {"text": m.group(1).strip()}}
    caps = [c.strip(" .,") for c in _CAPS.findall(w) if sum(ch.isalpha() for ch in c) >= 2]
    if caps and sum(len(c) for c in caps) >= 4:
        return {"component": "line", "props": {"text": ". ".join(caps), "full": alone}}
    if DESCRIBES.match(w):                    # "A blank page with one empty line": a picture to draw (Step 2)
        return None
    if len(w) <= 90 and not re.search(r"(?i)\b(appear|show|move|become|fill|turn)s?\b", w):
        return {"component": "line", "props": {"text": w.rstrip("."), "full": alone}}
    return None


def _crossed(w: str, label: str | None = None) -> dict:
    """"X is crossed out. Y stays" · "X is crossed out. Below it: Y" · "X, then the word Y is crossed out" ·
    "The words X are written, then crossed out" · "X. Then a line through it"."""
    def clean(t: str) -> str:
        return t.strip().strip(".").strip().strip('"“”').strip()
    props = {"text": "", "strike": "", "stays": "", "label": label or ""}
    m = re.search(r"(?i)^(.+?),?\s+then the word\s+(.+?)\s+is crossed out", w)
    if m:
        props.update(text=clean(m.group(1)), strike=clean(m.group(2)))
        return {"component": "crossed", "props": props}
    m = re.search(r"(?i)^the words?\s+(.+?)\s+(?:are|is) written,?\s+then crossed out", w)
    if m:
        t = clean(m.group(1))
        props.update(text=t, strike=t)
        return {"component": "crossed", "props": props}
    m = re.search(r"(?i)^(.+?)\.?\s+then a line through it", w)
    if m:
        t = clean(m.group(1))
        props.update(text=t, strike=t)
        return {"component": "crossed", "props": props}
    m = re.search(r"(?i)^(.+?)\s+is crossed out\.?\s*(?:below it\s*:\s*(.+)|(.+?)\s+stays\.?)?$", w)
    if m:
        t = clean(m.group(1))
        props.update(text=t, strike=t, stays=clean(m.group(2) or m.group(3) or ""))
    return {"component": "crossed", "props": props}


def _span(edl, a: int, b: int) -> tuple[float, float] | None:
    s, e = edl.to_output_time(edl.words[a].start), edl.to_output_time(edl.words[b].end)
    if s is None:
        for i in range(a, b + 1):
            s = edl.to_output_time(edl.words[i].start)
            if s is not None:
                break
    if s is None:
        return None
    return s, (e if e is not None else s + 1.0)


def keep_pauses(rows_placed: list[Placed], words: list) -> list[tuple[float, float]]:
    """Source-time stretches whose pauses must stay ("Hold through the pause", "Silence before it", "Stay ...")."""
    out = []
    for p in rows_placed:
        low = p.row.what.lower()
        if re.search(r"hold|pause|silence|stay on it|stay through", low):
            s = words[p.first].start - (1.5 if "silence before" in low else 0.0)
            out.append((max(0.0, s), words[p.first].start + p.row.seconds))
    return out


def directions(rows: list[Row], placed: list[Placed], missing: list[Row], edl, brand_name: str = "",
               allowed_numbers: set[str] | None = None) -> Directions:
    """Turns the placed rows into graphics and FACE directions in the edited video's time."""
    allowed = allowed_numbers or set()
    d = Directions()
    dur = edl.output_duration()
    later = {"chart": 0, "stock": 0, "image": 0, "draw": 0}
    done = removed = 0
    starts = []
    for p in placed:
        sp = _span(edl, p.first, p.last)
        starts.append(sp[0] if sp else None)
    for i, p in enumerate(placed):
        s = starts[i]
        if s is None:
            continue
        nxt = next((t for t in starts[i + 1:] if t is not None), None)
        e = min(s + p.row.seconds, dur + 15.0)
        if nxt is not None and p.row.kind != "FACE":
            e = min(e, max(nxt - 0.05, s + 1.2))
        kind, low = p.row.kind, p.row.what.lower()
        if kind == "FACE":
            if "zoom" in low:
                d.slow_zooms.append((round(s, 2), round(min(e, dur), 2)))
            if "no music" in low:
                d.no_music.append((round(s, 2), round(min(s + p.row.seconds, dur), 2)))
            if "no effects" in low or "no music" in low:
                d.no_effects.append((round(s, 2), round(min(s + p.row.seconds, dur), 2)))
            done += 1
            continue
        if kind == "DRAW":                     # simple drawings we can make from shapes (a page, a speech bubble)
            c = charts.parse(p.row.what)
            if c and c["component"] != "labels":
                d.graphics.append({**c, "start": round(s, 2), "end": round(e, 2)})
                done += 1
                continue
        if kind in ("STOCK", "IMAGE", "DRAW"):
            later[kind.lower()] += 1
            continue
        if kind == "CHAT":
            d.graphics.append({"component": "chat", "start": round(s, 2), "end": round(e, 2), "props": {"count": 4}})
            done += 1
            continue
        said = [edl.words[k].text for k in range(p.first, min(len(edl.words), p.first + 40))]
        for k, t in enumerate(said):           # the spoken line: up to its sentence end
            if t.rstrip()[-1:] in ".?!।" and k >= len(p.row.spoken.split()) - 1:
                said = said[:k + 1]
                break
        g = text_graphic(p.row.what, said, brand_name, allowed)
        if g is None and not is_helpline(p.row.what):  # a refused helpline card shows nothing, not even its words
            g = charts.parse(p.row.what)
        if g is None:
            later["chart"] += 1
            continue
        removed += g.pop("removed", 0)
        if g["component"] == "end_screen":
            e = s + p.row.seconds
        if g["component"] == "word_by_word":
            g["props"]["times"] = [round(edl.to_output_time(edl.words[k].start) or s, 2)
                                   for k in range(p.first, p.first + len(said))]
        d.graphics.append({**g, "start": round(s, 2), "end": round(e, 2)})
        done += 1
    d.report = {"rows": len(rows), "placed": len(placed), "done": done, "later": later,
                "not_found": [r.n for r in missing][:50], "helpline_parts_removed": removed, "ai_tokens": 0}
    return d
