"""Charts and simple animations for edit lists (Step 2), drawn by libass with the captions: no extra renderer.
`parse(what)` reads an edit-list description ("Two bars: ANDAZA is short, ASLI ANUBHAV is taller") into a chart
spec; the components below draw it on a dark panel in the graphic zone. Numbers and labels come only from the
counsellor's own list; shapes that only show a trend (short/tall, up/down) carry no invented numbers.
"""
from __future__ import annotations

import math
import re

from .captions import _bgr, _ts, escape
from .graphics import COLOURS, POP, Brand, Place, _plain, _rect

GREY, DARK, WHITE = "7A8299", "0B0F1A", "FFFFFF"


# --- reading the description -----------------------------------------------------------------------------------

def _labels(text: str) -> list[str]:
    return [x.strip(" .\"“”") for x in re.split(r",\s*|\s+and\s+", text) if x.strip(" .\"“”")]


def _height(word: str, prev: float | None) -> float:
    w = word.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", w)
    if m:
        return max(0.05, min(1.0, float(m.group(1)) / 100))
    if "same" in w:                                   # "MISTAKES almost the same": barely changed
        return 0.5
    if "short" in w or "low" in w or "small" in w:
        return 0.3
    if "slightly" in w or "a little" in w:
        return 0.55
    if any(x in w for x in ("tall", "high", "big", "large")):
        return 0.85
    return 0.6


def _bars(m_text: str, low: str) -> dict:
    items = []
    if re.search(r"each a little taller", low):
        n = {"two": 2, "three": 3, "four": 4, "five": 5}.get(low.split()[0], 4)
        items = [{"label": "", "h": 0.3 + 0.15 * i} for i in range(n)]
        return {"component": "bars", "props": {"items": items, "stagger": True}}
    body = m_text.split(":", 1)[1] if ":" in m_text else m_text
    body = re.split(r"(?i)\.\s*stay", body)[0]
    prev = None
    for part in re.split(r",\s*(?=[A-Z])", body):
        part = part.strip(" .")
        m = re.match(r"([A-Z][A-Z0-9 '\-]*[A-Z0-9])\s*(.*)$", part)
        label, rest = (m.group(1).strip(), m.group(2)) if m else (part, "")
        pct = re.search(r"\d+%", part)
        if pct and label.endswith(pct.group(0).rstrip("%")):
            label = label[: -len(pct.group(0)) + 1].strip()
        h = _height(part if pct else (rest or part), prev)
        items.append({"label": label, "h": h, "value": pct.group(0) if pct else ""})
        prev = h
    stagger = "one by one" in low or "rise" in low
    if stagger and all(i["h"] == 0.6 for i in items):            # "Four bars rise one by one": equal, rising
        for k, i in enumerate(items):
            i["h"] = 0.45 + 0.12 * k
    return {"component": "bars", "props": {"items": items[:6], "stagger": stagger}}


def _trend(desc: str) -> str:
    d = desc.lower()
    if "falls, then climbs" in d or "falls then climbs" in d or ("falls" in d and "back up" in d):
        return "dip"
    if "small steps" in d:
        return "steps_down" if "down" in d else "steps_up"
    if "down clearly" in d:
        return "down_far"
    if "stays higher" in d or "stays" in d:
        return "flat_high"
    if "a little" in d:
        return "up_little"
    if "zigzag" in d or "heartbeat" in d:
        return "beat"
    if "flat" in d or "calm" in d:
        return "flat"
    if "down" in d or "falls" in d:
        return "down"
    return "up"


def _lines(w: str, low: str) -> dict:
    note = ""
    m = re.search(r"(?i)note:\s*(.+)$", w)
    if m:
        note, w = m.group(1).strip(" ."), w[: m.start()]
    labels_m = re.search(r"(?i)labels?:\s*(.+)$", w)
    series = []
    if "heartbeat" in low:
        series = [{"label": "", "trend": "beat"}, {"label": "", "trend": "flat"}]
    elif re.search(r"(?i)two lines (?:rise|go) (?:together|up)", w):
        names = _labels(w.split(":", 1)[1]) if ":" in w else ["", ""]
        series = [{"label": n, "trend": "up"} for n in names[:2]]
    elif re.search(r"(?i)two lines go down together", w):
        series = [{"label": "", "trend": "down"}, {"label": "", "trend": "down_end_same"}]
    elif re.search(r"(?i)^two lines\s*:", w):
        for part in re.split(r",\s*(?=[A-Z])", w.split(":", 1)[1]):
            mm = re.match(r"\s*([A-Z][A-Z0-9 '\-]*[A-Z0-9])\s*(.*)$", part)
            if mm:
                series.append({"label": mm.group(1).strip(), "trend": _trend(mm.group(2))})
    else:
        lab = ""
        mm = re.search(r":\s*([A-Z][A-Z0-9 '\-]+)\s*$", w)
        if mm:
            lab = mm.group(1).strip()
        series = [{"label": lab, "trend": _trend(w)}]
    props = {"series": series[:2]}
    if labels_m:
        props["labels"] = _labels(labels_m.group(1))[:2]
    if note:
        props["note"] = note
    return {"component": "lines", "props": props}


