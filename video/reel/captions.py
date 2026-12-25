"""Animated captions as ASS subtitles (rendered by FFmpeg's libass): 8 styles, any output shape, placed clear of
the face and the platform's buttons. Words the editor marks as important get the highlight colour in every style.
Devanagari text switches to Noto Sans Devanagari automatically."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .edl import EDL

W, H = 1080, 1920
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
RTL = re.compile(r"[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]")   # Hebrew, Arabic and Urdu letters


@dataclass(frozen=True)
class CaptionStyle:
    name: str = "highlight"
    font: str = "Poppins"
    size: int = 84                # at 1080 px on the short side; scaled for other outputs
    colour: str = "FFFFFF"        # RRGGBB
    highlight: str = "FFD84D"
    outline_colour: str = "000000"
    box_colour: str = "000000"
    box_alpha: int = 0x64         # 00 opaque … FF clear
    outline: int = 6
    shadow: int = 2
    bold: bool = True
    box: bool = False             # text on a background card
    upper: bool = False
    spacing: float = 0
    max_words: int = 4
    max_chars: int = 24
    bottom_margin: int = 560      # px from the bottom at 1920 high (overridden by layout zones)
    animation: str = "word"       # word | karaoke | pop | typewriter | fade | line


STYLES: dict[str, CaptionStyle] = {
    "clean": CaptionStyle("clean", "Inter", 80, outline=5, animation="line", max_words=5, max_chars=30),
    "highlight": CaptionStyle(size=90),
    "karaoke": CaptionStyle("karaoke", highlight="5EE6A8", animation="karaoke"),
    "boxed": CaptionStyle("boxed", "Poppins", 72, box=True, box_alpha=0x30, outline=14, shadow=0,
                          highlight="FFD84D", animation="word"),
    "pop": CaptionStyle("pop", "Poppins", 120, upper=True, outline=8, max_words=1, max_chars=14, animation="pop"),
    "typewriter": CaptionStyle("typewriter", "Inter", 74, outline=4, animation="typewriter", max_words=6,
                               max_chars=30),
    "luxury": CaptionStyle("luxury", "Fraunces", 72, bold=False, outline=0, shadow=1, spacing=2,
                           highlight="E9C46A", animation="fade", max_words=5, max_chars=30),
    "documentary": CaptionStyle("documentary", "Inter", 54, bold=False, box=True, box_alpha=0x50, outline=10,
                                shadow=0, animation="line", max_words=9, max_chars=44),
    # The six styles offered in the app (picture tiles): Bold, Clean, Calm, Highlight, One word, Subtitle.
    "bold": CaptionStyle("bold", "Poppins", 82, upper=True, box=True, box_colour="111111", box_alpha=0x10,
                         outline=8, shadow=0, max_words=3, max_chars=20, animation="boxword"),
    "calm": CaptionStyle("calm", "Fraunces", 80, bold=False, outline=0, shadow=2, spacing=1, highlight="E9C46A",
                         animation="fade", max_words=5, max_chars=28),
    "one_word": CaptionStyle("one_word", "Poppins", 150, upper=True, outline=9, max_words=1, max_chars=14,
                             animation="pop"),
    "subtitle": CaptionStyle("subtitle", "Inter", 66, bold=False, box=True, box_alpha=0x40, outline=12, shadow=0,
                             animation="line", max_words=8, max_chars=40),
}
APP_STYLES = ("bold", "clean", "calm", "highlight", "one_word", "subtitle")


def _bgr(rgb: str, alpha: int = 0) -> str:
    rgb = rgb.lstrip("#")
    return f"&H{alpha:02X}{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}".upper()


def _ts(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def lines(edl: EDL, style: CaptionStyle) -> list[list[tuple[str, float, float]]]:
    """Group kept words into short caption lines. A line breaks after punctuation, a pause, or when full."""
    out: list[list[tuple[str, float, float]]] = []
    cur: list[tuple[str, float, float]] = []
    for w, s, e in edl.kept_words():
        if not w.text:                                   # emptied in the spelling check: shown with its neighbour
            continue
        if cur and (len(cur) >= style.max_words
                    or len(" ".join(x[0] for x in cur)) + 1 + len(w.text) > style.max_chars
                    or s - cur[-1][2] > 0.35):
            out.append(cur)
            cur = []
        cur.append((w.text, s, e))
        if w.text[-1:] in ".?!,;:।":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def visual_order(text: str) -> str:
    """One piece of Urdu or Arabic text, words placed for libass (which keeps the words of one piece left to right).
    Other text is unchanged."""
    return " ".join(reversed(text.split())) if RTL.search(text) else text


def header(w: int, h: int, styles: list[str]) -> str:
    return ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
            "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
            "MarginL, MarginR, MarginV, Encoding\n" + "\n".join(styles) +
            "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")


def style_line(name: str, st: CaptionStyle, scale: float, align: int, margin_v: int, font: str | None = None) -> str:
    border = 3 if st.box else 1
    outline_col = _bgr(st.box_colour, st.box_alpha) if st.box else _bgr(st.outline_colour)
    return (f"Style: {name},{font or st.font},{round(st.size * scale)},{_bgr(st.colour)},{_bgr(st.highlight)},"
            f"{outline_col},{_bgr('000000', 0x80)},{-1 if st.bold else 0},0,0,0,100,100,{st.spacing},0,{border},"
            f"{round(st.outline * scale)},{round(st.shadow * scale)},{align},{round(80 * scale)},"
            f"{round(80 * scale)},{margin_v},1")


KEY_SCALE, KEY_HOLD = 150, 1.0                         # one keyword: much larger than normal captions


def _key_events(kept: list, st: CaptionStyle, hi: str, topic: str = "") -> list[str]:
    """Key words only: just the keywords (the topic word, and the strongest word of each key point), larger, in the
    accent colour, held about a second, without punctuation. The other words are not shown (the transcript still
    has every word)."""
    from .keywords import _keep, keywords
    texts = [w.text for w, _, _ in kept]
    phrases = [list(range(i, j + 1)) for i, j in keywords(texts, [s for _, s, _ in kept], [e for _, _, e in kept],
                                                           topic)]
    out = []
    for n, p in enumerate(phrases):
        start = kept[p[0]][1]
        end = kept[p[-1]][2] + KEY_HOLD
        if n + 1 < len(phrases):
            end = min(end, kept[phrases[n + 1][0]][1] - 0.05)
        words = ["".join(c for c in texts[k] if _keep(c) or c == "-") for k in p]
        text = escape(" ".join(x for x in words if x))
        if st.upper:
            text = text.upper()
        if not text:
            continue
        pop = f"{{\\q0\\c{hi}\\fscx{KEY_SCALE - 25}\\fscy{KEY_SCALE - 25}\\t(0,120,\\fscx{KEY_SCALE}\\fscy{KEY_SCALE})}}"
        out.append(f"Dialogue: 0,{_ts(start)},{_ts(max(end, start + 0.4))},Cap,,0,0,0,,{pop}{text}")
    return out


def ass(edl: EDL, style: CaptionStyle | str | None = None, *, size: tuple[int, int] = (W, H),
        caption_y: int | None = None, captions_top: bool = False, emphasis: set[int] | None = None,
        extra_styles: list[str] | None = None, extra_events: list[str] | None = None, key_only: bool = False,
        key_topic: str = "") -> str:
    """The whole subtitle file. `emphasis` holds indexes into edl.words to highlight. `extra_*` carry graphics."""
    st = STYLES.get(style, STYLES["highlight"]) if isinstance(style, str) or style is None else style
    w, h = size
    scale = min(w, h) / 1080
    margin = caption_y if caption_y is not None else round(st.bottom_margin * h / 1920)
    align = 8 if captions_top else 2
    from .scriptfont import font_for
    native = font_for(" ".join(x.text for x in edl.words))
    if native:                       # Hindi, Tamil, Arabic…: their Noto font, never forced to capitals
        st = replace(st, font=native, upper=False)
    styles = [style_line("Cap", st, scale, align, margin)] + (extra_styles or [])
    hi = _bgr(st.highlight)
    emph = emphasis or set()
    index = {id(x): i for i, x in enumerate(edl.words)}
    events = []

    def word_text(text: str) -> str:
        return escape(text.upper() if st.upper else text)

    kept = [x for x in edl.kept_words() if x[0].text]
    # Urdu and Arabic read right to left. libass reverses the order of differently styled pieces but not the words
    # inside one piece, so each word gets its own piece (an invisible 0.001 outline difference; letter spacing would break joined letters) in spoken order, and
    # libass then places them right to left (otherwise "رات کو نیند" showed as "نیند کو رات").
    rtl = bool(RTL.search(" ".join(x[0].text for x in kept)))
    if rtl and st.animation in ("karaoke", "typewriter"):
        st = replace(st, animation="word")           # these sweep left to right; the lit word reads correctly

    border = round(st.outline * scale)

    def join(parts: list[str]) -> str:
        if not rtl:
            return " ".join(parts)
        return " ".join(f"{{\\bord{border + (k + 1) / 1000:g}}}{p}" for k, p in enumerate(parts))

    if key_only:                                     # owner, 25 Dec 2026: only the important words, larger
        events += _key_events(kept, st, hi, key_topic)
        return header(w, h, styles) + "\n".join(events + (extra_events or [])) + "\n"
    groups, pos = [], 0
    for line in lines(edl, st):
        groups.append([(t, s, e, index[id(kept[pos + k][0])]) for k, (t, s, e) in enumerate(line)])
        pos += len(line)

    for g, line in enumerate(groups):
        start, end = line[0][1], line[-1][2] + 0.15
        if g + 1 < len(groups):
            end = max(start + 0.05, min(end, groups[g + 1][0][1]))
        plain = [f"{{\\c{hi}}}{word_text(t)}{{\\r}}" if i in emph else word_text(t) for t, _, _, i in line]
        if st.animation in ("line", "fade"):
            fx = "{\\fad(120,120)}" if st.animation == "fade" else ""
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{fx}{join(plain)}")
        elif st.animation == "karaoke":
            parts = []
            for k, (t, s, e, i) in enumerate(line):
                nxt = line[k + 1][1] if k + 1 < len(line) else e
                parts.append(f"{{\\kf{max(1, round((nxt - s) * 100))}}}{plain[k]}")
            events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{join(parts)}")
        elif st.animation == "pop":
            for t, s, e, i in line:
                col = f"\\c{hi}" if i in emph else ""
                events.append(f"Dialogue: 0,{_ts(s)},{_ts(max(e + 0.08, s + 0.25))},Cap,,0,0,0,,"
                              f"{{\\fscx70\\fscy70\\t(0,90,\\fscx108\\fscy108)\\t(90,160,\\fscx100\\fscy100){col}}}"
                              f"{word_text(t)}")
        elif st.animation == "typewriter":
            for k, (_, s, _, _) in enumerate(line):
                nxt = line[k + 1][1] if k + 1 < len(line) else end
                shown = " ".join(plain[:k + 1])
                hidden = " ".join(plain[k + 1:])
                tail = f"{{\\alpha&HFF&}} {hidden}" if hidden else ""
                events.append(f"Dialogue: 0,{_ts(s)},{_ts(max(nxt, s + 0.05))},Cap,,0,0,0,,{shown}{tail}")
        elif st.animation == "boxword":                  # each line on a box; the word being said gets its own colour
            for k, (_, s, _, _) in enumerate(line):
                nxt = line[k + 1][1] if k + 1 < len(line) else end
                on = f"{{\\3c{hi}\\c{_bgr(st.box_colour)}}}"
                parts = [f"{on}\\h{word_text(line[j][0])}\\h{{\\r}}" if j == k else plain[j]
                         for j in range(len(line))]
                pop = "{\\fscx92\\fscy92\\t(0,80,\\fscx100\\fscy100)}" if k == 0 else ""
                events.append(f"Dialogue: 0,{_ts(s)},{_ts(max(nxt, s + 0.05))},Cap,,0,0,0,,{pop}{join(parts)}")
        else:                                            # "word": the word being spoken lights up
            for k, (_, s, _, _) in enumerate(line):
                nxt = line[k + 1][1] if k + 1 < len(line) else end
                parts = [f"{{\\c{hi}}}{word_text(line[j][0])}{{\\r}}" if j == k else plain[j]
                         for j in range(len(line))]
                events.append(f"Dialogue: 0,{_ts(s)},{_ts(max(nxt, s + 0.05))},Cap,,0,0,0,,{join(parts)}")
    return header(w, h, styles) + "\n".join(events + (extra_events or [])) + "\n"
