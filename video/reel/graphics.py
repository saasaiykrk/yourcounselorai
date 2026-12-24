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
        out.append(_text(left + 50 * k, y, "•" if p.get("plain") else str(i + 1), t, e, "GTitle", b.accent, 2, POP))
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


# --- Edit-list pieces (editlist.py): the counsellor's own words, as written in their list ----------------------

COLOURS = {"yellow": "FFD84D", "orange": "FF9F43", "white": "FFFFFF", "green": "5BD68A", "red": "FF6B6B",
           "blue": "5AA9FF", "teal": "3FC1B0"}


def _k(pl: Place) -> float:
    return min(pl.w, pl.h) / 1080


def _plain(text: str, x: float, y: float, s: float, e: float, size: float, colour: str = "FFFFFF",
           layer: int = 4, style: str = "GTitle", extra: str = "") -> str:
    return (f"Dialogue: {layer},{_ts(s)},{_ts(e)},{style},,0,0,0,,{{\\an5\\pos({x:.0f},{y:.0f})\\q0"
            f"\\fs{round(size)}\\c{_bgr(colour)}\\fad(200,200){extra}}}{escape(text)}")


def source(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A small source line at the bottom (a study the speaker cites), with an optional figure line above it."""
    k = _k(pl)
    y = pl.h - 70 * k
    out = [_rect(0, y - 45 * k, pl.w, 90 * k, "000000", s, e, 0x60, 3),
           _plain(p.get("text", ""), pl.w / 2, y, s, e, 34 * k, "FFFFFF", 4, "GBody")]
    if p.get("lead"):
        out.append(_plain(p["lead"], pl.w / 2, y - 110 * k, s, e, 64 * k, b.accent, 4, "GTitle", POP))
    return out


def note(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A small honest note at the bottom ("a small study", "exercise only")."""
    k = _k(pl)
    y = pl.h - 70 * k
    return [_rect(pl.w / 2 - pl.w * 0.32, y - 40 * k, pl.w * 0.64, 80 * k, b.primary, s, e, 0x20, 3),
            _plain(p.get("text", ""), pl.w / 2, y, s, e, 36 * k, "FFFFFF", 4, "GBody")]


def card(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A card with the counsellor's line: numbered (Card 1, 2...), larger, or on the left/right."""
    k = _k(pl)
    side = p.get("side")
    cw = pl.w * (0.40 if side else (0.72 if p.get("large") else 0.62))
    ch = 300 * k if (p.get("sub") or p.get("label")) else 220 * k
    cx = pl.w * (0.27 if side == "left" else 0.73 if side == "right" else 0.5)
    cy = pl.h * 0.45
    out = [_rect(cx - cw / 2, cy - ch / 2, cw, ch, b.primary, s, e, 0x10, 3, POP if not side else "")]
    top = cy
    if p.get("label"):
        out.append(_plain(f"{p['label']}", cx, cy - ch / 2 + 50 * k, s, e, 44 * k, b.accent, 4))
        top += 25 * k
    size = (64 if p.get("large") else 52) * k if len(p.get("text", "")) < 40 else 44 * k
    out.append(_plain(p.get("text", ""), cx, top - (35 * k if p.get("sub") else 0), s, e, size, "FFFFFF", 4))
    if p.get("sub"):
        out.append(_plain(p["sub"], cx, top + 70 * k, s + 0.2, e, 34 * k, b.accent, 4, "GBody"))
    if p.get("source"):
        out += source({"text": p["source"]}, s, e, pl, b)
    return out


def line(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """One line in big letters; `full` puts it alone on a plain dark screen."""
    k = _k(pl)
    out = [_rect(0, 0, pl.w, pl.h, "0B0F1A", s, e, 0x00, 3)] if p.get("full") else []
    size = 84 * k if len(p.get("text", "")) < 30 else 60 * k
    y = pl.h / 2 if p.get("full") else pl.y
    return out + [_plain(p.get("text", ""), pl.w / 2 if p.get("full") else pl.x, y, s, e, size, "FFFFFF", 4,
                         "GTitle", POP)]


def word_by_word(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """The spoken line, each word appearing as it is said, on a plain dark screen."""
    k = _k(pl)
    words = p.get("words") or []
    times = p.get("times") or [s + (e - s) * 0.8 * i / max(1, len(words)) for i in range(len(words))]
    out = [_rect(0, 0, pl.w, pl.h, "0B0F1A", s, e, 0x00, 3)]
    parts = []
    for i, w in enumerate(words):
        delay = max(0, round((times[i] - s) * 1000)) if i < len(times) else 0
        parts.append(f"{{\\alpha&HFF&\\t({delay},{delay + 120},\\alpha&H00&)}}{escape(w)}")
    out.append(f"Dialogue: 4,{_ts(s)},{_ts(e)},GTitle,,0,0,0,,{{\\an5\\pos({pl.w / 2:.0f},{pl.h / 2:.0f})\\q0"
               f"\\fs{round(64 * k)}}}" + " ".join(parts))
    return out


def big_number(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A large number in the colour asked for, with an optional small line beside it."""
    k = _k(pl)
    colour = COLOURS.get(p.get("colour", ""), b.accent)
    out = [_plain(p.get("value", ""), pl.x, pl.y, s, e, 200 * k, colour, 4, "GBig", POP)]
    if p.get("side"):
        out.append(_plain(p["side"], pl.x, pl.y + 150 * k, s + 0.3, e, 40 * k, "FFFFFF", 4, "GBody"))
    return out


def crossed(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Words written, then struck through; what stays appears below."""
    k = _k(pl)
    text, strike = p.get("text", ""), p.get("strike", "")
    y = pl.y - (60 * k if p.get("stays") else 0)
    out = [_plain(text, pl.x, y, s, e, 70 * k, "FFFFFF", 4)]
    mid = (e - s) * 0.35
    if strike:
        width = min(pl.w * 0.9, len(strike) * 42 * k)
        offset = (len(text) - len(strike)) * 21 * k if strike != text and text.endswith(strike) else 0
        x0 = pl.x - width / 2 + offset
        out.append(_rect(x0, y - 5 * k, width, 10 * k, "FF4D4D", s + mid, e, 0, 5,
                         f"\\clip({x0:.0f},0,{x0:.0f},9999)\\t(0,300,\\clip({x0:.0f},0,{x0 + width:.0f},9999))"))
    if p.get("stays"):
        out.append(_plain(p["stays"], pl.x, y + 130 * k, s + mid + 0.3, e, 64 * k, b.accent, 4, "GTitle", POP))
    return out


def end_screen(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """YouTube end screen: the next video's title on the left, the right side left empty for YouTube's own
    end-screen boxes."""
    k = _k(pl)
    out = [_rect(0, 0, pl.w, pl.h, b.primary, s, e, 0x00, 3)]
    x = pl.w * 0.27 if pl.w > pl.h else pl.w / 2
    y = pl.h * 0.45 if pl.w > pl.h else pl.h * 0.3
    out.append(_plain("Next video", x, y - 90 * k, s, e, 40 * k, b.accent, 4, "GBody"))
    if p.get("title"):
        out.append(_plain(p["title"], x, y, s + 0.2, e, 60 * k, "FFFFFF", 4, "GTitle", POP))
    return out


def helpline(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """A clean helpline card (numbers from the crisis register only; editlist.py checks them)."""
    k = _k(pl)
    return [_rect(0, 0, pl.w, pl.h, "0B0F1A", s, e, 0x00, 3),
            _plain(p.get("text", ""), pl.w / 2, pl.h / 2, s, e, 60 * k, "FFFFFF", 4)]


def chat(p: dict, s: float, e: float, pl: Place, b: Brand) -> list[str]:
    """Plain message bubbles arriving one after another (no app look, no words)."""
    k = _k(pl)
    n = max(2, min(6, int(p.get("count", 4))))
    out = []
    for i in range(n):
        t = s + (e - s) * 0.7 * i / n
        w = (260 + (i * 97) % 220) * k
        x = pl.x - pl.zone_w / 2 + (0 if i % 2 == 0 else pl.zone_w - w)
        y = pl.y - 220 * k + i * 110 * k
        out.append(_rect(x, y, w, 80 * k, "FFFFFF" if i % 2 == 0 else b.accent, t, e, 0x10, 3, POP))
    return out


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
              "callout": callout, "lower_third": lower_third, "end_card": end_card,
              "source": source, "note": note, "card": card, "line": line, "word_by_word": word_by_word,
              "big_number": big_number, "crossed": crossed, "end_screen": end_screen, "helpline": helpline,
              "chat": chat}
FULL_SCREEN = {"quote", "end_card", "word_by_word", "end_screen", "helpline"}
TEXT_FIELDS = {"title": ["text"], "keyword": ["text"], "counter": ["label"], "steps": ["items"],
               "comparison": ["left", "right"], "quote": ["text"], "question": ["text"],
               "definition": ["term", "meaning"], "progress": ["label"], "callout": ["text"]}


def render_events(items: list[dict], pl: Place, brand: Brand) -> list[str]:
    """items: [{"component", "start", "end", "props"}] in output time."""
    from . import charts                      # charts draw with these helpers, so they are imported late
    out = []
    for it in items:
        fn = COMPONENTS.get(it["component"]) or charts.COMPONENTS[it["component"]]
        out += fn(it["props"], float(it["start"]), float(it["end"]), pl, brand)
    return out