def parse(what: str) -> dict | None:
    """An edit-list description as {"component", "props"}, or None when it isn't a chart we know."""
    w = what.strip()
    low = w.lower()
    if re.search(r"\bbars?\b", low):
        return _bars(w, low)
    if "curve" in low:
        m = re.search(r"(?i)bottom labels?:\s*([^.]+(?:\.\d+)?[^.]*)", w)
        labels = _labels(m.group(1)) if m else []
        peak = re.search(r"(?i)top (?:is )?at\s*(\d+%?)", w)
        return {"component": "curve", "props": {"labels": labels[:5], "peak": peak.group(1) if peak else "",
                                                "lit": "lit" in low}}
    if re.search(r"\b(dial|slider)\b", low):
        nums = re.findall(r"(\d+)\s*%", w)
        return {"component": "slider", "props": {"from": int(nums[0]) if nums else 0,
                                                 "to": int(nums[1]) if len(nums) > 1 else 100,
                                                 "rest": int(nums[-1]) if nums else 50, "unit": "%"}}
    m = re.search(r"(?i)scale from (\d+) to (\d+)", w)
    if m:
        return {"component": "slider", "props": {"from": int(m.group(1)), "to": int(m.group(2)), "rest": None,
                                                 "unit": "", "ticks": True}}
    if "clock hand" in low:
        return {"component": "clock", "props": {}}
    m = re.search(r"(?i)(\d+)\s+small boxes", w)
    if m:
        first = re.search(r"(?i)first (\d+) are dark", w)
        return {"component": "boxes", "props": {"n": min(120, int(m.group(1))),
                                                "first": int(first.group(1)) if first else 0,
                                                "spread": "spread" in low, "fill": "fill" in low or "spread" in low}}
    if low.startswith("tally"):
        return {"component": "tally", "props": {}}
    if "arrow" in low:
        return _arrows(w, low)
    if re.search(r"(?i)(three|four|two) columns\s*:", w):
        return {"component": "table", "props": {"columns": _labels(w.split(":", 1)[1])[:4], "rows": []}}
    m = re.search(r"(?i)rows fill in\.\s*(\w[\w ]*?) shows ([\d, ]+)\.\s*the last column shows (\w+)", w)
    if m:
        vals = [v.strip() for v in m.group(2).split(",") if v.strip()]
        return {"component": "table", "props": {"columns": [], "rows": [["", v, m.group(3)] for v in vals],
                                                "highlight": m.group(1).strip()}}
    if "dots" in low:
        colour = next((c for c in COLOURS if c in low and c not in ("white", "grey")), "yellow")
        one = bool(re.search(r"(?i)\b(one|the) (\w+ )?dot\b|one of them", w))
        return {"component": "dots", "props": {"colour": colour, "one": one, "grey": "grey" in low}}
    if re.search(r"(?i)a circle\s*:", w):
        return {"component": "cycle", "props": {"items": [re.sub(r"(?i)^back to\s+", "", x)
                                                          for x in _labels(w.split(":", 1)[1])][:5]}}
    m = re.search(r"(?i)two paths\.\s*([^:]+):\s*([^.]+(?:\.[^A-Z]*)?)\.\s*([^:]+):\s*(.+)$", w)
    if m:
        return {"component": "paths", "props": {"a": m.group(1).strip(), "a_text": m.group(2).strip(" ."),
                                                "b": m.group(3).strip(), "b_text": m.group(4).strip(" .")}}
    if re.search(r"(?i)two (?:plain )?(?:dark )?cards side by side|as two plain boxes|^two cards\s*:", w):
        return _two_cards(w, low)
    m = re.search(r"(?i)two numbers.*?:\s*(\d+)\s+and\s+(\d+)", w)
    if m:
        return {"component": "pair", "props": {"a": m.group(1), "b": m.group(2), "a_label": "", "b_label": ""}}
    m = re.search(r"(?i)two numbers side by side,\s*([A-Z][A-Z0-9 ]*?)\s+(\d+),\s*([A-Z0-9][A-Z0-9 ]*?)\s+(\d+)\s*$", w)
    if m:
        return {"component": "pair", "props": {"a_label": m.group(1), "a": m.group(2), "b_label": m.group(3),
                                               "b": m.group(4)}}
    if "page" in low:
        m = re.search(r"(?i)page called (\w[\w ]*?) is full\.\s*the page called (\w[\w ]*?) is empty", w)
        if m:
            return {"component": "pages", "props": {"full": m.group(1), "empty": m.group(2)}}
        return {"component": "page", "props": {"write": "written" in low}}
    if "speech bubble" in low:
        return {"component": "bubble", "props": {"shrink": "smaller" in low}}
    if "unrolls" in low:
        return {"component": "bill", "props": {}}
    m = re.search(r"(?i)move under one heading:\s*(.+)$", w)
    if m:
        return {"component": "heading", "props": {"heading": m.group(1).strip(" .")}}
    m = re.search(r"(?i)two labels:\s*([^.]+)\.\s*both fall off", w)
    if m:
        return {"component": "fall", "props": {"items": _labels(m.group(1))[:3]}}
    if re.search(r"(?i)\blines?\b.*\b(rise|rises|goes|go|falls)\b|^a line\b|heartbeat line", w):
        return _lines(w, low)
    caps = re.findall(r"\b[A-Z][A-Z'\-]+(?:\s+[A-Z][A-Z'\-]+)*\b", w)
    caps = [c for c in caps if len(c) >= 2]
    if caps:
        return {"component": "labels", "props": {"items": caps[:4]}}
    return None


