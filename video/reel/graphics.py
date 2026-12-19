"""Reusable animated graphics (handover §9), drawn by libass in the same pass as the captions: no extra renderer,
no extra cost. Each component takes properties (text comes only from what the speaker said, see brain.py), a time
range, a placement zone (layout.zones) and the brand colours, and returns ASS events. Components never cover the
face: they use the free zone, or a full-screen card for at most a few seconds."""
from __future__ import annotations

from dataclasses import dataclass

from .captions import _bgr, _ts, escape


@dataclass(frozen=True)
class Brand:
    primary: str = "2E2A6B"       # cards
    accent: str = "FFD84D"        # highlights, numbers, bars
    text: str = "FFFFFF"
    font: str = "Poppins"
    body_font: str = "Inter"
    name: str = ""
    handle: str = ""


@dataclass(frozen=True)
class Place:
    w: int                        # output size
    h: int
    x: int                        # centre of the free zone
    y: int
    zone_w: int


STYLES = [
    "Style: GTitle,{font},{s88},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,{s5},{s2},5,0,0,0,1",
    "Style: GBody,{body},{s56},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
    "Style: GBig,{font},{s200},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,{s6},{s3},5,0,0,0,1",
    "Style: GShape,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
]


def styles(brand: Brand, scale: float) -> list[str]:
    keys = {f"s{n}": round(n * scale) for n in (2, 3, 5, 6, 56, 88, 200)}
    return [s.format(font=brand.font, body=brand.body_font, **keys) for s in STYLES]


def _rect(x: float, y: float, w: float, h: float, colour: str, start: float, end: float, alpha: int = 0x10,
          layer: int = 1, extra: str = "") -> str:
    shape = f"m 0 0 l {w:.0f} 0 {w:.0f} {h:.0f} 0 {h:.0f}"
    return (f"Dialogue: {layer},{_ts(start)},{_ts(end)},GShape,,0,0,0,,{{\\an7\\pos({x:.0f},{y:.0f})"
            f"\\1c{_bgr(colour)}\\1a&H{alpha:02X}&\\bord0\\shad0\\fad(150,150){extra}\\p1}}{shape}")


def _text(x: float, y: float, text: str, start: float, end: float, style: str = "GTitle", colour: str = "FFFFFF",
          layer: int = 2, extra: str = "") -> str:
    return (f"Dialogue: {layer},{_ts(start)},{_ts(end)},{style},,0,0,0,,{{\\an5\\pos({x:.0f},{y:.0f})"
            f"\\c{_bgr(colour)}\\fad(150,150){extra}}}{escape(text)}")


def _lum(rgb: str) -> float:
    def ch(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two RRGGBB colours (1 to 21)."""
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(want: str, bg: str, need: float = 4.5) -> str:
    """`want` if it reads on `bg`, else white or near-black, whichever reads better."""
    if contrast(want, bg) >= need:
        return want
    return max(("FFFFFF", "111111"), key=lambda c: contrast(c, bg))


POP = "\\fscx80\\fscy80\\t(0,160,\\fscx100\\fscy100)"


def title(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Hook or headline: big words, scale-in, a short accent bar underneath."""
    k = min(pl.w, pl.h) / 1080
    y = pl.y
    return [_text(pl.x, y, p["text"].upper(), s, e, extra=POP),
            _rect(pl.x - 90 * k, y + 70 * k, 180 * k, 12 * k, b.accent, s + 0.1, e, 0, 1,
                  "\\clip(0,0,0,0)\\t(100,400,\\clip(0,0,4000,4000))")]


def keyword(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """One important word or short phrase, large, in the accent colour."""
    return [_text(pl.x, pl.y, p["text"].upper(), s, e, "GTitle", b.accent, extra=POP)]


def counter(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A number the speaker said, counting up over 0.8 s, with its label."""
    value, suffix = float(p["value"]), p.get("suffix", "")
    steps, out = 12, []
    for i in range(steps + 1):
        v = value * (i / steps) ** 0.6
        t0 = s + 0.8 * i / steps
        t1 = s + 0.8 * (i + 1) / steps if i < steps else e
        shown = f"{v:.0f}" if value >= 10 or value == int(value) else f"{v:.1f}"
        out.append(f"Dialogue: 2,{_ts(t0)},{_ts(t1)},GBig,,0,0,0,,{{\\an5\\pos({pl.x},{pl.y})\\c{_bgr(b.accent)}}}"
                   f"{escape(shown + suffix)}")
    if p.get("label"):
        k = min(pl.w, pl.h) / 1080
        out.append(_text(pl.x, pl.y + 150 * k, p["label"], s + 0.3, e, "GBody", b.text))
    return out


def steps(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Numbered points appearing one by one, each at the moment it is said (`times`), else evenly."""
    items = p["items"][:5]
    times = p.get("times") or [s + (e - s) * i / max(1, len(items)) * 0.8 for i in range(len(items))]
    k = min(pl.w, pl.h) / 1080
    row = 120 * k
    top = pl.y - row * (len(items) - 1) / 2
    left = pl.x - pl.zone_w / 2
    out = [_rect(left - 20 * k, top - row / 2 - 20 * k, pl.zone_w + 40 * k, row * len(items) + 40 * k,
                 b.primary, s, e, 0x30, 0)]
    for i, item in enumerate(items):
        t = max(s, times[i])
        y = top + i * row
        out.append(_text(left + 50 * k, y, str(i + 1), t, e, "GTitle", b.accent, 2, POP))
        out.append(f"Dialogue: 2,{_ts(t)},{_ts(e)},GBody,,0,0,0,,{{\\an4\\pos({left + 110 * k:.0f},{y:.0f})"
                   f"\\fad(150,150)\\move({left + 160 * k:.0f},{y:.0f},{left + 110 * k:.0f},{y:.0f},0,200)}}"
                   f"{escape(item)}")
    return out


def comparison(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Two sides, e.g. "react" vs "respond"."""
    k = min(pl.w, pl.h) / 1080
    cw, ch, gap = pl.zone_w * 0.45, 220 * k, pl.zone_w * 0.1
    lx, rx = pl.x - gap / 2 - cw, pl.x + gap / 2
    y = pl.y - ch / 2
    return [_rect(lx, y, cw, ch, b.primary, s, e, 0x20, 1), _rect(rx, y, cw, ch, b.accent, s + 0.25, e, 0x20, 1),
            _text(lx + cw / 2, pl.y, p["left"], s, e, "GBody", b.text),
            _text(rx + cw / 2, pl.y, p["right"], s + 0.25, e, "GBody", b.primary),
            _text(pl.x, pl.y, "vs", s + 0.15, e, "GBody", b.text, 3, POP)]


def quote(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Full-screen card for a line worth remembering (the speaker's own words)."""
    k = min(pl.w, pl.h) / 1080
    return [_rect(0, 0, pl.w, pl.h, b.primary, s, e, 0x08, 3),
            _text(pl.w / 2, pl.h * 0.34, "“", s, e, "GBig", b.accent, 4),
            f"Dialogue: 4,{_ts(s)},{_ts(e)},GTitle,,0,0,0,,{{\\an5\\pos({pl.w / 2:.0f},{pl.h * 0.5:.0f})"
            f"\\fad(200,200)\\q0\\fs{round(70 * k)}}}{escape(p['text'])}"]


def question(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    return [_text(pl.x, pl.y - 110 * k, "?", s, e, "GBig", b.accent, 2, POP),
            _text(pl.x, pl.y + 60 * k, p["text"], s + 0.2, e, "GBody", b.text)]


def definition(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    k = min(pl.w, pl.h) / 1080
    cw, ch = pl.zone_w, 260 * k
    x, y = pl.x - cw / 2, pl.y - ch / 2
    return [_rect(x, y, cw, ch, b.primary, s, e, 0x18, 1), _rect(x, y, 14 * k, ch, b.accent, s, e, 0, 2),
            _text(pl.x, pl.y - 50 * k, p["term"].upper(), s, e, "GTitle", b.accent),
            _text(pl.x, pl.y + 50 * k, p["meaning"], s + 0.25, e, "GBody", b.text)]


def progress(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A bar filling to `value` per cent (only a number the speaker said)."""
    k = min(pl.w, pl.h) / 1080
    bw, bh = pl.zone_w, 36 * k
    x, y = pl.x - bw / 2, pl.y
    fill = bw * max(0.0, min(100.0, float(p["value"]))) / 100
    return [_rect(x, y, bw, bh, b.text, s, e, 0x90, 1),
            _rect(x, y, fill, bh, b.accent, s, e, 0, 2, f"\\clip({x:.0f},0,{x:.0f},9999)"
                  f"\\t(0,800,\\clip({x:.0f},0,{x + fill:.0f},9999))"),
            _text(pl.x, y - 60 * k, p.get("label", f"{p['value']}%"), s, e, "GBody", b.text)]


def callout(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A short label on a card."""
    k = min(pl.w, pl.h) / 1080
    tw = min(pl.zone_w, (len(p["text"]) * 30 + 80) * k)
    return [_rect(pl.x - tw / 2, pl.y - 45 * k, tw, 90 * k, b.accent, s, e, 0, 1),
            _text(pl.x, pl.y, p["text"], s, e, "GBody", b.primary, 2, POP)]


def lower_third(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Name and role, sliding in from the left (from the Brand Kit, never made up)."""
    k = min(pl.w, pl.h) / 1080
    x, y = 60 * k, pl.h * (0.62 if pl.h > pl.w else 0.74)
    w = max(len(p.get("name", "")), len(p.get("role", ""))) * 34 * k + 80 * k
    return [_rect(x, y, w, 150 * k, b.primary, s, e, 0x10, 1, f"\\move({x - w:.0f},{y:.0f},{x:.0f},{y:.0f},0,250)"),
            f"Dialogue: 2,{_ts(s + 0.15)},{_ts(e)},GBody,,0,0,0,,{{\\an7\\pos({x + 40 * k:.0f},{y + 22 * k:.0f})"
            f"\\fad(150,150)}}{escape(p.get('name', ''))}",
            f"Dialogue: 2,{_ts(s + 0.3)},{_ts(e)},GBody,,0,0,0,,{{\\an7\\pos({x + 40 * k:.0f},{y + 85 * k:.0f})"
            f"\\c{_bgr(b.accent)}\\fs{round(40 * k)}\\fad(150,150)}}{escape(p.get('role', ''))}"]


CTA = {"follow": "Follow for more", "comment": "Comment below", "share": "Share with someone",
       "save": "Save this for later"}


def end_card(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Closing card: name, handle and the chosen ask. Text comes from the Brand Kit and the counsellor's choice."""
    k = min(pl.w, pl.h) / 1080
    ask = CTA.get(p.get("ask", "follow"), "")
    out = [_rect(0, 0, pl.w, pl.h, b.primary, s, e, 0x00, 3)]
    if p.get("name"):
        out.append(_text(pl.w / 2, pl.h * 0.42, p["name"], s, e, "GTitle", readable(b.text, b.primary), 4, POP))
    if p.get("handle"):
        out.append(_text(pl.w / 2, pl.h * 0.5, "@" + p["handle"].lstrip("@"), s + 0.2, e, "GBody",
                         readable(b.accent, b.primary), 4))
    if ask:            # the button text must read on the accent (live: dark navy on blue)
        out += [_rect(pl.w / 2 - 260 * k, pl.h * 0.58, 520 * k, 100 * k, b.accent, s + 0.4, e, 0, 4),
                _text(pl.w / 2, pl.h * 0.58 + 50 * k, ask, s + 0.4, e, "GBody", "FFFFFF" if contrast("FFFFFF", b.accent) >= 3 else "111111",
                      5, POP)]
    return out


COMPONENTS = {"title": title, "keyword": keyword, "counter": counter, "steps": steps, "comparison": comparison,
              "quote": quote, "question": question, "definition": definition, "progress": progress,
              "callout": callout, "lower_third": lower_third, "end_card": end_card}
FULL_SCREEN = {"quote", "end_card"}
TEXT_FIELDS = {"title": ["text"], "keyword": ["text"], "counter": ["label"], "steps": ["items"],
               "comparison": ["left", "right"], "quote": ["text"], "question": ["text"],
               "definition": ["term", "meaning"], "progress": ["label"], "callout": ["text"]}


def render_events(items: list[dict], pl: Place, brand: Brand) -> list[str]:
    """items: [{"component", "start", "end", "props"}] in output time."""
    out = []
    for it in items:
        fn = COMPONENTS[it["component"]]
        out += fn(it["props"], float(it["start"]), float(it["end"]), pl, brand)
    return out