def _arrows(w: str, low: str) -> dict:
    m = re.match(r"(?i)\s*([A-Z][\w ]*?),\s*arrow,\s*([A-Z][\w ]*?)\.", w)
    if m:
        return {"component": "arrow", "props": {"a": m.group(1), "b": m.group(2), "flip": "other way" in low}}
    m = re.search(r"(?i)two arrows with question marks:\s*(\w[\w ]*?) to (\w[\w ]*?),\s*(\w[\w ]*?) to (\w[\w ]*)", w)
    if m:
        return {"component": "arrows2", "props": {"a": m.group(1), "b": m.group(2), "thick": None}}
    m = re.search(r"(?i)the arrow from (\w[\w ]*?) to (\w[\w ]*?) becomes thick", w)
    if m:
        return {"component": "arrows2", "props": {"a": m.group(2), "b": m.group(1), "thick": "ba"}}
    m = re.search(r"(?i)two small arrows:\s*(.+?) (slightly up|up|down),\s*(.+?) (slightly up|up|down)", w)
    if m:
        return {"component": "updown", "props": {"items": [[m.group(1), m.group(2)], [m.group(3), m.group(4)]]}}
    caps = re.findall(r"\b[A-Z][A-Z'\-]+(?:\s+[A-Z][A-Z'\-]+)*\b", w)
    return {"component": "labels", "props": {"items": caps[:3]}} if caps else {"component": "labels",
                                                                              "props": {"items": []}}


def _two_cards(w: str, low: str) -> dict:
    m = re.match(r"(?i)\s*([A-Z][\w ]*?) and ([A-Z][\w ]*?) as two plain boxes", w)
    if m:
        return {"component": "two_cards", "props": {"a": m.group(1), "b": m.group(2)}}
    m = re.search(r"(?i)two cards:\s*([A-Z][\w]*) is ([^,]+),\s*([A-Z][\w]*) is (.+)$", w)
    if m:
        return {"component": "two_cards", "props": {"a": m.group(1), "b": m.group(3),
                                                    "dim_b": any(x in m.group(4).lower() for x in ("blur", "dark"))}}
    return {"component": "two_cards", "props": {"a": "", "b": ""}}


# --- drawing --------------------------------------------------------------------------------------------------------

def _panel(pl: Place, s: float, e: float) -> tuple[float, float, float, float, float]:
    """The dark panel the chart sits on: (x, y, w, h, k)."""
    k = min(pl.w, pl.h) / 1080
    w = min(pl.zone_w * 1.1, pl.w * 0.9)
    h = w * 0.62
    return pl.x - w / 2, pl.y - h / 2, w, h, k


def _shape(points: str, colour: str, s: float, e: float, layer: int = 4, extra: str = "", alpha: int = 0) -> str:
    return (f"Dialogue: {layer},{_ts(s)},{_ts(e)},GShape,,0,0,0,,{{\\an7\\pos(0,0)\\1c{_bgr(colour)}"
            f"\\1a&H{alpha:02X}&\\bord0\\shad0\\fad(150,150){extra}\\p1}}{points}")


def _polyline(pts: list[tuple[float, float]], t: float) -> str:
    top = [(x, y - t / 2) for x, y in pts]
    bot = [(x, y + t / 2) for x, y in reversed(pts)]
    allp = top + bot
    return "m " + " l ".join(f"{x:.0f} {y:.0f}" for x, y in allp[:1]) + " l " + " ".join(
        f"{x:.0f} {y:.0f}" for x, y in allp[1:])


def _reveal(x0: float, x1: float, ms: int) -> str:
    return f"\\clip({x0:.0f},0,{x0:.0f},9999)\\t(0,{ms},\\clip({x0:.0f},0,{x1:.0f},9999))"


def _base(pl: Place, s: float, e: float, b: Brand) -> tuple[list[str], tuple]:
    x, y, w, h, k = _panel(pl, s, e)
    return [_rect(x, y, w, h, DARK, s, e, 0x10, 3)], (x, y, w, h, k)


def bars(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    items = p.get("items") or []
    n = max(1, len(items))
    gap = w * 0.08
    bw = (w - gap * (n + 1)) / n
    floor = y + h - 90 * k
    top_room = h - 170 * k
    for i, it in enumerate(items):
        bh = top_room * float(it.get("h", 0.6))
        bx = x + gap + i * (bw + gap)
        t = s + (0.5 * i if p.get("stagger") else 0)
        colour = b.accent if i == n - 1 or it.get("h", 0) >= 0.8 else COLOURS["blue"]
        out.append(_rect(bx, floor - bh, bw, bh, colour, t, e, 0, 4,
                         f"\\clip(0,{floor:.0f},9999,{floor:.0f})\\t(0,600,\\clip(0,{floor - bh:.0f},9999,{floor:.0f}))"))
        if it.get("label"):
            out.append(_plain(it["label"], bx + bw / 2, floor + 45 * k, t, e, 30 * k, WHITE, 5, "GBody"))
        if it.get("value"):
            out.append(_plain(it["value"], bx + bw / 2, floor - bh - 35 * k, t + 0.5, e, 40 * k, WHITE, 5))
    return out


def _trend_points(trend: str, n: int = 12) -> list[float]:
    """0 (bottom) … 1 (top) values across the chart."""
    xs = [i / (n - 1) for i in range(n)]
    f = {"up": lambda t: 0.2 + 0.65 * t, "up_little": lambda t: 0.45 + 0.15 * t, "down": lambda t: 0.85 - 0.6 * t,
         "down_far": lambda t: 0.85 - 0.7 * t, "flat_high": lambda t: 0.85 - 0.15 * t, "flat": lambda t: 0.5,
         "down_end_same": lambda t: 0.75 - 0.5 * t,
         "dip": lambda t: 0.75 - 0.6 * math.sin(math.pi * min(t, 0.5) * 2) * (1 if t < 0.5 else 0) - (
             0 if t < 0.5 else 0.6 * (1 - (t - 0.5) * 2)),
         "steps_down": lambda t: 0.85 - 0.6 * (math.floor(t * 6) / 6),
         "steps_up": lambda t: 0.25 + 0.6 * (math.floor(t * 6) / 6),
         "beat": lambda t: 0.5 + (0.35 if int(t * 22) % 4 == 1 else (-0.25 if int(t * 22) % 4 == 2 else 0))}
    fn = f.get(trend, f["up"])
    return [max(0.02, min(0.98, fn(t))) for t in xs]


def lines(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    left, right = x + 60 * k, x + w - 220 * k
    top, bottom = y + 60 * k, y + h - (110 if p.get("note") else 60) * k
    colours = [b.accent, COLOURS["blue"]]
    series = p.get("series") or []
    for i, sr in enumerate(series):
        n = 24 if sr.get("trend") in ("beat", "steps_down", "steps_up") else 12
        ys = _trend_points(sr.get("trend", "up"), n)
        if i == 1 and sr.get("trend") == series[0].get("trend"):     # two lines going the same way: keep both seen
            ys = [max(0.02, v - 0.15) for v in ys]
        pts = [(left + (right - left) * j / (n - 1), bottom - (bottom - top) * v) for j, v in enumerate(ys)]
        if len(series) == 2 and sr.get("trend") == "down_end_same":
            pts[-1] = (pts[-1][0], pts[-1][1] - 8 * k)
        t = s + 0.2 * i
        out.append(_shape(_polyline(pts, 10 * k), colours[i % 2], t, e, 4, _reveal(left, right + 10, 1200)))
        if sr.get("label"):
            out.append(f"Dialogue: 5,{_ts(t + 1.0)},{_ts(e)},GBody,,0,0,0,,{{\\an4\\pos({right + 20 * k:.0f},"
                       f"{pts[-1][1]:.0f})\\fs{round(32 * k)}\\c{_bgr(colours[i % 2])}\\fad(200,0)}}{escape(sr['label'])}")
    labels = p.get("labels") or []
    if labels:                                     # "Labels: AARAM, BECHAINI WAPAS" at the low point and the end
        out.append(_plain(labels[0], (left + right) / 2, bottom + 30 * k, s + 0.6, e, 30 * k, WHITE, 5, "GBody"))
        if len(labels) > 1:
            out.append(_plain(labels[1], right, top - 20 * k, s + 1.1, e, 30 * k, b.accent, 5, "GBody"))
    if p.get("note"):
        out.append(_plain(p["note"], x + w / 2, y + h - 45 * k, s + 1.2, e, 30 * k, WHITE, 5, "GBody"))
    return out


def curve(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    labels = p.get("labels") or ["0%", "50%", "100%"]
    left, right = x + 80 * k, x + w - 80 * k
    top, bottom = y + 70 * k, y + h - 110 * k
    peak_i = labels.index(p["peak"]) if p.get("peak") in labels else len(labels) // 2
    px = left + (right - left) * peak_i / max(1, len(labels) - 1)
    n = 30
    pts = []
    for j in range(n):
        xx = left + (right - left) * j / (n - 1)
        d = (xx - px) / ((right - left) / 2.4)
        pts.append((xx, bottom - (bottom - top) * math.exp(-d * d)))
    out.append(_shape(_polyline(pts, 10 * k), WHITE, s, e, 4, _reveal(left, right + 10, 1200)))
    for i, lab in enumerate(labels):
        lx = left + (right - left) * i / max(1, len(labels) - 1)
        out.append(_plain(lab, lx, bottom + 45 * k, s + 0.3, e, 32 * k, WHITE, 5, "GBody"))
    dot = 26 * k
    out.append(_rect(px - dot / 2, top - dot / 2, dot, dot, b.accent, s + (0.2 if p.get("lit") else 1.2), e, 0, 5,
                     POP))
    return out


def slider(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    lo, hi = p.get("from", 0), p.get("to", 100)
    left, right = x + 90 * k, x + w - 90 * k
    cy = y + h / 2
    unit = p.get("unit", "")
    out.append(_rect(left, cy - 6 * k, right - left, 12 * k, GREY, s, e, 0, 4))
    out.append(_plain(f"{lo}{unit}", left, cy + 60 * k, s, e, 34 * k, WHITE, 5, "GBody"))
    out.append(_plain(f"{hi}{unit}", right, cy + 60 * k, s, e, 34 * k, WHITE, 5, "GBody"))
    if p.get("ticks"):
        for v in range(lo, hi + 1):
            tx = left + (right - left) * (v - lo) / max(1, hi - lo)
            out.append(_rect(tx - 2 * k, cy - 22 * k, 4 * k, 44 * k, WHITE, s, e, 0x40, 4))
    rest = p.get("rest")
    if rest is not None:
        def at(v: float) -> float:
            return left + (right - left) * (v - lo) / max(1, hi - lo)
        knob = 46 * k
        dur = max(1.0, (e - s) * 0.6)
        x1, x2, x3 = at(lo), at(hi), at(rest)
        third = int(dur * 1000 / 3)
        out.append(f"Dialogue: 5,{_ts(s)},{_ts(s + dur / 3 * 2)},GShape,,0,0,0,,{{\\an5\\move({x1:.0f},{cy:.0f},"
                   f"{x2:.0f},{cy:.0f},0,{third * 2})\\1c{_bgr(b.accent)}\\bord0\\shad0\\p1}}"
                   f"m {-knob / 2:.0f} {-knob / 2:.0f} l {knob / 2:.0f} {-knob / 2:.0f} {knob / 2:.0f} {knob / 2:.0f} "
                   f"{-knob / 2:.0f} {knob / 2:.0f}")
        out.append(f"Dialogue: 5,{_ts(s + dur / 3 * 2)},{_ts(e)},GShape,,0,0,0,,{{\\an5\\move({x2:.0f},{cy:.0f},"
                   f"{x3:.0f},{cy:.0f},0,{third})\\1c{_bgr(b.accent)}\\bord0\\shad0\\p1}}"
                   f"m {-knob / 2:.0f} {-knob / 2:.0f} l {knob / 2:.0f} {-knob / 2:.0f} {knob / 2:.0f} {knob / 2:.0f} "
                   f"{-knob / 2:.0f} {knob / 2:.0f}")
        out.append(_plain(f"{rest}{unit}", x3, cy - 80 * k, s + dur, e, 60 * k, b.accent, 5, "GTitle", POP))
    return out


def clock(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    r = 160 * k
    cx, cy = pl.x, pl.y
    ring = " ".join(f"{cx + r * math.cos(a / 24 * 2 * math.pi):.0f} {cy + r * math.sin(a / 24 * 2 * math.pi):.0f}"
                    for a in range(25))
    inner = " ".join(f"{cx + (r - 12 * k) * math.cos(a / 24 * 2 * math.pi):.0f} "
                     f"{cy + (r - 12 * k) * math.sin(a / 24 * 2 * math.pi):.0f}" for a in range(24, -1, -1))
    ms = int(max(1.0, (e - s) * 0.8) * 1000)
    return [_shape(f"m {ring.split(' ', 2)[0]} {ring.split(' ', 2)[1]} l {ring} {inner}", WHITE, s, e),
            f"Dialogue: 5,{_ts(s)},{_ts(e)},GShape,,0,0,0,,{{\\an7\\pos(0,0)\\org({cx:.0f},{cy:.0f})\\1c{_bgr(b.accent)}"
            f"\\bord0\\shad0\\t(0,{ms},\\frz-360)\\p1}}m {cx - 5 * k:.0f} {cy:.0f} l {cx + 5 * k:.0f} {cy:.0f} "
            f"{cx + 5 * k:.0f} {cy - r * 0.85:.0f} {cx - 5 * k:.0f} {cy - r * 0.85:.0f}"]


def boxes(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    n = max(1, int(p.get("n", 10)))
    cols = n if n <= 20 else 15 if n <= 60 else 20
    rows = math.ceil(n / cols)
    gap = 8 * k
    size = min((w - 80 * k) / cols - gap, (h - 80 * k) / rows - gap)
    ox = x + (w - cols * (size + gap)) / 2
    oy = y + (h - rows * (size + gap)) / 2
    first = int(p.get("first", 0))
    span = max(0.8, (e - s) * 0.7)
    for i in range(n):
        bx, by = ox + (i % cols) * (size + gap), oy + (i // cols) * (size + gap)
        out.append(_rect(bx, by, size, size, GREY, s, e, 0x60, 4))
        if p.get("fill") or first:
            if i < first:
                t = s + 0.2
            elif p.get("spread"):
                t = s + span * 0.4 + span * 0.6 * (i - first) / max(1, n - first)
            elif p.get("fill"):
                t = s + span * i / n
            else:
                continue
            out.append(_rect(bx, by, size, size, b.accent, t, e, 0, 5))
    return out


def tally(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    out = []
    for i in range(4):
        lx = pl.x - 90 * k + i * 55 * k
        out.append(_rect(lx, pl.y - 90 * k, 14 * k, 180 * k, WHITE, s + 0.25 * i, e, 0, 4, POP))
    out.append(_shape(_polyline([(pl.x - 130 * k, pl.y + 60 * k), (pl.x + 130 * k, pl.y - 60 * k)], 14 * k),
                      b.accent, s + 1.1, e, 5, _reveal(pl.x - 130 * k, pl.x + 130 * k, 300)))
    return out


def _arrow_shape(x0: float, y0: float, x1: float, y1: float, t: float) -> str:
    ang = math.atan2(y1 - y0, x1 - x0)
    head = t * 3
    bx, by = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
    nx, ny = -math.sin(ang), math.cos(ang)
    p = [(x0 + nx * t / 2, y0 + ny * t / 2), (bx + nx * t / 2, by + ny * t / 2), (bx + nx * head, by + ny * head),
         (x1, y1), (bx - nx * head, by - ny * head), (bx - nx * t / 2, by - ny * t / 2),
         (x0 - nx * t / 2, y0 - ny * t / 2)]
    return "m " + f"{p[0][0]:.0f} {p[0][1]:.0f} l " + " ".join(f"{a:.0f} {c:.0f}" for a, c in p[1:])


def arrow(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    cy = y + h / 2
    ax, bx = x + w * 0.2, x + w * 0.8
    out += [_plain(p.get("a", ""), ax, cy, s, e, 44 * k, WHITE, 5), _plain(p.get("b", ""), bx, cy, s, e, 44 * k, WHITE, 5)]
    a0 = ax + (len(p.get("a", "")) * 13 + 30) * k          # past the end of each word
    b0 = bx - (len(p.get("b", "")) * 13 + 30) * k
    mid = (s + e) / 2 if p.get("flip") else e
    out.append(_shape(_arrow_shape(a0, cy, b0, cy, 12 * k), GREY if p.get("flip") else b.accent, s + 0.3, mid))
    if p.get("flip"):
        out.append(_shape(_arrow_shape(b0, cy, a0, cy, 12 * k), b.accent, mid, e, 4, POP))
    return out


def arrows2(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    ax, bx = x + w * 0.2, x + w * 0.8
    cy = y + h / 2
    out += [_plain(p.get("a", ""), ax, cy, s, e, 42 * k, WHITE, 5), _plain(p.get("b", ""), bx, cy, s, e, 42 * k, WHITE, 5)]
    thick = p.get("thick")
    t_ab, t_ba = (6 * k, 22 * k) if thick == "ba" else (12 * k, 12 * k)
    out.append(_shape(_arrow_shape(ax + 110 * k, cy - 50 * k, bx - 110 * k, cy - 50 * k, t_ab),
                      GREY if thick else WHITE, s + 0.2, e))
    out.append(_shape(_arrow_shape(bx - 110 * k, cy + 50 * k, ax + 110 * k, cy + 50 * k, t_ba),
                      b.accent if thick else WHITE, s + 0.4, e, 4, POP if thick else ""))
    if not thick:
        out += [_plain("?", pl.x, cy - 100 * k, s + 0.6, e, 50 * k, b.accent, 5),
                _plain("?", pl.x, cy + 100 * k, s + 0.8, e, 50 * k, b.accent, 5)]
    return out


def updown(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    for i, (label, way) in enumerate(p.get("items") or []):
        cx = x + w * (0.3 + 0.4 * i)
        cy = y + h * 0.45
        up = "up" in way
        dy = (40 if "slightly" in way else 90) * k
        y0, y1 = (cy + dy, cy - dy) if up else (cy - dy, cy + dy)
        out.append(_shape(_arrow_shape(cx, y0, cx, y1, 14 * k), b.accent if up else COLOURS["red"], s + 0.3 * i, e,
                          4, POP))
        out.append(_plain(label, cx, y + h - 70 * k, s + 0.3 * i, e, 30 * k, WHITE, 5, "GBody"))
    return out


def table(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    cols = p.get("columns") or ["", "", ""]
    rows = p.get("rows") or []
    n = max(1, len(cols) if cols and any(cols) else 3)
    cw = (w - 60 * k) / n
    row_h = 80 * k
    top = y + 50 * k
    for i, c in enumerate(cols):
        if c:
            out.append(_plain(c, x + 30 * k + cw * (i + 0.5), top + row_h / 2, s + 0.2 * i, e, 30 * k, b.accent, 5))
    out.append(_rect(x + 30 * k, top + row_h, w - 60 * k, 4 * k, WHITE, s, e, 0x40, 4))
    span = max(0.8, (e - s) * 0.7)
    for r, row in enumerate(rows):
        t = s + span * r / max(1, len(rows))
        for i, v in enumerate(row[:n]):
            if v:
                out.append(_plain(str(v), x + 30 * k + cw * (i + 0.5), top + row_h * (r + 1.6), t, e, 40 * k,
                                  b.accent if i == n - 1 else WHITE, 5, "GTitle", POP))
    return out


def dots(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    colour = COLOURS.get(p.get("colour", "yellow"), b.accent)
    cols, rows = 18, 9
    size = min((w - 60 * k) / cols, (h - 60 * k) / rows) * 0.55
    gx, gy = (w - 60 * k) / cols, (h - 60 * k) / rows
    special = {(7, 4)} if p.get("one") else {(2, 1), (11, 3), (5, 6), (15, 7)}
    for c in range(cols):
        for r in range(rows):
            dx, dy = x + 30 * k + gx * (c + 0.5) - size / 2, y + 30 * k + gy * (r + 0.5) - size / 2
            keep = (c, r) in special
            if p.get("grey") and not keep:
                out.append(_rect(dx, dy, size, size, colour, s, s + (e - s) * 0.4, 0, 4))
                out.append(_rect(dx, dy, size, size, GREY, s + (e - s) * 0.4, e, 0, 4))
            else:
                out.append(_rect(dx, dy, size, size, colour if keep else WHITE, s, e, 0, 4))
    return out


def cycle(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    items = p.get("items") or []
    n = max(1, len(items))
    r = 220 * k
    out = []
    for i, it in enumerate(items):
        a = -math.pi / 2 + 2 * math.pi * i / n
        ix, iy = pl.x + r * math.cos(a), pl.y + r * math.sin(a)
        out.append(_plain(it, ix, iy, s + 0.4 * i, e, 38 * k, b.accent if i == 0 else WHITE, 5, "GTitle", POP))
        a2 = -math.pi / 2 + 2 * math.pi * (i + 0.5) / n
        ax, ay = pl.x + r * 0.95 * math.cos(a2), pl.y + r * 0.95 * math.sin(a2)
        tx, ty = -math.sin(a2), math.cos(a2)
        out.append(_shape(_arrow_shape(ax - tx * 30 * k, ay - ty * 30 * k, ax + tx * 30 * k, ay + ty * 30 * k, 8 * k),
                          GREY, s + 0.4 * i + 0.2, e))
    return out


def paths(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    out, (x, y, w, h, k) = _base(pl, s, e, b)
    sx, sy = x + 80 * k, y + h / 2
    for i, (lab, txt) in enumerate(((p.get("a"), p.get("a_text")), (p.get("b"), p.get("b_text")))):
        ty = y + h * (0.28 if i == 0 else 0.72)
        out.append(_shape(_arrow_shape(sx, sy, x + w * 0.4, ty, 10 * k), b.accent if i == 0 else GREY, s + 0.3 * i, e))
        out.append(f"Dialogue: 5,{_ts(s + 0.3 * i)},{_ts(e)},GTitle,,0,0,0,,{{\\an4\\pos({x + w * 0.43:.0f},"
                   f"{ty - 25 * k:.0f})\\fs{round(40 * k)}\\c{_bgr(b.accent if i == 0 else WHITE)}\\fad(200,0)}}"
                   f"{escape(lab or '')}")
        out.append(f"Dialogue: 5,{_ts(s + 0.3 * i + 0.2)},{_ts(e)},GBody,,0,0,0,,{{\\an4\\pos({x + w * 0.43:.0f},"
                   f"{ty + 25 * k:.0f})\\fs{round(30 * k)}\\q0\\fad(200,0)}}{escape(txt or '')}")
    return out


def two_cards(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    cw, ch = pl.w * 0.3, pl.h * 0.35
    out = []
    for i, txt in enumerate((p.get("a", ""), p.get("b", ""))):
        cx = pl.w * (0.3 if i == 0 else 0.7)
        dim = i == 1 and p.get("dim_b")
        out.append(_rect(cx - cw / 2, pl.h * 0.45 - ch / 2, cw, ch, "1B2236" if not dim else "10131D", s, e, 0x10, 3))
        if txt:
            out.append(_plain(txt, cx, pl.h * 0.45, s + 0.2 * i, e, 56 * k, "8A8F9C" if dim else WHITE, 4, "GTitle",
                              "\\blur6" if dim else POP))
    return out


def pair(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    out = []
    for i, (num, lab) in enumerate(((p.get("a"), p.get("a_label")), (p.get("b"), p.get("b_label")))):
        cx = pl.x + (-1 if i == 0 else 1) * pl.zone_w * 0.25
        out.append(_plain(num or "", cx, pl.y, s + 0.4 * i, e, 180 * k, b.accent if i == 0 else WHITE, 4, "GBig", POP))
        if lab:
            out.append(_plain(lab, cx, pl.y + 130 * k, s + 0.4 * i, e, 34 * k, WHITE, 4, "GBody"))
    return out


def page(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    pw, ph = 420 * k, 540 * k
    px, py = pl.x - pw / 2, pl.y - ph / 2
    out = [_rect(px, py, pw, ph, "F4F1EA", s, e, 0, 3)]
    for i in range(6):
        out.append(_rect(px + 40 * k, py + 110 * k + i * 70 * k, pw - 80 * k, 3 * k, "C9C4B8", s, e, 0, 4))
    if p.get("write"):
        lx = px + 40 * k
        out.append(_rect(lx, py + 92 * k, pw - 80 * k, 10 * k, b.primary, s + 0.5, e, 0, 5,
                         _reveal(lx, lx + pw - 80 * k, 900)))
    return out


def pages(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    pw, ph = 360 * k, 460 * k
    out = []
    for i, (name, full) in enumerate(((p.get("full"), True), (p.get("empty"), False))):
        px = pl.w * (0.3 if i == 0 else 0.7) - pw / 2
        py = pl.h * 0.45 - ph / 2
        out.append(_rect(px, py, pw, ph, "F4F1EA", s + 0.2 * i, e, 0, 3))
        out.append(_plain(name or "", px + pw / 2, py + 50 * k, s + 0.2 * i, e, 36 * k, "1B2236", 4, "GTitle",
                          "\\bord0\\shad0"))
        for j in range(6 if full else 0):
            out.append(_rect(px + 30 * k, py + 110 * k + j * 55 * k, pw - 60 * k, 10 * k, b.primary, s + 0.3 + 0.15 * j,
                             e, 0, 4))
    return out


def bubble(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    w, h = 420 * k, 240 * k
    shrink = "\\t(300,{},\\fscx30\\fscy30)".format(int(max(1.0, (e - s) * 0.8) * 1000)) if p.get("shrink") else ""
    pts = (f"m {-w / 2:.0f} {-h / 2:.0f} l {w / 2:.0f} {-h / 2:.0f} {w / 2:.0f} {h / 2:.0f} {-w / 6:.0f} {h / 2:.0f} "
           f"{-w / 3:.0f} {h / 2 + 60 * k:.0f} {-w / 3:.0f} {h / 2:.0f} {-w / 2:.0f} {h / 2:.0f}")
    return [f"Dialogue: 4,{_ts(s)},{_ts(e)},GShape,,0,0,0,,{{\\an7\\pos({pl.x:.0f},{pl.y:.0f})\\1c{_bgr(WHITE)}"
            f"\\bord0\\shad0\\fad(150,150){shrink}\\p1}}{pts}"]


def bill(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    bw, bh = 300 * k, min(pl.h * 0.8, 800 * k)
    bx, by = pl.x - bw / 2, pl.y - bh / 2
    out = [_rect(bx, by, bw, bh, "F4F1EA", s, e, 0, 3,
                 f"\\clip(0,{by:.0f},9999,{by:.0f})\\t(0,{int(max(1.0, (e - s) * 0.7) * 1000)},\\clip(0,{by:.0f},9999,"
                 f"{by + bh:.0f}))")]
    for i in range(int(bh / (50 * k)) - 1):
        out.append(_rect(bx + 30 * k, by + 40 * k + i * 50 * k, bw - 60 * k, 3 * k, "C9C4B8", s + 0.05 * i, e, 0, 4))
    return out


def heading(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    return [_plain(p.get("heading", ""), pl.x, pl.y - 140 * k, s + 0.3, e, 70 * k, b.accent, 5, "GTitle", POP),
            _rect(pl.x - 200 * k, pl.y - 90 * k, 400 * k, 6 * k, WHITE, s + 0.5, e, 0, 4)]


def fall(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    out = []
    mid = int(max(0.8, (e - s) * 0.5) * 1000)
    for i, it in enumerate(p.get("items") or []):
        x = pl.x + (i - (len(p["items"]) - 1) / 2) * 360 * k
        out.append(f"Dialogue: 5,{_ts(s)},{_ts(e)},GTitle,,0,0,0,,{{\\an5\\move({x:.0f},{pl.y:.0f},{x:.0f},"
                   f"{pl.y + 600 * k:.0f},{mid},{mid + 600})\\fs{round(50 * k)}\\t({mid},{mid + 600},\\frz{-25 + 50 * i}"
                   f"\\alpha&HFF&)}}{escape(it)}")
    return out


def labels(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    items = p.get("items") or []
    return [_plain(it, pl.x, pl.y + (i - (len(items) - 1) / 2) * 110 * k, s + 0.3 * i, e, 56 * k,
                   b.accent if i == 0 else WHITE, 5, "GTitle", POP) for i, it in enumerate(items)]


COMPONENTS = {"bars": bars, "lines": lines, "curve": curve, "slider": slider, "clock": clock, "boxes": boxes,
              "tally": tally, "arrow": arrow, "arrows2": arrows2, "updown": updown, "table": table, "dots": dots,
              "cycle": cycle, "paths": paths, "two_cards": two_cards, "pair": pair, "page": page, "pages": pages,
              "bubble": bubble, "bill": bill, "heading": heading, "fall": fall, "labels": labels}
